"""모델을 적재하지 않는 LAN 추론 클라이언트."""
from __future__ import annotations
import json
import os
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from ..models import Suggestion
from .protocol import API_VERSION, SAMPLE_RATE, encode_audio, encode_utterance


class InferenceError(RuntimeError):
    """연결 실패 또는 추론 서버 오류."""


@dataclass(frozen=True)
class ServerProfile:
    """앱에서 고를 수 있는 AI 서버 하나."""
    name: str
    url: str
    token: str


def load_server_profiles(path: str | os.PathLike[str]) -> tuple[list[ServerProfile], str]:
    """Model Lab과 같은 servers 설정 파일에서 서버 목록과 시작 서버 이름을 읽는다."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    servers = data.get("servers") if isinstance(data, dict) else None
    if not isinstance(servers, dict) or not servers:
        raise ValueError("KTA_AI_SERVERS file needs a non-empty servers object")
    profiles = []
    for name, entry in servers.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("url"), str) or not isinstance(entry.get("token"), str):
            raise ValueError(f"server {name!r} needs url and token strings")
        profiles.append(ServerProfile(name, entry["url"], entry["token"]))
    default = data.get("default", profiles[0].name)
    if default not in servers:
        raise ValueError(f"default server {default!r} is not in servers")
    return profiles, default


class InferenceClient:
    def __init__(self, url: str | None = None, token: str | None = None,
                 timeout: float | None = None) -> None:
        self.retarget(url or os.environ.get("KTA_AI_URL", "http://127.0.0.1:8765"),
                      token if token is not None else os.environ.get("KTA_AI_TOKEN", ""))
        self.timeout = timeout if timeout is not None else float(os.environ.get("KTA_AI_TIMEOUT", "120"))
        if self.timeout <= 0:
            raise ValueError("KTA_AI_TIMEOUT must be positive")
        self._opener = build_opener(ProxyHandler({}))

    def retarget(self, url: str, token: str) -> None:
        """이후 요청을 다른 AI 서버로 보낸다. 같은 클라이언트를 쓰는 엔진도 함께 바뀐다."""
        url = url.rstrip("/")
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError("KTA_AI_URL must be an HTTP(S) origin")
        self.url = url
        self.token = token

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

    def report_use(self) -> None:
        """추론 요청 없이 수업이 이어지는 동안 서버가 유휴로 판단되지 않게 한다."""
        self.request("/v1/activity", {"active": True})

    def configure(self, llm_model: str, stt_model: str) -> dict:
        return self.request("/v1/config", {"llm_model": llm_model, "stt_model": stt_model})


class RemoteLlmEngine:
    def __init__(self, client: InferenceClient | None = None) -> None:
        self.client = client or InferenceClient()
        self.load_seconds = 0.0  # 마지막 요청에서 서버가 모델을 다시 불러온 시간

    def warm_up(self) -> None:
        self.client.request("/v1/prepare", {"engine": "llm"})

    def _call(self, operation, utterance, conversation_context=None, **options):
        # 현재 발화의 객체를 맥락과 공유하여 프롬프트 이력에서 중복을 제외한다.
        context = list(conversation_context or ())[-6:]
        self.load_seconds = 0.0
        response = self.client.request("/v1/llm", {
            "operation": operation, "utterance": encode_utterance(utterance),
            "context": [encode_utterance(item) for item in context],
            "current_context_index": next((i for i, item in enumerate(context) if item is utterance), None),
            **options,
        })
        # 이 값을 보내지 않는 이전 서버도 그대로 쓸 수 있다.
        self.load_seconds = float(response.get("load_seconds", 0.0))
        return response["result"]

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
        result = self.client.request("/v1/stt", {
            **encode_audio(audio), "sample_rate": SAMPLE_RATE, "language": language,
        })
        return result["text"], SimpleNamespace(**result["info"])
