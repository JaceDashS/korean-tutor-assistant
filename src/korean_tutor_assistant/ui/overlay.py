"""반투명 오버레이 — 통화 화면 위에 얹는 텍스트 전용 창.

설계 원칙
  1. **텍스트만.** 버튼·체크박스·테두리 같은 UI 부품을 두지 않는다.
     조작은 컨트롤 창과 단축키로 한다.
  2. **아무 배경 위에서도 읽혀야 한다.** 통화 화면은 밝을 수도 어두울 수도 있으므로
     어두운 스크림(scrim)을 깔고 그 위에 밝은 글자를 얹는다.
  3. **위계가 한눈에.** 맥락(흐림) → 본문(밝음) → 힌트(아주 흐림)의 3단 명도.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, QTimer, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QScreen,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

# ── 팔레트 ────────────────────────────────────────────────────
SCRIM = QColor(14, 15, 18, 224)      # 본체 배경
HAIRLINE = QColor(255, 255, 255, 28)  # 1px 테두리
TEXT = "#EEF1F5"
DIM = "#8E959F"
DIMMER = "#5A616B"
ACCENT = "#7AA2F7"     # 제안
ACCENT_Q = "#E8C07D"   # 질문
RADIUS = 14
RESIZE_MARGIN = 8
MIN_SIZE = QSize(360, 160)
DEFAULT_SIZE = QSize(520, 240)
MAX_SIZE = QSize(760, 800)

_CURSORS = {
    "left": Qt.SizeHorCursor,
    "right": Qt.SizeHorCursor,
    "top": Qt.SizeVerCursor,
    "bottom": Qt.SizeVerCursor,
    "top-left": Qt.SizeFDiagCursor,
    "bottom-right": Qt.SizeFDiagCursor,
    "top-right": Qt.SizeBDiagCursor,
    "bottom-left": Qt.SizeBDiagCursor,
}


def _resized_geometry(start: QRect, edges: str, delta: QPoint,
                      minimum: QSize = MIN_SIZE,
                      maximum: QSize = MAX_SIZE) -> QRect:
    """드래그 방향과 최소 크기를 반영한 새 창 영역을 계산한다."""
    left, top = start.left(), start.top()
    right, bottom = start.right(), start.bottom()

    if "left" in edges:
        left = min(start.left() + delta.x(), right - minimum.width() + 1)
        left = max(left, right - maximum.width() + 1)
    elif "right" in edges:
        right = max(start.right() + delta.x(), left + minimum.width() - 1)
        right = min(right, left + maximum.width() - 1)

    if "top" in edges:
        top = min(start.top() + delta.y(), bottom - minimum.height() + 1)
        top = max(top, bottom - maximum.height() + 1)
    elif "bottom" in edges:
        bottom = max(start.bottom() + delta.y(), top + minimum.height() - 1)
        bottom = min(bottom, top + maximum.height() - 1)

    return QRect(left, top, right - left + 1, bottom - top + 1)


def _size_for_dpi(size: QSize, old_dpr: float, new_dpr: float) -> QSize:
    """화면 DPI가 바뀌어도 창의 물리적인 표시 크기를 유지한다."""
    if old_dpr <= 0 or new_dpr <= 0:
        return QSize(size.width(), size.height())
    scale = old_dpr / new_dpr
    return QSize(
        max(1, round(size.width() * scale)),
        max(1, round(size.height() * scale)),
    )


def _label(text: str = "", size: int = 13, color: str = TEXT,
           weight: int = QFont.Normal, spacing: float = 0.0) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.NoTextInteraction)
    font = QFont()
    font.setPointSize(size)
    font.setWeight(weight)  # type: ignore[arg-type]
    if spacing:
        font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    lab.setFont(font)
    lab.setStyleSheet(f"color: {color}; background: transparent;")
    return lab


class SuggestionRow(QWidget):
    """제안 한 줄. 핵심어와 정보 슬롯을 표시한다."""

    clicked = Signal(int)

    def __init__(
        self,
        index: int,
        text: str,
        intent: str,
        gloss: str | None,
        interactive: bool = True,
    ) -> None:
        super().__init__()
        self.index = index
        self._interactive = interactive
        self.setCursor(Qt.PointingHandCursor if interactive else Qt.ArrowCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._hover = False
        self._selected = False

        # 번호를 별도 칼럼으로 둔다. 한 줄로 붙이면 문장이 줄바꿈될 때
        # 둘째 줄이 번호 아래로 흘러들어 정렬이 깨진다(일본어에서 특히 자주 발생).
        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 8, 10, 8)
        outer.setSpacing(10)

        num = _label(str(index), size=12, color=ACCENT, weight=QFont.Bold)
        num.setFixedWidth(12)
        num.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        outer.addWidget(num)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        col.addWidget(_label(text, size=13, weight=QFont.DemiBold))
        if gloss:
            col.addWidget(_label(gloss, size=11, color=DIM))
        col.addWidget(_label(intent, size=10, color=DIMMER))
        outer.addLayout(col, 1)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._interactive:
            self.clicked.emit(self.index)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(0, 0, -1, -1), 8, 8)
        if self._selected:
            p.fillPath(path, QColor(122, 162, 247, 72))
            p.setPen(QColor(122, 162, 247, 150))
            p.drawPath(path)
        elif self._hover:
            p.fillPath(path, QColor(255, 255, 255, 16))


class OverlayWindow(QWidget):
    picked = Signal(int)
    detail_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.resize(DEFAULT_SIZE)
        self._desired_size = QSize(DEFAULT_SIZE)
        self.setMouseTracking(True)
        self._drag: QPoint | None = None
        self._native_move = False
        self._resize_edges: str | None = None
        self._resize_start_global: QPoint | None = None
        self._resize_start_geometry: QRect | None = None
        self._height_user_resized = False
        self._screen_signal_connected = False
        self._screen_dpr: float | None = None
        self._screen_change_serial = 0
        self._suggestion_rows: list[SuggestionRow] = []

        # 투명 레이어 창의 바깥쪽 그래픽 효과는 Windows의 dirty 영역을 창 밖으로 확장할 수 있습니다.

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(0)

        self.lab_meta = _label(size=9, color=DIMMER, spacing=1.4)
        self.lab_source = _label(size=12, color=DIM)
        self.lab_source.setContentsMargins(0, 3, 0, 0)
        root.addWidget(self.lab_meta)
        root.addWidget(self.lab_source)

        self.rule = QWidget()
        self.rule.setFixedHeight(1)
        self.rule.setStyleSheet("background: rgba(255,255,255,22);")
        self.rule.setContentsMargins(0, 0, 0, 0)
        root.addSpacing(11)
        root.addWidget(self.rule)
        root.addSpacing(11)

        self.body = QVBoxLayout()
        self.body.setSpacing(4)
        root.addLayout(self.body)

        self.lab_hint = _label(size=9, color=DIMMER, spacing=0.8)
        root.addSpacing(10)
        root.addWidget(self.lab_hint)

        self.show_idle()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        window = self.windowHandle()
        if window is not None and not self._screen_signal_connected:
            window.screenChanged.connect(self._on_screen_changed)
            self._screen_signal_connected = True
        screen = self.screen()
        if screen is not None and self._screen_dpr is None:
            self._screen_dpr = screen.devicePixelRatio()
        self._update_screen_limits(screen)

    def _screen_maximum(self, screen: QScreen) -> QSize:
        available = screen.availableGeometry()
        return QSize(
            min(MAX_SIZE.width(), max(MIN_SIZE.width(), available.width() - 40)),
            min(MAX_SIZE.height(), max(MIN_SIZE.height(), available.height() - 40)),
        )

    def _update_screen_limits(self, screen: QScreen | None,
                              clamp_position: bool = False) -> None:
        if screen is None:
            return

        available = screen.availableGeometry()
        maximum = self._screen_maximum(screen)

        width = min(max(self.width(), MIN_SIZE.width()), maximum.width())
        height = min(max(self.height(), MIN_SIZE.height()), maximum.height())
        geometry = QRect(self.x(), self.y(), width, height)
        if clamp_position and not available.intersects(geometry):
            geometry.moveTo(
                available.left() + max(0, (available.width() - width) // 2),
                available.top() + max(0, (available.height() - height) // 2),
            )
        size_changed = geometry.size() != self.size()
        if geometry != self.geometry():
            self.setGeometry(geometry)
        if size_changed:
            self._desired_size = QSize(width, height)

    def _on_screen_changed(self, screen: QScreen) -> None:
        old_dpr = self._screen_dpr
        new_dpr = screen.devicePixelRatio()
        self._screen_dpr = new_dpr
        target_size = QSize(self._desired_size)
        if old_dpr is not None and abs(old_dpr - new_dpr) > 0.01:
            target_size = _size_for_dpi(target_size, old_dpr, new_dpr)
        self._desired_size = target_size
        self._screen_change_serial += 1
        serial = self._screen_change_serial
        QTimer.singleShot(
            100,
            lambda: self._apply_screen_change(screen, target_size, serial),
        )

    def _apply_screen_change(self, screen: QScreen, size: QSize,
                             serial: int) -> None:
        if serial != self._screen_change_serial:
            return
        maximum = self._screen_maximum(screen)
        width = min(maximum.width(), max(MIN_SIZE.width(), size.width()))
        height = min(maximum.height(), max(MIN_SIZE.height(), size.height()))
        self._desired_size = QSize(width, height)
        self.resize(self._desired_size)
        self._update_screen_limits(screen, clamp_position=True)

    def _fit_position_to_screen(self, screen: QScreen | None) -> None:
        if screen is None:
            return
        available = screen.availableGeometry()
        x = min(
            max(self.x(), available.left()),
            available.right() - self.width() + 1,
        )
        y = min(
            max(self.y(), available.top()),
            available.bottom() - self.height() + 1,
        )
        self.move(x, y)

    # ── 배경 ─────────────────────────────────────────────────
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(0, 0, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, RADIUS, RADIUS)
        p.fillPath(path, SCRIM)
        p.setPen(HAIRLINE)
        p.drawPath(path)

    # ── 드래그 이동·리사이즈 ─────────────────────────────────
    def _hit_test_resize_edge(self, pos: QPoint) -> str | None:
        left = pos.x() <= RESIZE_MARGIN
        right = pos.x() >= self.width() - RESIZE_MARGIN - 1
        top = pos.y() <= RESIZE_MARGIN
        bottom = pos.y() >= self.height() - RESIZE_MARGIN - 1

        vertical = "left" if left else "right" if right else ""
        horizontal = "top" if top else "bottom" if bottom else ""
        if vertical and horizontal:
            return f"{horizontal}-{vertical}"
        return vertical or horizontal or None

    def _update_resize_cursor(self, pos: QPoint) -> None:
        edge = self._hit_test_resize_edge(pos)
        self.setCursor(_CURSORS.get(edge, Qt.ArrowCursor))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return

        global_pos = event.globalPosition().toPoint()
        edge = self._hit_test_resize_edge(event.position().toPoint())
        if edge:
            self._resize_edges = edge
            self._resize_start_global = global_pos
            self._resize_start_geometry = self.geometry()
            self._drag = None
            event.accept()
            return

        window = self.windowHandle()
        if window is not None and window.startSystemMove():
            # DPI가 다른 화면 사이의 이동은 Windows가 좌표와 크기를 함께 변환하도록 맡긴다.
            self._native_move = True
            self._drag = None
            event.accept()
            return

        self._drag = global_pos - self.frameGeometry().topLeft()
        self._native_move = False
        self._resize_edges = None
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        global_pos = event.globalPosition().toPoint()
        if self._native_move:
            event.accept()
            return

        if (
            self._resize_edges
            and self._resize_start_global is not None
            and self._resize_start_geometry is not None
            and event.buttons() & Qt.LeftButton
        ):
            delta = global_pos - self._resize_start_global
            geometry = _resized_geometry(
                self._resize_start_geometry,
                self._resize_edges,
                delta,
                maximum=self._screen_maximum(self.screen())
                if self.screen() is not None else MAX_SIZE,
            )
            if "top" in self._resize_edges or "bottom" in self._resize_edges:
                self._height_user_resized = True
            self._desired_size = QSize(geometry.size())
            self.setGeometry(geometry)
            event.accept()
            return

        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(global_pos - self._drag)
            event.accept()
            return

        self._update_resize_cursor(event.position().toPoint())
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        native_move = self._native_move
        self._native_move = False
        self._drag = None
        self._resize_edges = None
        self._resize_start_global = None
        self._resize_start_geometry = None
        self._update_resize_cursor(event.position().toPoint())
        if not native_move:
            self._fit_position_to_screen(self.screen())
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4):
            self.picked.emit(key - Qt.Key_0)
        elif key == Qt.Key_0 and event.modifiers() & Qt.ControlModifier:
            self.reset_geometry()
        elif key == Qt.Key_D:
            self.detail_requested.emit()
        elif key == Qt.Key_Escape:
            self.hide()

    def reset_geometry(self) -> None:
        """창이 과도하게 커졌을 때 기본 크기와 위치로 되돌린다."""
        self._height_user_resized = False
        self._desired_size = QSize(DEFAULT_SIZE)
        self.resize(DEFAULT_SIZE)
        screen = self.screen()
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.move(available.right() - self.width() - 40, available.top() + 60)

    # ── 본문 교체 ────────────────────────────────────────────
    def _clear_body(self) -> None:
        self._suggestion_rows = []
        while self.body.count():
            item = self.body.takeAt(0)
            if item.widget():
                item.widget().setParent(None)

    def _set_header(self, meta: str, source: str, show_rule: bool = True) -> None:
        self.lab_meta.setText(meta)
        self.lab_source.setText(source)
        self.lab_source.setVisible(bool(source))
        self.rule.setVisible(show_rule)

    def show_idle(self) -> None:
        self._clear_body()
        self._set_header("대기 중", "", show_rule=False)
        self.body.addWidget(_label("상대의 발화를 기다리는 중입니다.", size=12, color=DIMMER))
        self.lab_hint.setText("보더 드래그로 크기 조절   Ctrl+0 크기 초기화   ESC 숨기기")

    def show_answer(self, meta: str, question: str, answer: str) -> None:
        self._clear_body()
        self.lab_meta.setStyleSheet(f"color: {ACCENT_Q}; background: transparent;")
        self._set_header(meta, question)
        body = _label(answer, size=13)
        body.setStyleSheet(f"color: {TEXT}; background: transparent; line-height: 160%;")
        self.body.addWidget(body)
        self.lab_hint.setText("D 자세히")
        self._fit()

    def show_suggestions(
        self,
        meta: str,
        context: str,
        suggestions: list,
        preview: bool = False,
        answer_text: str = "",
    ) -> None:
        self._clear_body()
        self.lab_meta.setStyleSheet(f"color: {DIMMER}; background: transparent;")
        self._set_header(f"{meta} · 예측" if preview else meta, context)
        if answer_text:
            self.body.addWidget(_label(answer_text, size=13))
        for s in suggestions:
            row = SuggestionRow(s.index, s.text, s.intent, s.gloss, interactive=not preview)
            if not preview:
                row.clicked.connect(self.picked)
            self._suggestion_rows.append(row)
            self.body.addWidget(row)
        other = SuggestionRow(
            4,
            "그 외",
            "위 핵심어와 다른 내용",
            None,
            interactive=not preview,
        )
        if not preview:
            other.clicked.connect(self.picked)
        self._suggestion_rows.append(other)
        self.body.addWidget(other)
        self.lab_hint.setText(
            "발화가 끝나면 선택 가능" if preview else "1 · 2 · 3 · 4 선택   클릭도 가능"
        )
        self._fit()

    def show_waiting(
        self,
        chosen_text: str,
        score: float,
        selected_index: int | None = None,
    ) -> None:
        """AWAITING_REPLY — 선택 항목을 강조하고 상대 응답을 기다린다."""
        if selected_index is not None and self._suggestion_rows:
            for row in self._suggestion_rows:
                row.set_selected(row.index == selected_index)
            self._clear_header_for_waiting(chosen_text)
            self.lab_hint.setText(f"상대의 다음 응답을 기다리는 중… · 매칭 {score:.2f}")
            self._fit()
            return

        self._clear_body()
        self.lab_meta.setStyleSheet(f"color: {DIMMER}; background: transparent;")
        self._set_header("선택함", chosen_text)
        self.body.addWidget(_label("상대의 응답을 기다리는 중…", size=12, color=DIMMER))
        self.lab_hint.setText(f"매칭 {score:.2f}")
        self._fit()

    def _clear_header_for_waiting(self, chosen_text: str) -> None:
        self.lab_meta.setStyleSheet(f"color: {ACCENT}; background: transparent;")
        self._set_header("선택됨", chosen_text)

    def show_note(self, note: str) -> None:
        self._clear_body()
        self.lab_meta.setStyleSheet(f"color: {DIMMER}; background: transparent;")
        self._set_header("대기 중", "", show_rule=False)
        self.body.addWidget(_label(note, size=12, color=DIMMER))
        self.lab_hint.setText("보더 드래그로 크기 조절   Ctrl+0 크기 초기화   ESC 숨기기")
        self._fit()

    def _fit(self) -> None:
        """내용에 맞춰 높이를 조정하되 사용자가 바꾼 크기는 보존한다."""
        self.layout().activate()
        maximum = self._screen_maximum(self.screen()) if self.screen() is not None else MAX_SIZE
        desired_height = self.sizeHint().height()
        if self._height_user_resized:
            desired_height = max(self.height(), desired_height)
        desired_height = min(maximum.height(), max(MIN_SIZE.height(), desired_height))
        width = min(maximum.width(), max(MIN_SIZE.width(), self.width()))
        self.resize(width, desired_height)
        self._desired_size = QSize(width, desired_height)
