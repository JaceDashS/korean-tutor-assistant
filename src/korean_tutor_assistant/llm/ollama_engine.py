"""Ollama HTTP API를 사용하는 한국어 튜터 LLM 엔진."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

from ..config import DEFAULT_LLM_MODEL, LLM_CONTEXT, LLM_KEEP_ALIVE, OLLAMA_HOST
from ..knowledge import LocalKnowledgeBase, get_default_knowledge_base
from ..models import Suggestion, Utterance
from ..suggestions import complete_suggestions


logger = logging.getLogger(__name__)


class OllamaError(RuntimeError):
    """Ollama 요청 또는 응답 처리 실패."""


class OllamaEngine:
    def __init__(self, model: str = DEFAULT_LLM_MODEL,
                 host: str = OLLAMA_HOST,
                 knowledge_base: LocalKnowledgeBase | None = None,
                 context: int = LLM_CONTEXT, keep_alive: str = LLM_KEEP_ALIVE) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.knowledge = knowledge_base or get_default_knowledge_base()
        self.context = context
        self.keep_alive = keep_alive
        self.load_seconds = 0.0  # Ollama가 모델을 메모리에 올리는 데 쓴 누적 시간

    def warm_up(self) -> None:
        """첫 사용자 요청의 모델 적재 지연을 줄인다."""
        self._generate(
            "너는 한국어 회화 튜터다.",
            "준비가 되었으면 '준비'라고만 답해라.",
            2,
        )

    def _generate(self, system: str, prompt: str, num_predict: int,
                  output_format: str | None = None) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "system": system,
            "prompt": prompt,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "num_ctx": self.context,
                "num_predict": num_predict,
                "temperature": 0.2,
            },
        }
        if self.model.split(":", 1)[0] in {"qwen3", "qwen3.5", "qwen3.6", "deepseek-r1"}:
            payload["think"] = False
        if output_format is not None:
            payload["format"] = output_format

        request = urllib.request.Request(
            f"{self.host}/api/generate",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                body = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise OllamaError(f"Ollama 요청 실패: {exc}") from exc

        self.load_seconds += body.get("load_duration", 0) / 1e9
        text = str(body.get("response", "")).strip()
        if not text:
            raise OllamaError("Ollama가 빈 응답을 반환했습니다.")
        return text

    @staticmethod
    def _conversation_text(
        context: Sequence[Utterance] | None,
        exclude: Utterance | None = None,
    ) -> str:
        """최근 대화 맥락을 모델이 읽을 수 있는 화자별 텍스트로 만든다."""
        rows = [item for item in list(context or ())[-6:] if item is not exclude]
        if not rows:
            return "(이전 대화 없음)"
        return "\n".join(f"{item.speaker_label}: {item.text}" for item in rows)

    def answer(
        self,
        utterance: Utterance,
        detailed: bool = False,
        conversation_context: Sequence[Utterance] | None = None,
    ) -> str:
        detail_hint = (
            "문법적 근거와 예문을 포함해 조금 더 자세히 설명해라."
            if detailed else "핵심만 2~3문장으로 간결하게 설명해라."
        )
        system = (
            "너는 한국어 회화 튜터다. 답변은 반드시 한국어로 작성한다. "
            "입력 발화가 일본어·영어여도 한국어로 설명한다. "
            f"{detail_hint}"
        )
        history = self._conversation_text(conversation_context, exclude=utterance)
        knowledge = self.knowledge.context_for(
            utterance.text,
            conversation_context=conversation_context,
        )
        knowledge_block = knowledge or "(현재 질문과 직접 연결되는 로컬 규칙을 찾지 못함)"
        prompt = (
            f"최근 대화 맥락(최대 6개 발화):\n{history}\n\n"
            f"현재 상대 발화:\n{utterance.text}\n\n"
            f"관련 로컬 공식 지식:\n{knowledge_block}\n\n"
            "현재 발화에 답변해라. "
            "발음 질문이면 사용자가 규칙명을 말하지 않아도 대상 단어의 "
            "표기 → 실제 발음 → 어떤 소리가 어떻게 바뀌었는지 → 왜 그런지 "
            "순서로 설명해라. 검색된 공식 지식의 조건과 예외를 우선하고, "
            "검색 결과에 없는 규칙을 있는 것처럼 만들지 마라."
        )
        return self._generate(system, prompt, 320 if detailed else 160)

    def reply(
        self,
        utterance: Utterance,
        selected_text: str,
        conversation_context: Sequence[Utterance] | None = None,
    ) -> str:
        """개발자 시뮬레이션용 상대 응답을 한 문장 생성한다."""
        system = (
            "너는 실제 대화 상대다. 반드시 상대 언어로, 사용자의 마지막 발화에 직접 답한다. "
            "최근 대화의 주제와 구체적인 명사를 이어서 말하고, 질문에는 구체적인 정보를 답한다. "
            "'그럼?', '그럼요?', '네?', '그래요?'처럼 내용 없는 맞장구나 되묻기만 하는 답은 금지한다. "
            "사용자의 발화가 질문이면 되묻지 말고 답변문으로 시작한다. 정보가 없으면 맥락에 맞는 자연스러운 예시를 만들어 답한다. "
            "사용자가 자세한 설명을 요청하면 직전 주제의 세부 내용을 말한다. "
            "부연 설명 없이 실제로 말할 자연스러운 한 문장만 출력한다."
        )
        history = self._conversation_text(conversation_context)
        prompt = (
            f"최근 대화 맥락(최대 6개 발화):\n{history}\n\n"
            f"직전 상대 발화: {utterance.text}\n"
            f"사용자의 마지막 발화 또는 선택한 핵심 의도: {selected_text}\n"
            "선택한 값이 '무슨 음식'처럼 짧은 핵심어라면 그 의도를 질문한 것으로 해석해라. "
            "사용자의 마지막 발화에 직접 답하는 상대의 다음 한 문장만 작성해라. "
            "최근 주제와 관련된 내용어를 최소 하나 포함하고, 내용 없는 짧은 맞장구는 쓰지 마라."
        )
        response = self._generate(system, prompt, 80)
        if self._needs_reply_retry(response, selected_text):
            response = self._generate(
                system,
                prompt + (
                    "\n앞선 응답은 내용이 부족했다. 이번에는 직전 주제의 구체적인 사실이나 예를 "
                    "포함해 대답해라. 사용자가 질문했다면 되묻지 말고 답변을 먼저 말해라. "
                    "'네', '그럼', '그래요'만으로 답하지 마라."
                ),
                80,
            )
        return response

    @staticmethod
    def _needs_reply_retry(response: str, selected_text: str) -> bool:
        response_is_question = response.rstrip().endswith(("?", "？"))
        selected_is_question = selected_text.rstrip().endswith(("?", "？"))
        if response_is_question and not selected_is_question:
            return True
        if selected_is_question and response_is_question:
            return True
        compact = re.sub(r"[\s.!?。！？~…]+", "", response)
        return compact in {"그럼", "그럼요", "네", "그래요", "그렇군요"}

    def suggestions(
        self,
        utterance: Utterance,
        conversation_context: Sequence[Utterance] | None = None,
        partial: bool = False,
        avoid: Sequence[str] = (),
    ) -> list[Suggestion]:
        system = (
            "너는 한국어 회화 대화 보조 도구다. 최근 대화 맥락과 상대의 발화를 보고 "
            "사용자가 다음에 말할 수 있는 핵심 질문 주제 3개를 제안한다. "
            "완성 문장을 만들지 말고, '무슨 음식', '인상 깊은 곳'처럼 짧은 한국어 명사구만 출력한다. "
            "각 선택지는 서로 다른 정보 슬롯이어야 하며, '네?', '그럼?' 같은 내용 없는 표현은 금지한다. "
            "부분 발화라면 현재까지 확실한 내용만 사용하고 추측으로 문장을 완성하지 않는다. "
            "반드시 JSON만 출력한다."
        )
        history = self._conversation_text(conversation_context, exclude=utterance)
        phase = (
            "아직 발화가 끝나지 않은 중간 전사다. 의미가 충분히 모인 부분만 사용해라."
            if partial else
            "최종 전사다. 발화에 이미 포함된 정보는 반복하지 말고 남은 정보 슬롯을 골라라."
        )
        avoided = ", ".join(dict.fromkeys(name for name in avoid if name))
        avoid_line = (
            f"최근에 이미 제안한 슬롯이라 피해야 한다: {avoided}\n" if avoided else ""
        )
        prompt = (
            f"최근 대화 맥락(최대 6개 발화):\n{history}\n\n"
            f"{avoid_line}"
            f"상대 언어: {utterance.lang}\n"
            f"처리 단계: {phase}\n"
            f"마지막 상대 발화: {utterance.text}\n"
            "label은 한국어 2~12자 정도의 짧은 핵심어로 작성한다. 문장부호와 의문 어미를 쓰지 않는다. "
            "match_terms에는 사용자가 실제로 말할 법한 짧은 한국어 핵심어를 2~5개 넣는다.\n"
            '형식: {"suggestions":[{"label":"무슨 음식","intent":"음식",'
            '"match_terms":["음식","뭐 먹","먹"]}]}'
        )
        raw = self._generate(system, prompt, 120, output_format="json")
        data = self._parse_json(raw)
        rows = data.get("suggestions")
        if not isinstance(rows, list):
            raise OllamaError("제안 응답에 suggestions 배열이 없습니다.")

        logger.info(
            "llm suggestions raw utterance=%r rows=%d labels=%s",
            utterance.text,
            len(rows),
            [
                str(row.get("label") or row.get("text", "")).strip()
                for row in rows[:3]
                if isinstance(row, dict)
            ],
        )

        suggestions: list[Suggestion] = []
        for index, row in enumerate(rows[:3], start=1):
            if not isinstance(row, dict):
                continue
            # label이 새 형식이고 text는 이전 문장형 형식이다.
            label = str(row.get("label") or row.get("text", "")).strip()
            if not label:
                continue
            gloss = str(row.get("gloss", "")).strip() or None
            raw_terms = row.get("match_terms", ())
            if isinstance(raw_terms, list):
                match_terms = tuple(
                    str(term).strip() for term in raw_terms if str(term).strip()
                )
            else:
                match_terms = ()
            suggestions.append(Suggestion(
                index=index,
                text=label,
                intent=str(row.get("intent", "대화 이어가기")).strip(),
                gloss=gloss if utterance.lang != "ko" else None,
                match_terms=match_terms or (label,),
            ))
        if not suggestions:
            raise OllamaError("유효한 대화 제안이 없습니다.")
        completed = complete_suggestions(suggestions, utterance.text, utterance.lang)
        logger.info(
            "llm suggestions parsed=%d completed=%d labels=%s",
            len(suggestions),
            len(completed),
            [item.text for item in completed],
        )
        return completed

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned).strip()
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            start, end = cleaned.find("{"), cleaned.rfind("}")
            if start < 0 or end <= start:
                raise OllamaError("JSON 응답을 해석할 수 없습니다.")
            try:
                data = json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError as exc:
                raise OllamaError("JSON 응답을 해석할 수 없습니다.") from exc
        if not isinstance(data, dict):
            raise OllamaError("JSON 응답이 객체가 아닙니다.")
        return data
