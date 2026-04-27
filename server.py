import os
import re
import asyncio
import time
import logging
import json
import queue
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional, Union, Any, Dict
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
import request as http_req
import requests as http_client
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pharse.douyin import DouyinProcessor
from pharse.xhs import XHSExtractor
from pharse.kuaishou import extract as ks_extract
from pharse.bilibili import extract as bili_extract
from dingtalk import send_text as ding_send


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_internal_queue_workers()
    try:
        yield
    finally:
        stop_internal_queue_workers()


# FastAPI 应用实例
app = FastAPI(
    title="Extra-Link API",
    description="统一视频链接解析服务，支持抖音、快手、小红书、B站",
    version="2.0.0",
    lifespan=lifespan,
)


class ParseRequest(BaseModel):
    """解析请求模型"""
    input: str


class ParseResponse(BaseModel):
    """解析响应模型"""
    title: str
    topic: str
    videoId: Union[str, int]
    url: str
    rawUrl: str
    resource: str


class QueueParseRequest(BaseModel):
    """队列解析请求模型"""
    input: str
    callbackUrl: Optional[str] = None
    feedbackUrl: Optional[str] = None
    returnUrl: Optional[str] = None
    callback_url: Optional[str] = None
    return_url: Optional[str] = None
    taskId: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class QueueParseResponse(BaseModel):
    """队列解析提交响应模型"""
    taskId: str
    status: str
    queue: str


