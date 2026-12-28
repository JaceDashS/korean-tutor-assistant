"""상대 말이 들어온 뒤 화면에 답이 나올 때까지의 시간을 단계별로 잰다."""

from __future__ import annotations

from dataclasses import dataclass, field
import time

STEP_NAMES = {"judge": "판단", "answer": "답변 생성", "suggestions": "제안 생성", "reply": "상대 응답 생성"}
SHOWN_NAMES = {"answer": "답변", "suggestions": "제안", "reply": "상대 응답"}
# 이미 올라와 있는 모델도 확인에 짧은 시간이 들므로, 이보다 길 때만 다시 불러온 것으로 본다.
LOAD_NOTICE_SECONDS = 0.5


@dataclass
class ResponseTiming:
    """발화 하나를 처리하는 요청들의 시간. 전사에 걸린 시간은 들어가지 않는다."""

    started: float = field(default_factory=time.perf_counter)
    pending: list[str] = field(default_factory=list)
    steps: dict[str, float] = field(default_factory=dict)   # 서버 요청이 실제로 걸린 시간
    shown: dict[str, float] = field(default_factory=dict)   # 입력부터 화면에 나올 때까지
    load_seconds: float = 0.0
    ended: float = 0.0
    failed: bool = False
    mocked: bool = False

    def begin(self, channel: str) -> None:
        self.pending.append(channel)

    def finish(self, channel: str, *, shown: bool) -> None:
        """단계 하나가 끝났음을 기록한다. 화면에 나온 결과면 그 시각도 남긴다."""
        self.ended = time.perf_counter() - self.started
        if channel in self.pending:
            self.pending.remove(channel)
        if shown and channel in SHOWN_NAMES:
            self.shown[channel] = self.ended

    @property
    def seconds(self) -> float:
        """입력부터 마지막 결과까지의 시간. 처리 중이면 지금까지 지난 시간이다."""
        return time.perf_counter() - self.started if self.pending else self.ended

    def caption(self) -> str:
        """시간이 무엇을 뜻하는지 알리는 짧은 이름."""
        if self.pending:
            return "응답을 기다리는 중"
        if not self.steps:
            return "모델에 보낸 요청이 없습니다."
        return "실패까지 걸린 시간" if self.failed else "응답까지 걸린 시간"

    def details(self) -> str:
        """단계별 시간과 함께 알아야 할 점."""
        parts = [f"{STEP_NAMES[name]} {seconds:.1f}초" for name, seconds in self.steps.items()
                 if name not in self.pending]
        if self.pending:
            return " · ".join([*parts, f"{STEP_NAMES[self.pending[0]]} 중…"])
        if not self.steps:
            return ""
        other = self.ended - sum(self.steps.values())
        if other >= 0.05:
            parts.append(f"대기 등 {other:.1f}초")
        if len(self.shown) > 1:
            parts.append(", ".join(f"{SHOWN_NAMES[name]} {seconds:.1f}초"
                                   for name, seconds in self.shown.items()) + "에 표시")
        if self.load_seconds >= LOAD_NOTICE_SECONDS:
            parts.append(f"모델을 다시 불러온 {self.load_seconds:.1f}초 포함")
        if self.mocked:
            parts.append("서버 오류로 가짜 응답을 표시했습니다")
        elif not self.shown and not self.failed:
            parts.append("답변과 제안이 필요 없는 말로 판단")
        return " · ".join(parts)
