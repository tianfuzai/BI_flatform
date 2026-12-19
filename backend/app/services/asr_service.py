"""本地离线语音识别。

浏览器自带的 Web Speech 在部分网络环境下连不上云端识别服务，
答辩现场一旦断网就只剩文字输入，所以这里再挂一条本地链路：
前端录 16k 单声道 PCM，后端用 Vosk 中文小模型离线转文字。

模型不放仓库，按下面的顺序找：
1. 环境变量 BI_VOSK_MODEL 指向的目录
2. 项目根目录 models/vosk-model-small-cn-0.22
3. 用户目录 ~/.cache/vosk/vosk-model-small-cn-0.22
找不到模型时接口返回 503，前端自动回退到浏览器识别，不影响其他功能。
"""

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from .. import config

SAMPLE_RATE = 16000
MAX_SECONDS = 60
# 16k 16bit 单声道，60 秒约 1.9MB，留一点余量
MAX_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 1024
# 流式会话最长保留 3 分钟，防止页面关闭后 recognizer 一直挂在内存里
_STREAM_TTL = 180

_lock = threading.Lock()
_infer_lock = threading.Lock()
_model = None
_load_error = ""
# 流式识别会话：session_id -> {recognizer, created, bytes}
_streams: dict[str, dict] = {}


def model_dir() -> Path:
    env = (os.environ.get("BI_VOSK_MODEL") or "").strip()
    if env:
        return Path(env)
    candidates = [
        config.BASE_DIR / "models" / "vosk-model-small-cn-0.22",
        Path.home() / ".cache" / "vosk" / "vosk-model-small-cn-0.22",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def available() -> tuple[bool, str]:
    """返回（是否可用，原因）。首次调用会加载模型，约 1 秒。"""
    global _model, _load_error
    if _model is not None:
        return True, "本地识别就绪"
    with _lock:
        if _model is not None:
            return True, "本地识别就绪"
        path = model_dir()
        if not path.exists():
            _load_error = f"未找到语音模型目录：{path}"
            return False, _load_error
        try:
            from vosk import Model, SetLogLevel

            SetLogLevel(-1)
            _model = Model(str(path))
            _load_error = ""
            return True, "本地识别就绪"
        except Exception as exc:  # 模型文件损坏、依赖没装都归到这里
            _load_error = f"语音模型加载失败：{exc}"
            return False, _load_error


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_to_int(text: str) -> int:
    """把“十一”“二十三”这类两位数转成整数，够月份用。"""
    if not text:
        return 0
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    total = 0
    for ch in text:
        total = total * 10 + _CN_DIGITS.get(ch, 0)
    return total


def normalize_text(text: str) -> str:
    """Vosk 输出按词加空格，且月份常写成中文数字，统一成问数解析器认的写法。"""
    text = (text or "").replace(" ", "").strip()
    if not text:
        return ""

    # 二零二六 -> 2026
    def year_repl(match: re.Match) -> str:
        digits = "".join(str(_CN_DIGITS.get(ch, "")) for ch in match.group(1))
        return digits + "年" if digits else match.group(0)

    text = re.sub(r"([零一二两三四五六七八九]{4})年", year_repl, text)

    # 十一月 -> 11月，二十三年这种年度写法先不动
    def month_repl(match: re.Match) -> str:
        value = _cn_to_int(match.group(1))
        return f"{value}月" if 1 <= value <= 12 else match.group(0)

    text = re.sub(r"([零一二两三四五六七八九十]{1,3})月", month_repl, text)

    # 常见口径词的统一说法
    text = text.replace("上一个月", "上个月").replace("这个月", "本月")
    return text


def recognize(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> str:
    """PCM 转文字。失败抛 RuntimeError，由路由层转成对应的 HTTP 状态。"""
    if sample_rate != SAMPLE_RATE:
        raise ValueError(f"只接受 {SAMPLE_RATE}Hz 采样率，收到 {sample_rate}")
    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    if len(pcm) > MAX_BYTES:
        raise ValueError(f"录音太长，最多 {MAX_SECONDS} 秒")
    if len(pcm) < SAMPLE_RATE // 4:  # 不足 0.25 秒，基本是误触
        raise ValueError("录音太短，请按住说一句完整的问题")

    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(_model, sample_rate)
    recognizer.SetWords(False)
    chunk = 3200  # 100ms
    with _infer_lock:  # 本地识别吃 CPU，演示机器上串行跑，避免多条录音互相拖慢
        for start in range(0, len(pcm), chunk):
            recognizer.AcceptWaveform(pcm[start:start + chunk])
        try:
            result = json.loads(recognizer.FinalResult())
        except Exception as exc:
            raise RuntimeError(f"识别结果解析失败：{exc}")
    return normalize_text(result.get("text", ""))


# ---------------- 流式识别（边录边出字） ----------------
def stream_start() -> str:
    """开始一次流式识别，返回会话 id。模型不可用时抛 RuntimeError。"""
    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    from vosk import KaldiRecognizer

    sid = uuid.uuid4().hex
    with _lock:
        recognizer = KaldiRecognizer(_model, SAMPLE_RATE)
        recognizer.SetWords(False)
        _streams[sid] = {"recognizer": recognizer, "created": time.time(), "bytes": 0}
    return sid


def _get_stream(sid: str) -> dict:
    with _lock:
        session = _streams.get(sid)
        if not session:
            raise RuntimeError("语音会话不存在或已过期，请重新点击语音提问")
        if time.time() - session["created"] > _STREAM_TTL:
            _streams.pop(sid, None)
            raise RuntimeError("语音会话已过期，请重新点击语音提问")
        return session


def stream_feed(sid: str, pcm: bytes) -> str:
    """喂入一段 PCM（16k 16bit 单声道），返回当前已识别出的中间文字。"""
    session = _get_stream(sid)
    with _lock:
        session["bytes"] += len(pcm)
        if session["bytes"] > MAX_BYTES:
            raise ValueError(f"录音太长，最多 {MAX_SECONDS} 秒")
    recognizer = session["recognizer"]
    with _infer_lock:
        recognizer.AcceptWaveform(pcm)
        try:
            partial = json.loads(recognizer.PartialResult()).get("partial", "")
        except Exception:
            partial = ""
    return normalize_text(partial)


def stream_finish(sid: str) -> str:
    """结束会话，返回最终识别文字并释放资源。"""
    session = _get_stream(sid)
    recognizer = session["recognizer"]
    with _infer_lock:
        try:
            result = json.loads(recognizer.FinalResult())
        except Exception as exc:
            raise RuntimeError(f"识别结果解析失败：{exc}")
    with _lock:
        _streams.pop(sid, None)
    return normalize_text(result.get("text", ""))
