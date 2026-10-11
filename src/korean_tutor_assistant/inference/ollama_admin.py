"""모델 설치 상태와 모델 해제를 조회하는 Ollama 관리 인터페이스."""
from __future__ import annotations
import json
import os
from urllib.request import Request, build_opener, ProxyHandler
from ..config import OLLAMA_HOST
from .settings import LLM_OPTIONS, ModelOption


class OllamaAdmin:
    def __init__(self, host: str | None = None) -> None:
        self.host = (host or os.environ.get("KTA_OLLAMA_URL", OLLAMA_HOST)).rstrip("/")
        self.opener = build_opener(ProxyHandler({}))

    def _request(self, path: str, payload: dict | None = None) -> dict:
        raw = None if payload is None else json.dumps(payload).encode()
        request = Request(self.host + path, data=raw, headers={"Content-Type": "application/json"})
        with self.opener.open(request, timeout=10) as response:
            return json.loads(response.read())

    def installed(self) -> dict[str, int]:
        return {row["name"]: int(row["size"]) for row in self._request("/api/tags").get("models", [])}

    def unload(self, model: str) -> None:
        self._request("/api/generate", {"model": model, "keep_alive": 0, "stream": False})

    def options(self, installed: dict[str, int]) -> tuple[ModelOption, ...]:
        known = {model.id for model in LLM_OPTIONS}
        extra = tuple(ModelOption(name, name + " · 설치된 모델", round(size / 1024**3 * 1.4 + 1.5, 1),
                                  "설치 용량 기반 추정; 실제 메모리·품질 확인 필요")
                      for name, size in sorted(installed.items()) if name not in known)
        return (*LLM_OPTIONS, *extra)
