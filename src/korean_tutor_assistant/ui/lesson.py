"""수업 화면의 두 칸 — 눌러서 보내는 예시와, 그 답 및 걸린 시간."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..examples import CATEGORIES, EXAMPLES
from ..models import Suggestion, Utterance
from ..timing import ResponseTiming
from .widgets import card, label, set_mark

ALL_EXAMPLES = "전체"
IDLE_TEXT = "예시를 누르면 답변과 걸린 시간이 여기에 나옵니다."
CLOCK_INTERVAL_MS = 100


class ExamplePanel(QWidget):
    """분류별 예시 목록. 누른 문장을 알린다."""

    chosen = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, layout, _header = card("상대가 할 말")
        outer.addWidget(frame)
        self.category = QComboBox()
        self.category.setAccessibleName("예시 분류")
        self.category.addItem(f"{ALL_EXAMPLES} ({len(EXAMPLES)})", ALL_EXAMPLES)
        for category in CATEGORIES:
            count = sum(example.category == category for example in EXAMPLES)
            self.category.addItem(f"{category} ({count})", category)
        self.category.setMaxVisibleItems(self.category.count())
        self.category.currentIndexChanged.connect(self._show_category)
        layout.addWidget(self.category)
        self.items = QListWidget()
        self.items.setObjectName("examples")
        self.items.setWordWrap(True)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setCursor(Qt.PointingHandCursor)
        self.items.itemClicked.connect(lambda item: self.chosen.emit(item.text()))
        layout.addWidget(self.items, 1)
        layout.addWidget(label("누르면 바로 보내고, 매번 새 대화로 시작합니다.", "small"))
        self._show_category()

    def _show_category(self, *_args) -> None:
        category = self.category.currentData()
        self.items.clear()
        self.items.addItems([example.text for example in EXAMPLES
                             if category in (ALL_EXAMPLES, example.category)])


class ChoiceCard(QFrame):
    """제안 하나. 마우스로 누르거나 Enter로 고른다."""

    clicked = Signal(int)

    def __init__(self, index: int, text: str, note: str) -> None:
        super().__init__()
        self.index = index
        self.setObjectName("choice")
        self.setAccessibleName(f"제안 {index}: {text}")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(12)
        number = QLabel(str(index))
        number.setObjectName("badge")
        row.addWidget(number, 0, Qt.AlignTop)
        row.addWidget(label(text), 1)
        if note:
            hint = QLabel(note)
            hint.setObjectName("small")
            row.addWidget(hint, 0, Qt.AlignVCenter)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.index)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self.index)
        else:
            super().keyPressEvent(event)


class ResponsePanel(QWidget):
    """상대의 말 하나와 그에 대한 답변, 제안, 걸린 시간."""

    picked = Signal(int)
    detail_requested = Signal()
    reset_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.cards: list[ChoiceCard] = []
        self._timing: ResponseTiming | None = None
        self._utterance: Utterance | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, layout, header = card("응답")
        outer.addWidget(frame)
        self.btn_detail = QPushButton("더 자세히")
        self.btn_detail.setToolTip("마지막 질문에 더 자세한 답변을 요청합니다.")
        self.btn_detail.clicked.connect(self.detail_requested)
        header.addWidget(self.btn_detail)
        self.btn_reset = QPushButton("새 대화")
        self.btn_reset.setToolTip("지금까지의 대화 맥락을 비웁니다.")
        self.btn_reset.clicked.connect(self.reset_requested)
        header.addWidget(self.btn_reset)

        clock_row = QHBoxLayout()
        clock_row.setSpacing(14)
        self.lbl_clock = QLabel()
        self.lbl_clock.setObjectName("clock")
        clock_row.addWidget(self.lbl_clock)
        notes = QVBoxLayout()
        notes.setSpacing(1)
        self.lbl_caption = QLabel()
        self.lbl_details = label(name="small")
        notes.addStretch(1)
        notes.addWidget(self.lbl_caption)
        notes.addWidget(self.lbl_details)
        notes.addStretch(1)
        clock_row.addLayout(notes, 1)
        layout.addLayout(clock_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("page")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 4, 4, 0)
        body.setSpacing(10)
        self.lbl_utterance = label(name="quote")
        self.lbl_answer = label(name="answer")
        self.lbl_empty = label(IDLE_TEXT, "muted")
        for text in (self.lbl_utterance, self.lbl_answer):
            text.setTextFormat(Qt.PlainText)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.lbl_utterance)
        body.addWidget(self.lbl_answer)
        body.addWidget(self.lbl_empty)
        self.lbl_choices = label("이렇게 이어 갈 수 있어요", "small")
        body.addWidget(self.lbl_choices)
        self._choices = QVBoxLayout()
        self._choices.setSpacing(6)
        body.addLayout(self._choices)
        body.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        self._ticker = QTimer(self)
        self._ticker.setInterval(CLOCK_INTERVAL_MS)
        self._ticker.timeout.connect(self._show_clock)
        self.clear()

    def clear(self) -> None:
        """대화를 비운 첫 화면으로 되돌린다."""
        self._show_utterance(None)
        self.set_timing(None)

    def show_counterpart(self, utterance: Utterance) -> None:
        """상대가 새로 말했을 때 앞의 답을 지우고 그 말을 보인다."""
        self._show_utterance(utterance)

    def show_answer(self, utterance: Utterance, text: str) -> None:
        """답변을 보인다. 지금 보이는 말에 대한 답이 아니면 그 말로 바꾼다."""
        if utterance is not self._utterance:
            self._show_utterance(utterance)
        self.lbl_answer.setText(text)
        self._refresh()

    def set_suggestions(self, suggestions: list[Suggestion], active: bool = True) -> None:
        """제안을 카드로 보인다. ``active``가 아니면 아직 고를 수 없는 예측이다."""
        for old in self.cards:
            old.hide()
            old.deleteLater()
        self.cards = []
        if suggestions:
            self.cards = [ChoiceCard(item.index, item.text, item.gloss or item.intent) for item in suggestions]
            self.cards.append(ChoiceCard(4, "그 외", "위 제안과 다른 내용"))
        for choice in self.cards:
            choice.setEnabled(active)
            choice.clicked.connect(self.picked)
            self._choices.addWidget(choice)
        self._refresh()

    def mark_chosen(self, index: int) -> None:
        """고른 제안을 표시하고 더 고르지 못하게 한다."""
        for choice in self.cards:
            set_mark(choice, "chosen", choice.index == index)
            choice.setEnabled(False)

    def set_timing(self, timing: ResponseTiming | None) -> None:
        """걸린 시간을 보인다. 처리 중이면 끝날 때까지 스스로 갱신한다."""
        self._timing = timing
        if timing is not None and timing.pending:
            self._ticker.start()
        else:
            self._ticker.stop()
        self._show_clock()
        self._refresh()

    def _show_utterance(self, utterance: Utterance | None) -> None:
        self._utterance = utterance
        text = utterance.text if utterance else ""
        if utterance and utterance.developer_generated:
            text = "자동 상대 응답 (내용은 대화 기록에 있습니다)"
        self.lbl_utterance.setText(text)
        self.lbl_answer.clear()
        self.set_suggestions([])

    def _show_clock(self) -> None:
        timing = self._timing
        measured = timing is not None and bool(timing.pending or timing.steps)
        self.lbl_clock.setText(f"{timing.seconds:.1f}초" if measured else "–")
        self.lbl_clock.setEnabled(measured)
        self.lbl_caption.setText(timing.caption() if timing else "응답 시간")
        self.lbl_details.setText(timing.details() if timing else "입력부터 답이 화면에 나올 때까지입니다.")
        self.lbl_details.setVisible(bool(self.lbl_details.text()))

    def _refresh(self) -> None:
        answered = bool(self.lbl_answer.text())
        self.lbl_utterance.setVisible(bool(self.lbl_utterance.text()))
        self.lbl_answer.setVisible(answered)
        self.lbl_choices.setVisible(bool(self.cards))
        self.btn_detail.setEnabled(answered)
        self.lbl_empty.setText(self._empty_text())
        self.lbl_empty.setVisible(not answered and not self.cards)

    def _empty_text(self) -> str:
        """답도 제안도 없을 때 그 이유."""
        timing = self._timing
        if timing is None:
            return IDLE_TEXT
        if timing.pending:
            return "답을 만드는 중입니다…"
        if timing.failed:
            return "답을 받지 못했습니다. 위쪽의 서버 문제 안내를 확인하세요."
        if timing.steps and not timing.shown:
            return "이 말에는 답변이나 제안을 내지 않습니다."
        return ""
