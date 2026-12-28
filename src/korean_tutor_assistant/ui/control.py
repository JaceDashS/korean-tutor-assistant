"""컨트롤 창 — 수업, 시작 준비, 개발자 도구. 오버레이에는 아무 조작 부품도 두지 않는다.

여기서 발화를 '선택'하거나 입력하면 수업 탭과 오버레이 창에 결과가 뜬다.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QTabWidget,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QApplication,
    QMessageBox,
)

from ..models import SelectionReport, Suggestion, Utterance
from ..timing import ResponseTiming
from .appearance import COLORS, THEMES, app_icon, apply_theme, load_theme, save_theme
from .lesson import ExamplePanel, ResponsePanel
from .setup import SetupPanel
from .widgets import card, label, set_mark

TONE_ROLE = Qt.UserRole + 1


class ControlWindow(QWidget):
    submitted = Signal(str, str)        # source, text
    partial_submitted = Signal(str, str, bool)  # source, text, final
    mic_test_requested = Signal(str)     # 마이크 발화를 보낼 화자
    mic_test_stop_requested = Signal()
    promote_requested = Signal(str)     # 전사 줄 → 질문 승격
    detail_requested = Signal()
    reset_requested = Signal()
    overlay_visible = Signal(bool)
    overlay_on_top = Signal(bool)
    overlay_opacity = Signal(float)
    recording_toggled = Signal(bool)
    listening_toggled = Signal(bool)
    developer_mode_toggled = Signal(bool)
    models_refresh_requested = Signal()
    models_apply_requested = Signal(str, str)
    server_selected = Signal(str)
    picked = Signal(int)                # 누른 제안 번호, 4는 그 외

    def closeEvent(self, event) -> None:
        """Closing the control window also exits the overlay and application."""
        super().closeEvent(event)
        QApplication.instance().quit()

    def __init__(self, settings=None) -> None:
        super().__init__()
        self.setWindowTitle("한국어 튜터 도우미")
        self.setWindowIcon(app_icon())
        self.resize(1080, 860)
        self._pending: list = []
        self._llm_status_text = "대기"
        self._stt_status_text = "대기"
        self._simulation_enabled = False
        self._started = False
        self._mic_test_running = False
        self._pipeline_statuses: dict[str, str] = {}
        self._pipeline_busy = False
        self.theme = load_theme()

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        root.addLayout(self._build_heading())
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        from ..workspace import PipelineSettings
        self.setup = SetupPanel(settings or PipelineSettings())
        self._add_page("시작 준비", self.setup)
        lesson = self._build_lesson()
        self.tabs.addTab(lesson, "수업")
        # 예전 공용 서버 선택 API와 이어진 부품이라 화면에는 보이지 않게 두고 유지한다.
        legacy_models = self._build_models()
        legacy_models.setParent(self)
        legacy_models.hide()
        self._add_page("개발자 도구", self._build_sim(), self._build_selection())

        apply_theme(QApplication.instance(), self, self.theme)
        self.theme_selector.currentIndexChanged.connect(self._change_theme)
        self._set_started(False)
        self.set_state("IDLE", 0, 0)
        self._show_voice_input(False)
        self._show_readiness()

    def _add_page(self, title: str, *widgets: QWidget) -> None:
        """세로로 긴 내용을 스크롤할 수 있는 탭으로 넣는다."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 10, 6, 0)
        layout.setSpacing(12)
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch(1)
        scroll.setWidget(content)
        self.tabs.addTab(scroll, title)

    def _build_heading(self) -> QHBoxLayout:
        heading = QHBoxLayout()
        heading.setSpacing(10)
        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(28, 28))
        heading.addWidget(icon)
        title = QLabel("한국어 튜터 도우미")
        title.setObjectName("title")
        heading.addWidget(title)
        heading.addStretch(1)
        self.lbl_ready = QLabel()
        self.lbl_ready.setObjectName("pill")
        heading.addWidget(self.lbl_ready)
        self.theme_selector = QComboBox()
        self.theme_selector.setAccessibleName("화면 테마")
        for key, name in THEMES.items():
            self.theme_selector.addItem(name, key)
        self.theme_selector.setCurrentIndex(self.theme_selector.findData(self.theme))
        heading.addWidget(self.theme_selector)
        return heading

    # ── 수업 ─────────────────────────────────────────────────
    def _build_lesson(self) -> QWidget:
        """왼쪽에서 예시를 누르면 오른쪽에 답과 걸린 시간이 나오는 한 화면."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(12)
        self.lbl_problem = label(name="problem")
        self.lbl_problem.hide()
        layout.addWidget(self.lbl_problem)
        layout.addWidget(self._build_notice())
        self.voice_card = self._build_voice()
        layout.addWidget(self.voice_card)

        self.examples = ExamplePanel()
        self.examples.chosen.connect(self._send_example)
        self.response = ResponsePanel()
        self.response.picked.connect(self.picked)
        self.response.detail_requested.connect(self.detail_requested)
        self.response.reset_requested.connect(self.reset_requested)
        results = QSplitter(Qt.Vertical)
        results.setHandleWidth(12)
        results.setChildrenCollapsible(False)
        results.addWidget(self.response)
        results.addWidget(self._build_transcript())
        results.setStretchFactor(0, 4)
        results.setStretchFactor(1, 1)
        results.setSizes([560, 130])
        columns = QSplitter(Qt.Horizontal)
        columns.setHandleWidth(12)
        columns.setChildrenCollapsible(False)
        self.examples.setMinimumWidth(240)
        self.response.setMinimumWidth(320)
        columns.addWidget(self.examples)
        columns.addWidget(results)
        columns.setStretchFactor(0, 2)
        columns.setStretchFactor(1, 3)
        columns.setSizes([380, 620])
        layout.addWidget(columns, 1)
        layout.addLayout(self._build_overlay_options())
        return page

    def _build_notice(self) -> QWidget:
        """모델을 준비하지 않았을 때 무엇을 해야 하는지 알린다."""
        self.notice = QFrame()
        self.notice.setObjectName("notice")
        row = QHBoxLayout(self.notice)
        row.setContentsMargins(14, 6, 8, 6)
        self.lbl_notice = label()
        row.addWidget(self.lbl_notice, 1)
        self.btn_open_setup = QPushButton("시작 준비로 가기")
        self.btn_open_setup.clicked.connect(lambda: self.tabs.setCurrentIndex(0))
        row.addWidget(self.btn_open_setup)
        return self.notice

    def _send_example(self, text: str) -> None:
        """앞 예시가 답과 시간에 섞이지 않도록 대화를 비우고 보낸다."""
        self.reset_requested.emit()
        self._set_started(self._simulation_enabled)
        self.submitted.emit("them", text)

    def set_timing(self, timing: ResponseTiming | None) -> None:
        self.response.set_timing(timing)

    def show_answer(self, utterance: Utterance, text: str) -> None:
        self.response.show_answer(utterance, text)

    # ── 준비 상태 ────────────────────────────────────────────
    def set_pipeline_status(self, statuses: dict[str, str]) -> None:
        """모델 준비 결과를 창 위쪽과 수업 탭에 반영한다."""
        self._pipeline_statuses = statuses
        self._show_readiness()

    def set_pipeline_busy(self, busy: bool) -> None:
        """준비 중에는 보내도 처리되지 않으므로 예시를 잠근다."""
        self._pipeline_busy = busy
        self.examples.setEnabled(not busy)
        self._show_readiness()

    def _show_readiness(self) -> None:
        statuses = self._pipeline_statuses.values()
        failed = [value for value in statuses if value != "준비 완료"]
        if self._pipeline_busy:
            text, tone, notice = "모델 준비 중", "warn", "모델을 준비하는 중입니다. 끝나면 예시를 누를 수 있습니다."
        elif not statuses:
            text, tone, notice = "모델 준비 전", "", "아직 모델을 준비하지 않았습니다. 서버가 꺼져 있으면 답이 나오지 않습니다."
        elif failed:
            text, tone, notice = "준비 실패", "bad", "준비하지 못한 모델이 있습니다. 시작 준비에서 이유를 확인하세요."
        elif not self.lbl_problem.isHidden():
            text, tone, notice = "서버 문제", "bad", ""
        else:
            text, tone, notice = "준비 완료", "good", ""
        self.lbl_ready.setText(text)
        set_mark(self.lbl_ready, "tone", tone)
        self.lbl_notice.setText(notice)
        self.notice.setVisible(bool(notice))

    def _change_theme(self, index: int) -> None:
        selected = self.theme_selector.itemData(index)
        try:
            save_theme(selected)
        except (OSError, ValueError) as exc:
            self.theme_selector.blockSignals(True)
            self.theme_selector.setCurrentIndex(self.theme_selector.findData(self.theme))
            self.theme_selector.blockSignals(False)
            QMessageBox.warning(self, "테마 저장 실패", f"테마를 저장하지 못했습니다: {exc}")
            return
        apply_theme(QApplication.instance(), self, selected)
        for rows in (self.list_transcript, self.list_selection):
            for index in range(rows.count()):
                self._paint_row(rows.item(index))

    def _build_models(self) -> QWidget:
        box, lay, _header = card("AI 서버 모델")
        # 서버 목록 설정이 없으면 서버 줄을 숨기고 시작할 때 정한 서버만 쓴다.
        self.server_row = QWidget()
        server_lay = QHBoxLayout(self.server_row)
        server_lay.setContentsMargins(0, 0, 0, 0)
        self.cmb_server = QComboBox()
        server_lay.addWidget(QLabel("서버"))
        server_lay.addWidget(self.cmb_server, 1)
        self.server_row.setVisible(False)
        self.cmb_server.currentIndexChanged.connect(
            lambda _index: self.server_selected.emit(self.cmb_server.currentText()))
        lay.addWidget(self.server_row)
        row = QHBoxLayout()
        self.cmb_llm_model = QComboBox()
        self.cmb_stt_model = QComboBox()
        self.btn_models_refresh = QPushButton("목록 새로고침")
        self.btn_models_apply = QPushButton("모델 적용")
        self.btn_models_apply.setEnabled(False)
        row.addWidget(QLabel("LLM"))
        row.addWidget(self.cmb_llm_model, 1)
        row.addWidget(QLabel("STT"))
        row.addWidget(self.cmb_stt_model, 1)
        lay.addLayout(row)
        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_models_refresh)
        buttons.addWidget(self.btn_models_apply)
        lay.addLayout(buttons)
        self.lbl_models = QLabel("AI 서버에 연결해 모델 목록을 불러오세요.")
        self.lbl_models.setWordWrap(True)
        lay.addWidget(self.lbl_models)
        self.btn_models_refresh.clicked.connect(self.models_refresh_requested)
        self.btn_models_apply.clicked.connect(lambda: self.models_apply_requested.emit(
            self.cmb_llm_model.currentData() or "", self.cmb_stt_model.currentData() or ""))
        self.cmb_llm_model.currentIndexChanged.connect(self._update_model_choice)
        self.cmb_stt_model.currentIndexChanged.connect(self._update_model_choice)
        self._models_busy = False
        self._model_catalog = None
        self._model_settings = None
        return box

    def set_model_catalog(self, catalog: dict) -> None:
        self._model_catalog = catalog
        self.cmb_llm_model.blockSignals(True)
        self.cmb_stt_model.blockSignals(True)
        self.cmb_llm_model.clear()
        self.cmb_stt_model.clear()
        for row in catalog["llm"]:
            suffix = "" if row["installed"] else " · 미설치"
            self.cmb_llm_model.addItem(row["label"] + suffix, row["id"])
        for row in catalog["stt"]:
            self.cmb_stt_model.addItem(row["label"], row["id"])
        self.set_model_settings(catalog["settings"])
        self.cmb_llm_model.blockSignals(False)
        self.cmb_stt_model.blockSignals(False)
        self._update_model_choice()

    def set_servers(self, names: list[str], current: str) -> None:
        self.cmb_server.blockSignals(True)
        self.cmb_server.clear()
        self.cmb_server.addItems(names)
        self.cmb_server.setCurrentText(current)
        self.cmb_server.blockSignals(False)
        self.server_row.setVisible(bool(names))

    def set_server(self, name: str) -> None:
        """컨트롤러가 확정한 서버를 표시한다. 전환이 거부되면 이전 서버로 되돌린다."""
        self.cmb_server.blockSignals(True)
        self.cmb_server.setCurrentText(name)
        self.cmb_server.blockSignals(False)

    def set_model_settings(self, settings: dict) -> None:
        self._model_settings = settings
        for combo, key in ((self.cmb_llm_model, "llm_model"), (self.cmb_stt_model, "stt_model")):
            index = combo.findData(settings[key])
            if index >= 0:
                combo.setCurrentIndex(index)
        self._refresh_model_status()
        self._update_model_choice()

    def _update_model_choice(self, *_args) -> None:
        catalog = self._model_catalog
        if not catalog:
            return
        llm = next((row for row in catalog["llm"] if row["id"] == self.cmb_llm_model.currentData()), None)
        stt = next((row for row in catalog["stt"] if row["id"] == self.cmb_stt_model.currentData()), None)
        if not llm or not stt:
            return
        settings = self._model_settings or catalog["settings"]
        estimated = round(4 + llm["memory_gb"] * (settings["context"] / 2048) ** 0.25 + stt["memory_gb"], 1)
        fits = estimated <= settings.get("memory_limit_gb", settings["memory_gb"] - 1)
        installed = llm["installed"]
        self.btn_models_apply.setEnabled(fits and installed and not self._mic_test_running and not self._models_busy)
        note = "선택 가능" if fits and installed else ("메모리 가이드 초과" if not fits else "AI PC에서 ollama pull " + llm["id"] + " 필요")
        self.lbl_models.setText(f"메모리 가이드 {estimated:g}/{settings['memory_gb']:g}GB (OS 포함·여유 1GB·실측 아님) · {note}" +
                                (" · " + catalog["ollama_error"] if catalog.get("ollama_error") else ""))

    def set_models_busy(self, busy: bool) -> None:
        self._models_busy = busy
        self.cmb_server.setEnabled(not busy)
        self.cmb_llm_model.setEnabled(not busy)
        self.cmb_stt_model.setEnabled(not busy)
        self.btn_models_refresh.setEnabled(not busy)
        self._update_model_choice()
        if busy:
            self.lbl_models.setText("AI 서버 모델을 전환하고 준비하는 중입니다.")

    def set_models_error(self, message: str) -> None:
        self.lbl_models.setText("모델 설정 오류: " + message)

    # ── 시뮬레이션 ───────────────────────────────────────────
    def _build_sim(self) -> QWidget:
        box, lay, header = card("대화 시뮬레이션")
        self.lbl_state = QLabel()
        self.lbl_state.setObjectName("small")
        header.addWidget(self.lbl_state)

        lay.addWidget(label(
            "켜면 수업 탭의 예시로 시작한 대화를 이어서 시험할 수 있습니다. 내가 말하거나 제안을 고르면 "
            "상대의 다음 말을 자동으로 만듭니다. 그 내용은 대화 기록에만 나옵니다. "
            "서버가 답하지 못하면 가짜 응답을 보입니다.", "small"))
        self.chk_dev_mode = QCheckBox("개발자 시뮬레이션 켜기")
        self.chk_dev_mode.toggled.connect(self._on_developer_mode_toggled)
        lay.addWidget(self.chk_dev_mode)

        partial_row = QHBoxLayout()
        partial_row.addWidget(QLabel("상대 부분 발화"))
        self.edit_partial = QLineEdit()
        self.edit_partial.setPlaceholderText("예) 부산에 놀러")
        self.edit_partial.returnPressed.connect(self._send_partial_preview)
        partial_row.addWidget(self.edit_partial, 1)
        self.btn_partial_preview = QPushButton("미리 예측")
        self.btn_partial_preview.clicked.connect(self._send_partial_preview)
        partial_row.addWidget(self.btn_partial_preview)
        self.btn_partial_final = QPushButton("확정")
        self.btn_partial_final.clicked.connect(self._send_partial_final)
        partial_row.addWidget(self.btn_partial_final)
        lay.addLayout(partial_row)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("내 발화"))
        self.edit_free = QLineEdit()
        self.edit_free.setPlaceholderText("예시를 누른 뒤 입력하고 Enter")
        self.edit_free.returnPressed.connect(lambda: self._send_free("me"))
        row2.addWidget(self.edit_free, 1)
        self.btn_me = QPushButton("보내기")
        self.btn_me.clicked.connect(lambda: self._send_free("me"))
        row2.addWidget(self.btn_me)
        lay.addLayout(row2)

        row3 = QHBoxLayout()
        self.lbl_suggestions = QLabel("제안")
        row3.addWidget(self.lbl_suggestions)
        self.cmb_sug = QComboBox()
        self.cmb_sug.setPlaceholderText("대기 중인 제안 없음")
        row3.addWidget(self.cmb_sug, 1)
        self.btn_say = QPushButton("이대로 말하기")
        self.btn_say.setEnabled(False)
        self.btn_say.clicked.connect(self._say_suggestion)
        row3.addWidget(self.btn_say)
        lay.addLayout(row3)
        lay.addWidget(label("‘이대로 말하기’는 제안과 똑같이 말한 것으로 처리해 판정을 확인합니다.", "small"))
        self.mic_test_row = self._build_mic_test()
        lay.addWidget(self.mic_test_row)
        self.lbl_llm_status = label("LLM · STT: AI 서버 설정 확인 중", "small")
        lay.addWidget(self.lbl_llm_status)
        self.chk_voice = QCheckBox("음성 입력 기능 보이기 (실시간 듣기, 녹음, 마이크)")
        self.chk_voice.setToolTip("나중에 정식으로 추가할 기능이라 평소에는 숨깁니다.")
        self.chk_voice.toggled.connect(self._show_voice_input)
        lay.addWidget(self.chk_voice)
        return box

    def _build_mic_test(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        mic_row = QHBoxLayout()
        mic_row.addWidget(QLabel("마이크 테스트"))
        self.cmb_mic_role = QComboBox()
        self.cmb_mic_role.addItem("내 발화 · 선택지 매칭", "me")
        self.cmb_mic_role.addItem("상대 발화 · 핵심 선택지 예측", "them")
        mic_row.addWidget(self.cmb_mic_role, 1)
        self.btn_mic_test = QPushButton("마이크 테스트 시작")
        self.btn_mic_test.clicked.connect(self._toggle_microphone_test)
        mic_row.addWidget(self.btn_mic_test)
        lay.addLayout(mic_row)
        self.lbl_mic_test = label("마이크 테스트 대기", "small")
        lay.addWidget(self.lbl_mic_test)
        return box

    def _show_voice_input(self, visible: bool) -> None:
        """음성 관련 조작을 보이거나 숨긴다. 쓰는 중이면 멈출 수 있도록 계속 보인다."""
        in_use = (self.btn_listen.isChecked() or self.btn_record.isChecked()
                  or self._mic_test_running or self.setup.monitor.is_running)
        if in_use and not visible:
            self.chk_voice.setChecked(True)
            return
        self.voice_card.setVisible(visible)
        self.mic_test_row.setVisible(visible)
        self.setup.set_voice_visible(visible)

    def _on_developer_mode_toggled(self, enabled: bool) -> None:
        self._simulation_enabled = enabled
        self._set_started(False)
        if not enabled:
            if self._mic_test_running:
                self.mic_test_stop_requested.emit()
            self.edit_free.clear()
            self.edit_partial.clear()
            self.set_suggestions([])
        self.developer_mode_toggled.emit(enabled)

    def _send_free(self, source: str) -> None:
        if source != "me" or not self._started:
            return
        text = self.edit_free.text().strip()
        if text:
            self.edit_free.clear()
            self.submitted.emit(source, text)

    def _send_partial_preview(self) -> None:
        self._send_partial(final=False)

    def _send_partial_final(self) -> None:
        self._send_partial(final=True)

    def _send_partial(self, *, final: bool) -> None:
        if not self._simulation_enabled or not self._started:
            return
        text = self.edit_partial.text().strip()
        if not text:
            return
        if final:
            self.edit_partial.clear()
        self.partial_submitted.emit("them", text, final)

    def _toggle_microphone_test(self) -> None:
        if self._mic_test_running:
            self.mic_test_stop_requested.emit()
            return
        source = self.cmb_mic_role.currentData()
        if source:
            self.mic_test_requested.emit(source)

    def _say_suggestion(self) -> None:
        if (
            self._simulation_enabled
            and self._started
            and getattr(self, "_suggestions_active", False)
            and self.cmb_sug.currentData()
        ):
            self.submitted.emit("me", self.cmb_sug.currentData())

    def _set_started(self, started: bool) -> None:
        self._started = started
        self.edit_partial.setEnabled(self._simulation_enabled and started)
        self.btn_partial_preview.setEnabled(self._simulation_enabled and started)
        self.btn_partial_final.setEnabled(self._simulation_enabled and started)
        self.edit_free.setEnabled(self._simulation_enabled and started)
        self.btn_me.setEnabled(self._simulation_enabled and started)
        active = self._simulation_enabled and started
        self.cmb_mic_role.setEnabled(active and not self._mic_test_running)
        self.btn_mic_test.setEnabled(active or self._mic_test_running)
        if not self._simulation_enabled:
            self.btn_say.setEnabled(False)

    def reset_simulation(self) -> None:
        if self._mic_test_running:
            self.mic_test_stop_requested.emit()
            self.set_mic_test_state(False)
        self._set_started(False)
        self.edit_free.clear()
        self.edit_partial.clear()
        self.set_suggestions([])
        self.list_selection.clear()
        self.response.clear()
        if self.list_transcript.count() and self.list_transcript.item(self.list_transcript.count() - 1).data(Qt.UserRole):
            self._append_row(self.list_transcript, "새 대화", "muted")

    # ── 전사 ─────────────────────────────────────────────────
    def _build_transcript(self) -> QWidget:
        box, lay, header = card("대화 기록")
        hint = QLabel("두 번 누르면 질문으로 처리")
        hint.setObjectName("small")
        header.addWidget(hint)
        self.list_transcript = QListWidget()
        self.list_transcript.setObjectName("transcript")
        self.list_transcript.setWordWrap(True)
        self.list_transcript.itemDoubleClicked.connect(self._promote)
        lay.addWidget(self.list_transcript)
        return box

    def _promote(self, item: QListWidgetItem) -> None:
        if item.data(Qt.UserRole):
            self.promote_requested.emit(item.data(Qt.UserRole))

    def _append_row(self, rows: QListWidget, text: str, tone: str, said: str = "") -> None:
        """테마 색을 따르는 줄을 더한다. ``said``는 질문으로 다시 보낼 원문이다."""
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, said)
        item.setData(TONE_ROLE, tone)
        self._paint_row(item)
        rows.addItem(item)
        rows.scrollToBottom()

    def _paint_row(self, item: QListWidgetItem) -> None:
        item.setForeground(QColor(COLORS[self.theme][item.data(TONE_ROLE)]))

    # ── 선택 판정 ────────────────────────────────────────────
    def _build_selection(self) -> QWidget:
        """내 발화가 어느 제안으로 판정되었는지, 그 근거와 반복 감점을 보여준다."""
        box, lay, _header = card("선택 판정과 반복 감점")
        self.list_selection = QListWidget()
        self.list_selection.setWordWrap(True)
        self.list_selection.setMinimumHeight(180)
        lay.addWidget(self.list_selection)
        lay.addWidget(label(
            "제안 줄의 p=값은 반복 감점입니다. 값이 클수록 최근에 이미 나온 내용이라 뒤로 밀립니다. "
            "판정 줄의 점수는 내 발화와의 유사도입니다.", "small"))
        return box

    def show_offered(self, suggestions: list) -> None:
        """제안이 새로 나올 때 감점 상태를 함께 남긴다."""
        if not suggestions:
            return
        parts = []
        for item in suggestions:
            mark = f" p={item.penalty:.2f}" if getattr(item, "penalty", 0.0) else ""
            parts.append(f"{item.index}. {item.text}[{item.intent}]{mark}")
        self._append_selection("제안  " + "   ".join(parts), "muted")

    def show_selection_report(self, report: SelectionReport) -> None:
        via = "클릭" if report.via == "click" else "발화 대조"
        if report.chosen_index == 4:
            head = (
                f"판정  그 외 — 임계 {report.threshold:.2f} 미달 "
                f"(최고 {report.score:.2f}) · {via}"
            )
            tone = "bad"
        else:
            head = (
                f"판정  {report.chosen_index}. {report.chosen_text} "
                f"— 점수 {report.score:.2f} ≥ {report.threshold:.2f} · {via}"
            )
            tone = "good"
        self._append_selection(f"나  “{report.said}”", "accent")
        self._append_selection(head, tone)
        for candidate in report.candidates:
            item = candidate.suggestion
            self._append_selection(
                f"    {item.index}. {item.text}[{item.intent}]  {candidate.score:.2f}",
                "muted",
            )

    def _append_selection(self, text: str, tone: str) -> None:
        self._append_row(self.list_selection, text, tone)

    # ── 옵션 ─────────────────────────────────────────────────
    def _build_overlay_options(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(16)
        name = QLabel("통화 오버레이")
        name.setObjectName("small")
        row.addWidget(name)
        chk_show = QCheckBox("표시")
        chk_show.setChecked(True)
        chk_show.toggled.connect(self.overlay_visible)
        row.addWidget(chk_show)
        chk_top = QCheckBox("항상 위")
        chk_top.setChecked(True)
        chk_top.toggled.connect(self.overlay_on_top)
        row.addWidget(chk_top)
        row.addStretch(1)
        row.addWidget(QLabel("불투명도"))
        self.sld = QSlider(Qt.Horizontal)
        self.sld.setAccessibleName("오버레이 불투명도")
        self.sld.setRange(35, 100)
        self.sld.setValue(96)
        self.sld.setFixedWidth(160)
        self.lbl_op = QLabel("96%")
        self.lbl_op.setMinimumWidth(36)
        self.sld.valueChanged.connect(self._on_opacity)
        row.addWidget(self.sld)
        row.addWidget(self.lbl_op)
        return row

    def _build_voice(self) -> QWidget:
        box, lay, _header = card("음성 입력")
        row_listen = QHBoxLayout()
        self.btn_listen = QPushButton("실시간 듣기 시작")
        self.btn_listen.setCheckable(True)
        self.btn_listen.toggled.connect(self._toggle_listening)
        row_listen.addWidget(self.btn_listen)
        self.lbl_listen = label("듣지 않음 · 헤드폰 사용 권장", "small")
        row_listen.addWidget(self.lbl_listen, 1)
        lay.addLayout(row_listen)
        row_record = QHBoxLayout()
        self.btn_record = QPushButton("대화 녹음 시작")
        self.btn_record.setCheckable(True)
        self.btn_record.toggled.connect(self._toggle_recording)
        row_record.addWidget(self.btn_record)
        self.lbl_recording = label("녹음 안 함", "small")
        row_record.addWidget(self.lbl_recording, 1)
        lay.addLayout(row_record)
        return box

    def _on_opacity(self, value: int) -> None:
        self.lbl_op.setText(f"{value}%")
        self.overlay_opacity.emit(value / 100.0)

    def _toggle_listening(self, enabled: bool) -> None:
        self.btn_listen.setEnabled(False)
        self.lbl_listen.setText("듣기 시작 중…" if enabled else "듣기 중지 중…")
        self.listening_toggled.emit(enabled)

    def set_listening(self, running: bool) -> None:
        self.btn_listen.blockSignals(True)
        self.btn_listen.setChecked(running)
        self.btn_listen.blockSignals(False)
        self.btn_listen.setEnabled(True)
        self.btn_listen.setText("실시간 듣기 중지" if running else "실시간 듣기 시작")
        self.lbl_listen.setText("상대·내 음성을 듣는 중" if running else "듣지 않음 · 헤드폰 사용 권장")

    def set_listening_error(self, message: str) -> None:
        # 시작 실패는 토글을 되돌리고, 듣는 중 생긴 장치·전사 오류는 상태를 유지한다.
        if self.btn_listen.isChecked() and self.btn_listen.isEnabled():
            self.lbl_listen.setText(f"듣기 경고: {message}")
            return
        self.btn_listen.blockSignals(True)
        self.btn_listen.setChecked(False)
        self.btn_listen.blockSignals(False)
        self.btn_listen.setEnabled(True)
        self.btn_listen.setText("실시간 듣기 시작")
        self.lbl_listen.setText(f"듣기 실패: {message}")

    def _toggle_recording(self, enabled: bool) -> None:
        self.btn_record.setEnabled(False)
        self.lbl_recording.setText("녹음 시작 중…" if enabled else "녹음 중지 중…")
        self.recording_toggled.emit(enabled)

    def set_recording_started(self, directory: str) -> None:
        self.btn_record.blockSignals(True)
        self.btn_record.setChecked(True)
        self.btn_record.blockSignals(False)
        self.btn_record.setEnabled(True)
        self.btn_record.setText("대화 녹음 중지")
        self.lbl_recording.setText(f"녹음 중: {directory}")

    def set_recording_finished(self, summary: object) -> None:
        self.btn_record.blockSignals(True)
        self.btn_record.setChecked(False)
        self.btn_record.blockSignals(False)
        self.btn_record.setEnabled(True)
        self.btn_record.setText("대화 녹음 시작")
        errors = getattr(summary, "errors", ())
        if errors:
            self.lbl_recording.setText("녹음 완료(일부 오류): " + " / ".join(errors))
        else:
            self.lbl_recording.setText(f"녹음 저장: {getattr(summary, 'directory', '')}")

    def set_recording_error(self, message: str) -> None:
        # 시작 실패는 토글을 되돌리고, 녹음 중 발생한 장치 오류는 상태를 유지한다.
        if self.btn_record.isChecked() and self.btn_record.isEnabled():
            self.lbl_recording.setText(f"녹음 경고: {message}")
            return
        self.btn_record.blockSignals(True)
        self.btn_record.setChecked(False)
        self.btn_record.blockSignals(False)
        self.btn_record.setEnabled(True)
        self.btn_record.setText("대화 녹음 시작")
        self.lbl_recording.setText(f"녹음 실패: {message}")

    def set_service_problem(self, message: str) -> None:
        """수업 중 서버 문제와 해결 방법을 보여 주고, 해결되면 감춘다."""
        self.lbl_problem.setText(f"서버 문제: {message}" if message else "")
        self.lbl_problem.setVisible(bool(message))
        self._show_readiness()

    def set_llm_status(self, status: str) -> None:
        self._llm_status_text = status
        self._refresh_model_status()

    def set_llm_error(self, message: str) -> None:
        self._llm_status_text = f"오류 · {message}"
        self._refresh_model_status()

    def set_stt_status(self, status: str) -> None:
        self._stt_status_text = status
        self._refresh_model_status()

    def set_stt_error(self, message: str) -> None:
        self._stt_status_text = f"오류 · {message}"
        self._refresh_model_status()

    def set_mic_test_state(self, running: bool) -> None:
        self._mic_test_running = running
        self._update_model_choice()
        self.btn_mic_test.setText("마이크 테스트 중지" if running else "마이크 테스트 시작")
        self._set_started(self._started)

    def set_mic_test_status(self, status: str) -> None:
        self.lbl_mic_test.setText(status)

    def set_mic_test_error(self, message: str) -> None:
        self.set_mic_test_state(False)
        self.lbl_mic_test.setText(message)

    def _refresh_model_status(self) -> None:
        self.lbl_llm_status.setText(
            f"LLM: {(self._model_settings or {}).get('llm_model', '서버 설정')} {self._llm_status_text} · "
            f"STT: {(self._model_settings or {}).get('stt_model', '서버 설정')} {self._stt_status_text}"
        )

    # ── 컨트롤러 시그널 수신 ─────────────────────────────────
    def add_transcript(self, utt: Utterance) -> None:
        if utt.source == "me":
            self._append_row(self.list_transcript, f"나  {utt.text}", "accent", utt.text)
            return
        kind = {"question": "질문", "chat": "대화", "noise": "노이즈"}[utt.kind]
        self._append_row(self.list_transcript, f"상대 · {kind}  {utt.text}", "text", utt.text)
        self.response.show_counterpart(utt)

    def set_suggestions(self, suggestions: list[Suggestion], active: bool = True) -> None:
        self.response.set_suggestions(suggestions, active)
        self._pending = suggestions
        self._suggestions_active = active
        self.lbl_suggestions.setText("제안")
        self.cmb_sug.clear()
        for s in suggestions:
            label = f"{s.index}. {s.text}"
            if s.gloss:
                label += f"  —  {s.gloss}"
            self.cmb_sug.addItem(label, s.text)
        self.btn_say.setEnabled(
            bool(suggestions)
            and active
            and self._simulation_enabled
            and self._started
        )
        self.cmb_sug.setEnabled(
            bool(suggestions)
            and active
            and self._simulation_enabled
            and self._started
        )

    def mark_suggestions_resolved(self, index: int) -> None:
        """선택 완료 뒤 고른 항목을 표시하고 마지막 제안을 비활성 상태로 보존한다."""
        self.response.mark_chosen(index)
        if not self._pending:
            return
        self._suggestions_active = False
        self.lbl_suggestions.setText("제안 (판정 완료)")
        self.cmb_sug.setEnabled(False)
        self.btn_say.setEnabled(False)

    def set_state(self, state: str, pending: int, chosen: int) -> None:
        self.lbl_state.setText(f"상태 {state} · 대기 제안 {pending} · 고른 제안 {chosen}")
