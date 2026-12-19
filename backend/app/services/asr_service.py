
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
MAX_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 1024
_STREAM_TTL = 180

_lock = threading.Lock()
_infer_lock = threading.Lock()
_model = None
_load_error = ""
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
        except Exception as exc:
            _load_error = f"语音模型加载失败：{exc}"
            return False, _load_error


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_to_int(text: str) -> int:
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
    text = (text or "").replace(" ", "").strip()
    if not text:
        return ""

    def year_repl(match: re.Match) -> str:
        digits = "".join(str(_CN_DIGITS.get(ch, "")) for ch in match.group(1))
        return digits + "年" if digits else match.group(0)

    text = re.sub(r"([零一二两三四五六七八九]{4})年", year_repl, text)

    def month_repl(match: re.Match) -> str:
        value = _cn_to_int(match.group(1))
        return f"{value}月" if 1 <= value <= 12 else match.group(0)

    text = re.sub(r"([零一二两三四五六七八九十]{1,3})月", month_repl, text)

    text = text.replace("上一个月", "上个月").replace("这个月", "本月")
    return text


def recognize(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> str:
    if sample_rate != SAMPLE_RATE:
        raise ValueError(f"只接受 {SAMPLE_RATE}Hz 采样率，收到 {sample_rate}")
    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    if len(pcm) > MAX_BYTES:
        raise ValueError(f"录音太长，最多 {MAX_SECONDS} 秒")
    if len(pcm) < SAMPLE_RATE // 4:
        raise ValueError("录音太短，请按住说一句完整的问题")

    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(_model, sample_rate)
    recognizer.SetWords(False)
    chunk = 3200
    with _infer_lock:
        for start in range(0, len(pcm), chunk):
            recognizer.AcceptWaveform(pcm[start:start + chunk])
        try:
            result = json.loads(recognizer.FinalResult())
        except Exception as exc:
            raise RuntimeError(f"识别结果解析失败：{exc}")
    return normalize_text(result.get("text", ""))


def stream_start() -> str:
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
