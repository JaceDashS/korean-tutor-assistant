"""HTTP 요청의 공통 데이터 계약과 입력 제한."""
from __future__ import annotations
from dataclasses import asdict
from ..models import Utterance

API_VERSION = 1
SAMPLE_RATE = 16000
MAX_AUDIO_FRAMES = SAMPLE_RATE * 30
MAX_BODY_BYTES = 3_000_000
# 기본은 PCM16. float32는 이전 클라이언트와의 호환을 위해 계속 받는다.
AUDIO_SAMPLE_BYTES = {"pcm16": 2, "f32": 4}


def encode_utterance(utterance: Utterance) -> dict:
    return asdict(utterance)


def decode_utterance(data: object) -> Utterance:
    if not isinstance(data, dict):
        raise ValueError("utterance must be an object")
    if data.get("source") not in {"me", "them"}:
        raise ValueError("invalid source")
    if data.get("lang", "ko") not in {"ko", "ja", "en"}:
        raise ValueError("invalid language")
    if data.get("kind", "chat") not in {"question", "chat", "noise"}:
        raise ValueError("invalid utterance kind")
    if not isinstance(data.get("text"), str) or len(data["text"]) > 16000:
        raise ValueError("invalid utterance text")
    return Utterance(source=data["source"], text=data["text"],
                     lang=data.get("lang", "ko"), kind=data.get("kind", "chat"))


def decode_context(data: object) -> tuple[Utterance, ...]:
    if not isinstance(data, list) or len(data) > 6:
        raise ValueError("context must contain at most six utterances")
    return tuple(decode_utterance(item) for item in data)


def encode_audio(samples: object) -> dict:
    """16kHz mono 샘플을 PCM16 base64로 만든다. float32의 절반 크기다."""
    import base64
    import numpy as np

    array = np.asarray(samples, dtype=np.float32)
    if array.ndim != 1 or not 0 < array.size <= MAX_AUDIO_FRAMES or not np.isfinite(array).all():
        raise ValueError("STT audio must be finite mono 16kHz samples, at most 30 seconds")
    pcm = (np.clip(array, -1.0, 1.0) * 32767.0).round().astype("<i2")
    return {"audio": base64.b64encode(pcm.tobytes()).decode("ascii"), "encoding": "pcm16"}


def decode_audio(data: dict) -> "np.ndarray":
    """요청의 오디오를 float32 샘플로 복원하고 크기와 값을 검증한다."""
    import base64
    import binascii
    import numpy as np

    encoding = data.get("encoding", "f32")
    width = AUDIO_SAMPLE_BYTES.get(encoding) if isinstance(encoding, str) else None
    if width is None:
        raise ValueError("invalid audio encoding")
    encoded = data.get("audio")
    if not isinstance(encoded, str) or len(encoded) > (MAX_AUDIO_FRAMES * width + 2) // 3 * 4:
        raise ValueError("invalid audio size")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid audio encoding") from exc
    if not raw or len(raw) % width or len(raw) > MAX_AUDIO_FRAMES * width:
        raise ValueError(f"invalid {encoding} audio")
    if encoding == "pcm16":
        return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32767.0
    samples = np.frombuffer(raw, dtype="<f4").copy()
    if not np.isfinite(samples).all():
        raise ValueError("non-finite audio")
    return samples