_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_FILE = os.path.join(_BASE_DIR, ".env")
if os.path.exists(_ENV_FILE):
    with open(_ENV_FILE, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

QUEUE_URL = os.getenv("QUEUE_URL")
QUEUE_NAME = os.getenv("QUEUE_NAME")
WORKER_NUM = int(os.getenv("WORKER_NUM", "4"))
CALLBACK_URL = os.getenv("EXTRA_CALLBACK_URL")
REDIS_URL = os.getenv("REDIS_URL") or os.getenv("QUEUE_REDIS_URL")
INTERNAL_QUEUE_NAME = os.getenv("INTERNAL_QUEUE_NAME", QUEUE_NAME or "extra-link")
QUEUE_RESULT_TTL = int(os.getenv("QUEUE_RESULT_TTL", "86400"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_callback_url(callback_url: str) -> str:
    parsed = urlparse(callback_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("callbackUrl 必须是 http/https URL")
    return callback_url


def make_task_id() -> str:
    return uuid.uuid4().hex


def get_callback_url(req: QueueParseRequest) -> str:
    callback_url = req.callbackUrl or req.feedbackUrl or req.returnUrl or req.callback_url or req.return_url
    if not callback_url:
        raise ValueError("必须提供 callbackUrl")
    return validate_callback_url(callback_url)


def make_queue_task(req: QueueParseRequest) -> Dict[str, Any]:
    return {
        "taskId": req.taskId or make_task_id(),
        "link": req.input,
        "callbackUrl": get_callback_url(req),
        "metadata": req.metadata or {},
        "createdAt": utc_now(),
    }


def build_callback_payload(task_id, raw_url, result, error: Optional[str], metadata=None):
    payload = {
        "taskId": task_id,
        "status": "error" if error else "success",
        "rawUrl": raw_url,
        "url": result.get("url") if result else None,
        "title": result.get("title") if result else None,
        "topic": result.get("topic") if result else None,
        "videoId": str(result.get("videoId")) if result and result.get("videoId") is not None else None,
        "source": result.get("resource") if result else None,
        "error": error,
    }
    if metadata:
        payload["metadata"] = metadata
    return payload


class MemoryTaskQueue:
    name = "memory"

    def __init__(self):
        self._queue = queue.Queue()
        self._tasks = {}
        self._lock = threading.Lock()

    def enqueue(self, task: Dict[str, Any]) -> str:
        task_id = task["taskId"]
        with self._lock:
            self._tasks[task_id] = {**task, "status": "queued", "updatedAt": utc_now()}
        self._queue.put(task)
        return task_id

    def dequeue(self, timeout: int = 1) -> Optional[Dict[str, Any]]:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def mark(self, task_id: str, status: str, **extra):
        with self._lock:
            current = self._tasks.get(task_id, {"taskId": task_id})
            current.update(extra)
            current["status"] = status
            current["updatedAt"] = utc_now()
            self._tasks[task_id] = current


class RedisTaskQueue:
    name = "redis"

    def __init__(self, redis_url: str, queue_name: str):
        try:
            import redis
        except ImportError as exc:
            raise RuntimeError("已配置 REDIS_URL，但缺少 redis 依赖，请安装 redis>=5.0.0") from exc
        self.client = redis.Redis.from_url(redis_url, decode_responses=True)
        self.queue_key = f"extra-link:{queue_name}:queue"
        self.task_prefix = f"extra-link:{queue_name}:task:"

    def _task_key(self, task_id: str) -> str:
        return f"{self.task_prefix}{task_id}"

    def enqueue(self, task: Dict[str, Any]) -> str:
        task_id = task["taskId"]
        stored = {**task, "status": "queued", "updatedAt": utc_now()}
        self.client.setex(self._task_key(task_id), QUEUE_RESULT_TTL, json.dumps(stored, ensure_ascii=False))
        self.client.rpush(self.queue_key, json.dumps(task, ensure_ascii=False))
        return task_id

    def dequeue(self, timeout: int = 1) -> Optional[Dict[str, Any]]:
        item = self.client.blpop(self.queue_key, timeout=timeout)
        if not item:
            return None
        _, raw = item
        return json.loads(raw)

    def mark(self, task_id: str, status: str, **extra):
        key = self._task_key(task_id)
        existing = self.client.get(key)
        current = json.loads(existing) if existing else {"taskId": task_id}
        current.update(extra)
        current["status"] = status
        current["updatedAt"] = utc_now()
        self.client.setex(key, QUEUE_RESULT_TTL, json.dumps(current, ensure_ascii=False))


def create_task_queue():
    if REDIS_URL:
        return RedisTaskQueue(REDIS_URL, INTERNAL_QUEUE_NAME)
    return MemoryTaskQueue()


task_queue = create_task_queue()
_internal_worker_started = False
_internal_worker_stop = threading.Event()
_internal_executor: Optional[ThreadPoolExecutor] = None


def extract_url(text: str) -> Optional[str]:
    m = re.search(r"https?://[^\s]+", text)
    return m.group(0) if m else None

def detect_platform(url: str) -> Optional[str]:
    host = urlparse(url).netloc.lower()
    if "douyin.com" in host or "iesdouyin.com" in host:
        return "douyin"
    if "bilibili.com" in host or "b23.tv" in host:
        return "bilibili"
    if "kuaishou.com" in host or "v.kuaishou.com" in host or "chenzhongtech.com" in host:
        return "kuaishou"
    if "xiaohongshu.com" in host or "xhslink.com" in host:
        return "xhs"
    return None

async def parse_input_text(text: str):
    url = extract_url(text)
    if not url:
        raise ValueError("未检测到链接")
    platform = detect_platform(url)
    if not platform:
        raise ValueError("不支持的链接来源")
    if platform == "douyin":
        processor = DouyinProcessor(api_key="")
        r = processor.parse_share_url_result(text)
        final_video_url = r.url
        try:
            final_video_url = http_req.resolve_url(
                r.url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) "
                        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                        "Version/17.0 Mobile/15E148 Safari/604.1"
                    )
                },
            )
        except Exception:
            final_video_url = r.url
        return {"title": r.title.replace("\n", "").replace(r.topic, "").strip(), "topic": r.topic, "videoId": r.videoId, "url": final_video_url, "rawUrl": url, "resource": platform}
    if platform == "xhs":
        extractor = XHSExtractor()
        r = extractor.extract(url)
        return {"title": r.title.replace("\n", "").replace(r.topic, "").strip(), "topic": r.topic, "videoId": r.videoId, "url": r.url, "rawUrl": url, "resource": platform}
    if platform == "kuaishou":
        r = ks_extract(url)
        return {"title": r.title.replace("\n", "").replace(r.topic, "").strip(), "topic": r.topic, "videoId": r.videoId, "url": r.url, "rawUrl": url, "resource": platform}
    if platform == "bilibili":
        r = await bili_extract(url=url, bv=None, p=1)
        return {"title": r.title.replace("\n", "").replace(r.topic, "").strip(), "topic": r.topic, "videoId": r.videoId, "url": r.url, "rawUrl": url, "resource": platform}
    raise RuntimeError("解析调度失败")


@app.post("/api/parse", response_model=ParseResponse)
async def api_parse(req: ParseRequest):
    """
    解析视频链接

    接受包含视频链接的文本，识别平台并返回视频详情。
    支持平台：抖音、快手、小红书、B站
    """
    try:
        result = await parse_input_text(req.input)
        return ParseResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"parse error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/queue/parse", response_model=QueueParseResponse, status_code=202)
