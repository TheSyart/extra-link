import os
import re
import asyncio
import time
import logging
from typing import Optional, Union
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

# FastAPI 应用实例
app = FastAPI(
    title="Extra-Link API",
    description="统一视频链接解析服务，支持抖音、快手、小红书、B站",
    version="2.0.0",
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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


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


def send_callback(task_id, raw_url, result, error: Optional[str]):
    payload = {
        "taskId": task_id,
        "rawUrl": raw_url,
        "url": result.get("url") if result else None,
        "title": result.get("title") if result else None,
        "topic": result.get("topic") if result else None,
        "videoId": str(result.get("videoId")) if result and result.get("videoId") is not None else None,
        "source": result.get("resource") if result else None,
        "error": error,
    }
    try:
        resp = http_client.post(CALLBACK_URL, json=payload, timeout=10)
        resp.raise_for_status()
    except Exception as e:
        logger.error(f"callback for task {task_id} failed: {e}")


def handle_task(task):
    link = task.get("link") or ""
    task_id = task.get("taskId")
    if not link:
        return
    try:
        result = asyncio.run(parse_input_text(link))
        logger.info(f"task {task_id} parsed: {result}")
        raw_url = result.get("rawUrl") if isinstance(result, dict) else None
        if not raw_url:
            raw_url = link
        send_callback(task_id, raw_url, result, None)
    except Exception as exc:
        logger.error(f"task {task_id} error: {exc}")
        send_callback(task_id, link, None, str(exc))
        if not isinstance(exc, ValueError):
            ding_send(f"Extra-Link 未知错误 taskId={task_id} link={link} error={exc}")


def run_queue_worker():
    with ThreadPoolExecutor(max_workers=WORKER_NUM) as executor:
        while True:
            tasks = fetch_tasks_from_queue()
            if not tasks:
                time.sleep(10)
                continue
            for task in tasks:
                executor.submit(handle_task, task)


def main():
    run_queue_worker()


if __name__ == "__main__":
    main()
