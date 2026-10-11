"""LLM 연결 실패 시 화면과 상태 전이를 계속 검증하기 위한 fallback 응답."""

from __future__ import annotations

from collections.abc import Sequence
import random

from .knowledge import get_default_knowledge_base
from .models import Lang, Suggestion, Utterance
from .suggestions import predict_core_suggestions

# ── 답변 ──────────────────────────────────────────────────────
# 답변은 내가 읽는 출력이므로 **항상 한국어**.
_ANSWER_TEMPLATES = [
    "은/는은 문장의 주제를 표시하고, 이/가는 새로 등장하는 대상을 가리킵니다. "
    "이미 아는 것을 말할 때는 은/는, 처음 꺼내는 것을 말할 때는 이/가를 쓰면 자연스러워요.",
    "그 표현은 상황에 따라 뜻이 달라집니다. 공식적인 자리에서는 격식체를, "
    "친한 사이에서는 줄인 형태를 쓰는 편이에요.",
    "짧게 답하면 두 번째 쪽이 자연스럽습니다. 다만 억양을 올리면 되묻는 느낌이 "
    "될 수 있으니 주의하세요.",
]

_DETAIL_SUFFIX = (
    "\n\n조금 더 자세히 보면, 이 표현은 앞선 대화에서 나온 맥락과 이어집니다. "
    "비슷한 상황에서는 아래처럼 바꿔 말할 수도 있어요.\n"
    "  · 격식체: 그렇게 말씀하시면 됩니다\n"
    "  · 일상체: 그렇게 하면 돼요\n"
    "실제 대화에서는 상대와의 관계에 따라 골라 쓰면 자연스럽습니다."
)

_REPLY_TEMPLATES: dict[Lang, tuple[str, ...]] = {
    "ko": (
        "아, 그렇군요. 부산에서는 무엇이 가장 기억에 남았어요?",
        "좋았겠네요. 다음에는 저도 한번 가보고 싶어요.",
    ),
    "ja": (
        "そうなんですね。釜山では何が一番印象に残りましたか?",
        "よかったですね。私も今度行ってみたいです。",
    ),
    "en": (
        "I see. What did you enjoy most in Busan?",
        "That sounds nice. I would like to visit there sometime too.",
    ),
}


def make_answer(
    utt: Utterance,
    detailed: bool = False,
    conversation_context: Sequence[Utterance] | None = None,
) -> str:
    knowledge_answer = get_default_knowledge_base().answer_for(
        utt.text,
        conversation_context=conversation_context,
        detailed=detailed,
    )
    if knowledge_answer:
        return knowledge_answer
    # 목업이므로 질문 원문을 그대로 인용하지 않는다(단어 중간이 잘려 어색해진다).
    body = random.choice(_ANSWER_TEMPLATES)
    return body + (_DETAIL_SUFFIX if detailed else "")


def make_suggestions(lang: Lang, seed: int = 0, text: str = "") -> list[Suggestion]:
    """모델이 없을 때도 짧은 핵심 선택지를 즉시 반환한다."""
    del seed
    return predict_core_suggestions(text, lang)


def make_reply(utt: Utterance, selected_text: str = "") -> str:
    """개발자 시뮬레이션에서 사용할 상대의 다음 발화."""
    return random.choice(_REPLY_TEMPLATES.get(utt.lang, _REPLY_TEMPLATES["ko"]))
