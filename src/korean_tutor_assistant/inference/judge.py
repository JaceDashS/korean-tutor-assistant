"""Kev System One client for independent answer and conversation decisions."""
from __future__ import annotations

import json
import math
from urllib.request import Request, ProxyHandler, build_opener
from .client import InferenceClient, InferenceError

QUESTIONS = {
    "answer": {"type": "noul", "instructions": "This is an utterance made by a learner to a tutor in a Korean lesson. Is the learner asking about Korean itself (such as word meaning, grammar, pronunciation, expressions, or honorifics), or requesting an explanation?"},
    "suggest": {"type": "noul", "instructions": "This is an utterance made by a learner to a tutor in a Korean lesson. Does it contain an experience, information, opinion, or feeling that gives the tutor something to continue the conversation with, or is the learner responding to keep the conversation going? Answer no for backchannels, fillers, fragments, speech-recognition noise, or a question only about Korean."},
}


class JudgeClient:
    """Call the configured Kev server with the benchmark English instructions and thresholds."""
    def __init__(self, url: str, token: str, model: str = "kev-latest") -> None:
        endpoint = InferenceClient(url, token)
        self.url, self.token, self.model = endpoint.url, token, model
        self._opener = build_opener(ProxyHandler({}))

    def _request(self, path: str, payload: dict | None = None) -> dict:
        if not self.token:
            raise InferenceError("판단 서버의 인증 토큰을 입력하세요.")
        request = Request(self.url + path,
                          data=None if payload is None else json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        try:
            with self._opener.open(request, timeout=30) as response:
                result = json.loads(response.read(1_000_001))
            if not isinstance(result, dict):
                raise ValueError("invalid response")
            return result
        except Exception as exc:
            raise InferenceError(f"판단 서버 연결/응답 실패: {type(exc).__name__}") from exc

    def prepare(self) -> None:
        """Verify the selected judge model is served before allowing lesson capture."""
        models = self._request("/v1/models")
        identifiers = {row.get("name") for row in models.get("models", [])}
        if self.model not in identifiers:
            raise InferenceError("판단 서버에 선택한 모델이 없습니다. 모델 이름을 확인하세요.")

    def report_use(self) -> None:
        """Kev에는 사용 알림 경로가 없으므로 요청 로그가 남는 모델 목록을 조회한다."""
        self._request("/v1/models")

    def classify(self, text: str) -> tuple[bool, bool]:
        """Return answer and suggestion flags; malformed scores never become a rule fallback."""
        data = self._request("/v1/systemone", {"state": text, "model": self.model, "questions": QUESTIONS})
        try:
            scores = [float(data["answers"][key]["noul"]) for key in ("answer", "suggest")]
            if any(not math.isfinite(score) or not 0 <= score <= 1 for score in scores):
                raise ValueError("invalid score")
        except (ValueError, KeyError, TypeError) as exc:
            raise InferenceError("판단 서버 점수 형식이 올바르지 않습니다.") from exc
        return scores[0] >= 0.548, scores[1] >= 0.455
