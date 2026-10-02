"""HTTP 요청의 공통 데이터 계약과 입력 제한."""
from __future__ import annotations
from dataclasses import asdict
from ..models import Utterance

API_VERSION = 1
SAMPLE_RATE = 16000
MAX_AUDIO_FRAMES = SAMPLE_RATE * 30
MAX_BODY_BYTES = 3_000_000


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
