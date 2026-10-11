"""파이프라인을 흐르는 데이터 구조."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Literal

Source = Literal["them", "me"]
Lang = Literal["ko", "ja", "en"]
Kind = Literal["question", "chat", "noise"]


@dataclass
class Utterance:
    """한 번의 발화. 음성이든 시뮬레이션 입력이든 여기로 합류한다."""

    source: Source
    text: str
    lang: Lang = "ko"
    kind: Kind = "chat"
    ts: float = field(default_factory=time.time)
    developer_generated: bool = False

    @property
    def speaker_label(self) -> str:
        return "상대" if self.source == "them" else "나"


@dataclass
class Suggestion:
    """내가 상대에게 말할 수 있는 핵심 의도 하나.

    ``text``는 화면에 표시하는 짧은 핵심어다. 기존 문장형 제안도
    하위 호환을 위해 그대로 받을 수 있으며, ``match_terms``는 부분
    발화와 의미를 대조할 때 사용하는 보조 표현이다.
    """

    index: int
    text: str              # 화면에 표시할 핵심어 또는 기존 문장형 제안
    intent: str            # 핵심 슬롯 (음식 / 장소 / 동행 등)
    gloss: str | None = None   # 구형 문장형 제안의 보조 뜻
    match_terms: tuple[str, ...] = ()  # 부분 발화 매칭용 핵심어·동의 표현
    penalty: float = 0.0   # 반복 패널티 (0=처음 나온 슬롯, 클수록 최근에 반복됨)


@dataclass(frozen=True)
class MatchCandidate:
    """내 발화와 대기 제안 하나를 대조한 결과. 판정 근거 표시용."""

    suggestion: Suggestion
    score: float

    @property
    def passed(self) -> bool:
        from .state import MATCH_THRESHOLD

        return self.score >= MATCH_THRESHOLD


@dataclass(frozen=True)
class SelectionReport:
    """내 발화가 어느 제안을 고른 것으로 판정되었는지에 대한 설명.

    ``chosen_index``가 4이면 어느 제안과도 임계값을 넘지 못해 '그 외'로
    처리된 경우다. ``candidates``는 점수 내림차순이다.
    """

    said: str
    chosen_index: int
    chosen_text: str
    score: float
    threshold: float
    candidates: tuple[MatchCandidate, ...] = ()
    via: str = "voice"   # voice=발화 대조, click=클릭 선택


class State(Enum):
    """갈래 상태 기계."""

    IDLE = "IDLE"                        # 대기 제안 없음
    SUGGESTED = "SUGGESTED"              # 제안 3개 표시중, 내 선택 대기
    AWAITING_REPLY = "AWAITING_REPLY"    # 내가 골랐고 상대 응답 대기