async def api_queue_parse(req: QueueParseRequest):
    """
    提交异步解析任务

    请求必须携带 callbackUrl。任务完成后，服务会将解析结果 POST 到 callbackUrl。
    """
    try:
        task = make_queue_task(req)
        task_id = task_queue.enqueue(task)
        return QueueParseResponse(taskId=task_id, status="queued", queue=task_queue.name)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"enqueue parse task error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/")
async def root():
    """健康检查"""
    return {"status": "ok", "service": "extra-link"}


# ============ 单平台单独调用接口 ============

@app.get("/api/douyin", response_model=ParseResponse)
async def parse_douyin(url: str):
    """
    抖音视频解析

    - **url**: 抖音分享链接或视频链接
    """
    try:
        processor = DouyinProcessor(api_key="")
        r = processor.parse_share_url_result(url)
        final_url = r.url
        try:
            final_url = http_req.resolve_url(
                r.url,
                headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15"}
            )
        except Exception:
            pass
        return ParseResponse(
            title=r.title.replace("\n", "").replace(r.topic, "").strip(),
            topic=r.topic,
            videoId=r.videoId,
            url=final_url,
            rawUrl=url,
            resource="douyin"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/bilibili", response_model=ParseResponse)
async def parse_bilibili(url: str, p: int = 1):
    """
    B站视频解析

    - **url**: B站视频链接或 BV 号
    - **p**: 分 P 序号，默认 1
    """
    try:
        r = await bili_extract(url=url, bv=None, p=p)
        return ParseResponse(
            title=r.title.replace("\n", "").replace(r.topic, "").strip(),
            topic=r.topic,
            videoId=r.videoId,
            url=r.url,
            rawUrl=url,
            resource="bilibili"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/kuaishou", response_model=ParseResponse)
async def parse_kuaishou(url: str):
    """
    快手视频解析

    - **url**: 快手分享链接
    """
    try:
        r = ks_extract(url)
        return ParseResponse(
            title=r.title.replace("\n", "").replace(r.topic, "").strip(),
            topic=r.topic,
            videoId=r.videoId,
            url=r.url,
            rawUrl=url,
            resource="kuaishou"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/xhs", response_model=ParseResponse)
async def parse_xhs(url: str):
    """
    小红书视频解析

    - **url**: 小红书笔记链接
    """
    try:
        extractor = XHSExtractor()
        r = extractor.extract(url)
        return ParseResponse(
            title=r.title.replace("\n", "").replace(r.topic, "").strip(),
            topic=r.topic,
            videoId=r.videoId,
            url=r.url,
            rawUrl=url,
            resource="xhs"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def fetch_tasks_from_queue():
    try:
        resp = http_client.get(QUEUE_URL, params={"queueName": QUEUE_NAME}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        print(data)
    except Exception as e:
        logger.error(f"fetch_tasks_from_queue error: {e}")
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        value = data.get("data")
        if isinstance(value, list):
            return value
    return []


def send_callback(callback_url, task_id, raw_url, result, error: Optional[str], metadata=None) -> bool:
    if not callback_url:
        logger.error(f"callback url missing for task {task_id}")
        return False
    payload = build_callback_payload(task_id, raw_url, result, error, metadata=metadata)
    try:
        resp = http_client.post(callback_url, json=payload, timeout=10)
        resp.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"callback for task {task_id} failed: {e}")
        return False


def handle_task(task):
    link = task.get("link") or ""
    task_id = task.get("taskId")
    callback_url = (
        task.get("callbackUrl")
        or task.get("feedbackUrl")
        or task.get("returnUrl")
        or task.get("callback_url")
        or task.get("return_url")
        or CALLBACK_URL
    )
    metadata = task.get("metadata") or {}
    if not link:
        return
    try:
        result = asyncio.run(parse_input_text(link))
        logger.info(f"task {task_id} parsed: {result}")
        raw_url = result.get("rawUrl") if isinstance(result, dict) else None
        if not raw_url:
            raw_url = link
        send_callback(callback_url, task_id, raw_url, result, None, metadata=metadata)
    except Exception as exc:
        logger.error(f"task {task_id} error: {exc}")
        send_callback(callback_url, task_id, link, None, str(exc), metadata=metadata)
        if not isinstance(exc, ValueError):
            ding_send(f"Extra-Link 未知错误 taskId={task_id} link={link} error={exc}")


def process_internal_task(task):
    task_id = task.get("taskId")
    link = task.get("link") or ""
    callback_url = (
        task.get("callbackUrl")
        or task.get("feedbackUrl")
        or task.get("returnUrl")
        or task.get("callback_url")
        or task.get("return_url")
    )
    metadata = task.get("metadata") or {}
    if not link:
        task_queue.mark(task_id, "error", error="任务缺少 link")
        send_callback(callback_url, task_id, link, None, "任务缺少 link", metadata=metadata)
        return
    try:
        task_queue.mark(task_id, "running", startedAt=utc_now())
        result = asyncio.run(parse_input_text(link))
        logger.info(f"internal task {task_id} parsed: {result}")
        raw_url = result.get("rawUrl") if isinstance(result, dict) else link
        callback_ok = send_callback(callback_url, task_id, raw_url, result, None, metadata=metadata)
        task_queue.mark(
            task_id,
            "success",
            result=result,
            callbackOk=callback_ok,
            finishedAt=utc_now(),
        )
    except Exception as exc:
        logger.error(f"internal task {task_id} error: {exc}")
        callback_ok = send_callback(callback_url, task_id, link, None, str(exc), metadata=metadata)
        task_queue.mark(
            task_id,
            "error",
            error=str(exc),
            callbackOk=callback_ok,
            finishedAt=utc_now(),
        )
        if not isinstance(exc, ValueError):
            ding_send(f"Extra-Link 未知错误 taskId={task_id} link={link} error={exc}")


def run_internal_queue_worker_loop():
    while not _internal_worker_stop.is_set():
        task = task_queue.dequeue(timeout=1)
        if not task:
            continue
        process_internal_task(task)


def start_internal_queue_workers():
    global _internal_worker_started, _internal_executor
    if _internal_worker_started:
        return
    _internal_worker_started = True
    _internal_worker_stop.clear()
    _internal_executor = ThreadPoolExecutor(max_workers=WORKER_NUM)
    for _ in range(WORKER_NUM):
        _internal_executor.submit(run_internal_queue_worker_loop)
    logger.info(f"internal queue workers started: queue={task_queue.name}, workers={WORKER_NUM}")


def stop_internal_queue_workers():
    global _internal_executor, _internal_worker_started
    _internal_worker_stop.set()
    if _internal_executor:
        _internal_executor.shutdown(wait=False, cancel_futures=True)
    _internal_executor = None
    _internal_worker_started = False


def run_external_queue_worker():
    with ThreadPoolExecutor(max_workers=WORKER_NUM) as executor:
        while True:
            tasks = fetch_tasks_from_queue()
            if not tasks:
                time.sleep(10)
                continue
            for task in tasks:
                executor.submit(handle_task, task)


def run_queue_worker():
    if QUEUE_URL:
        run_external_queue_worker()
        return
    logger.info("QUEUE_URL 未配置，启动内部队列 worker。内存队列任务需通过 API 服务进程提交。")
    start_internal_queue_workers()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        stop_internal_queue_workers()


def main():
    run_queue_worker()


if __name__ == "__main__":
    main()
