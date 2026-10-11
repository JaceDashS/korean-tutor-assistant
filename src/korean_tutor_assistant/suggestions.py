"""부분 발화에서 빠르게 다음 대화 핵심어를 예측한다.

이 모듈은 모델 호출 없이 동작해야 한다. Whisper의 중간 결과가 들어올
때마다 Qwen을 호출하면 GPU 작업이 쌓이고, 선택지가 계속 흔들리기
때문이다. 애매한 경우의 정교한 생성은 최종 발화 경로에서 LLM에 맡긴다.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
import re
from difflib import SequenceMatcher

from .models import Lang, Suggestion
from .triage import is_backchannel, looks_like_question


@dataclass(frozen=True)
class _Cue:
    label: str
    intent: str
    terms: tuple[str, ...]


_TRAVEL_MARKERS = (
    "여행", "놀러", "다녀", "갔", "주말", "휴가", "관광", "釜山", "旅行",
    "travel", "trip", "visited",
)

_TRAVEL_CUES = (
    _Cue("무슨 음식", "음식", ("음식", "먹", "맛", "메뉴", "뭐 먹")),
    _Cue("가장 인상 깊은 곳", "장소", ("인상 깊은 곳", "인상", "장소", "어디", "곳", "야경")),
    _Cue("누구와 함께", "동행", ("누구", "친구", "가족", "함께", "같이")),
    _Cue("여행 소감", "느낌", ("느낌", "어땠", "좋았", "기억", "재미")),
    _Cue("다음 여행 계획", "계획", ("다음", "다시", "가고", "계획")),
    _Cue("여행 중 한 일", "활동", ("무엇을 했", "뭐 했", "했", "구경", "봤", "즐겼")),
)

_GENERAL_CUES = (
    _Cue("구체적인 내용", "내용", ("무엇", "뭐", "구체적", "내용")),
    _Cue("가장 인상 깊은 점", "인상", ("인상", "기억", "좋았", "재미")),
    _Cue("느낀 점", "소감", ("느낌", "어땠", "생각", "소감")),
    _Cue("다음 계획", "계획", ("다음", "앞으로", "계획", "하고 싶")),
    _Cue("함께한 사람", "동행", ("누구", "친구", "가족", "함께", "같이")),
    _Cue("자세한 경험", "경험", ("경험", "언제", "어디서", "처음")),
)

_BACKCHANNELS = {"네", "응", "아", "음", "그렇군요", "맞아요", "なるほど", "はい", "yeah"}


def _compact(text: str) -> str:
    return re.sub(r"\s+|[.,!?~…·。、！？]", "", text).strip().lower()


def is_meaningful_partial(text: str) -> bool:
    """부분 전사에서 선택지를 만들 만큼 의미가 모였는지 판단한다."""
    compact = _compact(text)
    if len(compact) < 5 or compact in {_compact(item) for item in _BACKCHANNELS}:
        return False
    if is_backchannel(text) or looks_like_question(text):
        return False
    return True


def partial_matches_final(partial: str, final: str) -> bool:
    """최종 전사가 이전 부분 전사의 연장인지 보수적으로 확인한다."""
    left, right = _compact(partial), _compact(final)
    if not left or not right:
        return False
    if right.startswith(left) or left in right:
        return True
    if len(left) < 6:
        return False
    return SequenceMatcher(None, left, right).ratio() >= 0.72


def _is_travel(text: str) -> bool:
    compact = _compact(text)
    return any(marker.lower() in compact for marker in _TRAVEL_MARKERS)


def predict_core_suggestions(
    text: str,
    lang: Lang = "ko",
    limit: int = 3,
    penalty: Callable[[str], float] | None = None,
) -> list[Suggestion]:
    """현재 발화에 맞는 짧은 핵심 선택지를 모델 없이 만든다.

    선택지의 표시 언어는 학습자가 읽기 쉬운 한국어로 고정한다. ``lang``은
    API 일관성을 위해 받고, 향후 상대 언어별 핵심어 사전을 확장할 때 쓴다.

    ``penalty``는 슬롯 이름을 받아 반복 감점을 돌려주는 함수다. 큐 후보가
    여섯 개뿐이라 감점은 제외가 아니라 순서 밀기로만 쓰며, 다른 후보가
    모두 소진되면 감점받은 슬롯도 다시 뽑힌다.
    """
    del lang
    cues = _TRAVEL_CUES if _is_travel(text) else _GENERAL_CUES
    compact = _compact(text)
    score_penalty = penalty or (lambda _intent: 0.0)

    def rank(item: tuple[int, _Cue]) -> tuple[float, int, int]:
        index, cue = item
        mentioned = any(term.lower() in compact for term in cue.terms)
        # 감점이 적은 슬롯 → 아직 발화에 안 나온 슬롯 → 원래 순서.
        return (-score_penalty(cue.intent), 0 if mentioned else 1, -index)

    ordered = sorted(enumerate(cues), key=rank, reverse=True)
    selected = [cue for _, cue in ordered[:limit]]
    return [
        Suggestion(
            index=index,
            text=cue.label,
            intent=cue.intent,
            match_terms=cue.terms,
            penalty=round(score_penalty(cue.intent), 3),
        )
        for index, cue in enumerate(selected, start=1)
    ]


def complete_suggestions(
    suggestions: Sequence[Suggestion],
    text: str,
    lang: Lang = "ko",
    limit: int = 3,
) -> list[Suggestion]:
    """LLM이 덜 반환한 제안을 규칙 기반 슬롯으로 보충한다.

    모델이 JSON 형식은 지켰지만 ``suggestions`` 배열에 한두 개만 넣는 경우가
    있다. 화면은 1~3번 선택지를 항상 제공해야 하므로 모델 결과를 우선하고,
    부족한 칸만 같은 발화에 대한 빠른 핵심 슬롯 예측으로 채운다. 마지막에
    번호를 다시 매겨 1, 2, 3이 중간에 비지 않게 한다.
    """
    if limit <= 0:
        return []

    result: list[Suggestion] = []
    seen: set[tuple[str, str]] = set()

    def key(item: Suggestion) -> tuple[str, str]:
        intent = _compact(item.intent)
        label = _compact(item.text)
        # 모델이 intent를 생략해 공통 기본값을 넣은 경우에는 서로 다른
        # label을 같은 슬롯으로 잘못 합치지 않는다.
        if not intent or intent in {"대화이어가기", "이어가기"}:
            return ("label", label)
        return ("intent", intent)

    for item in suggestions:
        if not item.text.strip():
            continue
        item_key = key(item)
        if item_key in seen:
            continue
        result.append(item)
        seen.add(item_key)
        if len(result) >= limit:
            break

    if len(result) < limit:
        for item in predict_core_suggestions(text, lang, limit=limit):
            item_key = key(item)
            if item_key in seen:
                continue
            result.append(item)
            seen.add(item_key)
            if len(result) >= limit:
                break

    return [replace(item, index=index) for index, item in enumerate(result, start=1)]
