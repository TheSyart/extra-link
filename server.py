import os
import re
from typing import Optional, Union
from urllib.parse import urlparse
from fastapi import FastAPI, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, AnyHttpUrl, Field
from models import VideoResult
import request as http_req
from pharse.douyin import DouyinProcessor
from pharse.xhs import XHSExtractor
from pharse.kuaishou import extract as ks_extract
from pharse.bilibili import extract as bili_extract

app = FastAPI(
    title="统一链接解析服务",
    description="统一入口：接受文本或链接，自动识别平台并解析为标准视频信息。",
    version="1.0.0",
)

# 认证
def get_api_keys():
    raw = os.getenv("API_KEYS", "")
    keys = [k.strip() for k in raw.split(",") if k.strip()]
    return keys or ["dev-key"]

async def api_key_auth(x_api_key: Optional[str] = Header(None)):
    return True

class UnifiedRequest(BaseModel):
    input: str = Field(..., description="包含四个平台任意链接或带链接的文本")

class VideoResultResponse(BaseModel):
    title: str
    topic: str
    videoId: Union[str, int]
    url: AnyHttpUrl
    rawUrl: AnyHttpUrl
    resource: str
    model_config = {
        "json_schema_extra": {
            "examples": [
                {"title": "示例标题", "topic": "#标签1 #标签2", "videoId": "BV1xxxx", "url": "https://example.com/video.mp4", "rawUrl": "https://example.com/page", "resource": "bilibili"}
            ]
        }
    }

class ErrorResponse(BaseModel):
    code: str
    message: str

# 全局错误处理
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"code": "VALIDATION_ERROR", "message": str(exc)},
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=detail)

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

@app.post("/api/parse", response_model=VideoResultResponse, responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
async def api_parse(req: UnifiedRequest, _auth=Depends(api_key_auth)):
    url = extract_url(req.input)
    if not url:
        raise HTTPException(status_code=422, detail={"code": "VALIDATION_ERROR", "message": "未检测到链接"})
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_PLATFORM", "message": "不支持的链接来源"})
    if platform == "douyin":
        processor = DouyinProcessor(api_key="")
        r = processor.parse_share_url_result(req.input)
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
    raise HTTPException(status_code=500, detail={"code": "DISPATCH_ERROR", "message": "解析调度失败"})
