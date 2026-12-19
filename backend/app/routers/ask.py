"""自然语言问数接口：同步返回 + SSE 流式返回 + 本地语音转文字（一次性 + 流式）。"""

import base64
import time
from collections import deque

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .. import config
from ..agent import orchestrator
from ..deps import bind_enterprise, current_user
from ..services import asr_service, query_service
from ..services.query_service import InvalidQuestionError

router = APIRouter(prefix="/api", tags=["智能问数"])

# 问数是整套系统里最重的接口，按人做每分钟次数限制
_recent: dict[int, deque] = {}
# 语音识别单独计数，避免和文字问数互相占额度
_voice_recent: dict[int, deque] = {}


def _check_rate(user_id: int) -> None:
    now = time.time()
    queue = _recent.setdefault(user_id, deque())
    while queue and now - queue[0] > config.ASK_RATE_WINDOW:
        queue.popleft()
    if len(queue) >= config.ASK_RATE_LIMIT:
        raise HTTPException(status_code=429, detail=f"问得太频繁了，每分钟最多 {config.ASK_RATE_LIMIT} 次")
    queue.append(now)


def _check_voice_rate(user_id: int) -> None:
    now = time.time()
    queue = _voice_recent.setdefault(user_id, deque())
    while queue and now - queue[0] > 60:
        queue.popleft()
    if len(queue) >= 20:
        raise HTTPException(status_code=429, detail="语音识别太频繁了，请稍后再试")
    queue.append(now)


class AskBody(BaseModel):
    question: str


class VoiceStreamFeed(BaseModel):
    session: str
    chunk: str = ""  # base64 编码的 16k 16bit 单声道 PCM 分片；finish 时可空


def _clean_question(body: AskBody) -> str:
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="问题不能为空")
    if len(question) > 200:
        raise HTTPException(status_code=400, detail="问题太长，请控制在 200 字以内")
    return question


@router.post("/ask")
def ask(body: AskBody, user: dict = Depends(current_user)):
    question = _clean_question(body)
    _check_rate(user["id"])
    bind_enterprise(user)
    try:
        return orchestrator.ask(question, user_id=user["id"])
    except InvalidQuestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/ask/stream")
def ask_stream(body: AskBody, user: dict = Depends(current_user)):
    """流式版问数：前端用 fetch 读 text/event-stream，逐步渲染工具链。

    时间口径在进流之前先校验，非法月份直接 400，不会变成流里的错误事件。
    """
    question = _clean_question(body)
    _check_rate(user["id"])
    bind_enterprise(user)
    try:
        query_service.parse_period(question)
    except InvalidQuestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    stream = orchestrator.ask_stream(question, user_id=user["id"],
                                     enterprise_id=user.get("enterprise_id"))
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get("/ask/voice/status")
def voice_status(user: dict = Depends(current_user)):
    """前端据此决定语音按钮走本地识别还是浏览器识别。"""
    ok, reason = asr_service.available()
    return {
        "available": ok,
        "reason": reason,
        "sample_rate": asr_service.SAMPLE_RATE,
        "max_seconds": asr_service.MAX_SECONDS,
    }


@router.post("/ask/voice")
async def voice_to_text(request: Request, sample_rate: int = 16000,
                        user: dict = Depends(current_user)):
    """收 16k 16bit 单声道原始 PCM，返回识别文本，不直接回答。

    识别和提问分开：前端拿到文字先填进输入框，用户看一眼再提交，
    识别错了现场可以改，不会直接跑出一个离谱的回答。
    """
    _check_voice_rate(user["id"])
    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="没有收到录音数据")
    if len(body) > asr_service.MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"录音太长，最多 {asr_service.MAX_SECONDS} 秒")
    try:
        text = await run_in_threadpool(asr_service.recognize, body, sample_rate)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        # 模型缺失或加载失败，前端收到 503 会回退到浏览器识别
        raise HTTPException(status_code=503, detail=str(exc))
    if not text:
        raise HTTPException(status_code=400, detail="没有听清，请靠近麦克风再说一遍")
    return {"text": text}


@router.post("/ask/voice/stream/start")
def voice_stream_start(user: dict = Depends(current_user)):
    """开始流式语音识别，返回会话 id；模型不可用时 503，前端回退浏览器识别。"""
    _check_voice_rate(user["id"])
    try:
        sid = asr_service.stream_start()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"session": sid}


@router.post("/ask/voice/stream/feed")
def voice_stream_feed(body: VoiceStreamFeed, user: dict = Depends(current_user)):
    """喂入一段 PCM 分片，返回当前识别出的中间文字（边录边出字）。"""
    try:
        pcm = base64.b64decode(body.chunk, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="音频分片格式错误")
    if not pcm:
        raise HTTPException(status_code=400, detail="音频分片为空")
    try:
        partial = asr_service.stream_feed(body.session, pcm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=410, detail=str(exc))
    return {"partial": partial}


@router.post("/ask/voice/stream/finish")
def voice_stream_finish(body: VoiceStreamFeed, user: dict = Depends(current_user)):
    """结束流式会话，返回最终文字；chunk 可带最后一段未上传的 PCM。"""
    try:
        if body.chunk:
            pcm = base64.b64decode(body.chunk, validate=True)
            if pcm:
                asr_service.stream_feed(body.session, pcm)
        text = asr_service.stream_finish(body.session)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=410, detail=str(exc))
    if not text:
        raise HTTPException(status_code=400, detail="没有听清，请靠近麦克风再说一遍")
    return {"text": text}
