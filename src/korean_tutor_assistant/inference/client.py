"""모델을 적재하지 않는 LAN 추론 클라이언트."""
from __future__ import annotations
import base64
import json
import os
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from ..models import Suggestion
from .protocol import API_VERSION, SAMPLE_RATE, MAX_AUDIO_FRAMES, encode_utterance


class InferenceError(RuntimeError):
    """연결 실패 또는 추론 서버 오류."""


class InferenceClient:
    def __init__(self, url: str | None = None, token: str | None = None,
                 timeout: float | None = None) -> None:
        self.url = (url or os.environ.get("KTA_AI_URL", "http://127.0.0.1:8765")).rstrip("/")
        parsed = urlsplit(self.url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError("KTA_AI_URL must be an HTTP(S) origin")
        self.token = token if token is not None else os.environ.get("KTA_AI_TOKEN", "")
        self.timeout = timeout if timeout is not None else float(os.environ.get("KTA_AI_TIMEOUT", "120"))
        if self.timeout <= 0:
            raise ValueError("KTA_AI_TIMEOUT must be positive")
        self._opener = build_opener(ProxyHandler({}))

    def request(self, path: str, payload: dict | None = None) -> dict:
        if not self.token:
            raise InferenceError("KTA_AI_TOKEN을 설정하세요.")
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(self.url + path, data=data,
                          headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                result = json.loads(response.read(3_000_001))
        except HTTPError as exc:
            try:
                reason = json.loads(exc.read(4096)).get("error", "")
            except (ValueError, OSError):
                reason = ""
            raise InferenceError(f"AI 서버 HTTP {exc.code}: {reason or '서버 상태를 확인하세요.'}") from exc
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise InferenceError(f"AI 서버 연결/응답 실패: {type(exc).__name__}") from exc
        if not isinstance(result, dict) or result.get("api_version") != API_VERSION:
            raise InferenceError("지원하지 않는 AI 서버 응답입니다.")
        return result

    def health(self) -> dict:
        return self.request("/health")

    def models(self) -> dict:
        return self.request("/v1/models")

    def configure(self, llm_model: str, stt_model: str) -> dict:
        return self.request("/v1/config", {"llm_model": llm_model, "stt_model": stt_model})


class RemoteLlmEngine:
    def __init__(self, client: InferenceClient | None = None) -> None:
        self.client = client or InferenceClient()

    def warm_up(self) -> None:
        self.client.request("/v1/prepare", {"engine": "llm"})

    def _call(self, operation, utterance, conversation_context=None, **options):
        # 현재 발화의 객체를 맥락과 공유하여 프롬프트 이력에서 중복을 제외한다.
        context = list(conversation_context or ())[-6:]
        return self.client.request("/v1/llm", {
            "operation": operation, "utterance": encode_utterance(utterance),
            "context": [encode_utterance(item) for item in context],
            "current_context_index": next((i for i, item in enumerate(context) if item is utterance), None),
            **options,
        })["result"]

    def answer(self, utterance, detailed=False, conversation_context=None):
        return self._call("answer", utterance, conversation_context, detailed=detailed)

    def reply(self, utterance, selected_text, conversation_context=None):
        return self._call("reply", utterance, conversation_context, selected_text=selected_text)

    def suggestions(self, utterance, conversation_context=None, partial=False, avoid=()):
        rows = self._call("suggestions", utterance, conversation_context, partial=partial, avoid=list(avoid))
        return [Suggestion(**{**row, "match_terms": tuple(row.get("match_terms", ()))}) for row in rows]


class RemoteSttEngine:
    def __init__(self, client: InferenceClient | None = None) -> None:
        self.client = client or InferenceClient()

    def load(self):
        self.client.request("/v1/prepare", {"engine": "stt"})
        return self

    def transcribe(self, audio, language=None):
        import numpy as np
        samples = np.asarray(audio, dtype="<f4")
        if samples.ndim != 1 or not 0 < samples.size <= MAX_AUDIO_FRAMES or not np.isfinite(samples).all():
            raise ValueError("STT audio must be finite mono 16kHz samples, at most 30 seconds")
        result = self.client.request("/v1/stt", {
            "audio": base64.b64encode(samples.tobytes()).decode("ascii"),
            "sample_rate": SAMPLE_RATE, "language": language,
        })
        return result["text"], SimpleNamespace(**result["info"])
