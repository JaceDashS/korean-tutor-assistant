"""컨트롤 창 — 옵션과 음성 시뮬레이션. 오버레이에는 아무 조작 부품도 두지 않는다.

여기서 발화를 '선택'하거나 입력하면 오버레이 창에 결과가 뜬다.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QTabWidget,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QApplication,
    QMessageBox,
)

from ..examples import CATEGORIES, EXAMPLES
from ..models import SelectionReport, Utterance

ALL_EXAMPLES = "전체"
TIMING_IDLE = "예시를 누르면 여기에 걸린 시간이 나옵니다."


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

    def closeEvent(self, event) -> None:
        """Closing the control window also exits the overlay and application."""
        super().closeEvent(event)
        QApplication.instance().quit()

    def __init__(self, settings=None) -> None:
        super().__init__()
        self.setWindowTitle("한국어 튜터 도우미")
        self.resize(720, 860)
        self._pending: list = []
        self._llm_status_text = "대기"
        self._stt_status_text = "대기"
        self._simulation_enabled = False
        self._started = False
        self._mic_test_running = False

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        title = QLabel("한국어 튜터 도우미")
        title.setObjectName("title")
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        theme_label = QLabel("테마")
        self.theme_selector = QComboBox()
        self.theme_selector.setAccessibleName("화면 테마")
        from .appearance import THEMES, load_theme, app_icon
        self.setWindowIcon(app_icon())
        self.theme = load_theme()
        for key, label in THEMES.items():
            self.theme_selector.addItem(label, key)
        self.theme_selector.setCurrentIndex(self.theme_selector.findData(self.theme))
        theme_label.setBuddy(self.theme_selector)
        heading.addWidget(theme_label)
        heading.addWidget(self.theme_selector)
        root.addLayout(heading)
        subtitle = QLabel("음성 입력을 확인하고, 수업에 맞는 모델로 대화를 시작하세요.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")
        root.addWidget(subtitle)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        def page(title):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            content = QWidget()
            layout = QVBoxLayout(content)
            scroll.setWidget(content)
            self.tabs.addTab(scroll, title)
            return layout

        from .setup import SetupPanel
        from ..workspace import PipelineSettings
        self.setup = SetupPanel(settings or PipelineSettings())
        setup_page = page("시작 준비")
        setup_page.addWidget(self.setup)
        lesson = page("수업")
        options = self._build_options()
        lesson.addWidget(options)
        lesson.addWidget(self._build_transcript(), 1)
        developer = page("개발자 도구")
        legacy_models = self._build_models()
        legacy_models.setParent(self)
        legacy_models.hide()
        developer.addWidget(self._build_examples())
        developer.addWidget(self._build_sim())
        developer.addWidget(self._build_selection(), 1)
        from .appearance import apply_theme
        apply_theme(QApplication.instance(), self, self.theme)
        self.theme_selector.currentIndexChanged.connect(self._change_theme)

        self.lbl_state = QLabel()
        self.lbl_state.setStyleSheet("font-size: 11px;")
        root.addWidget(self.lbl_state)
        self._set_started(False)
        self.set_state("IDLE", 0, 0)

    def _change_theme(self, index: int) -> None:
        from .appearance import apply_theme, save_theme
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

    def _build_models(self) -> QWidget:
        box = QGroupBox("AI 서버 모델")
        lay = QVBoxLayout(box)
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

    # ── 예시 입력 ────────────────────────────────────────────
    def _build_examples(self) -> QWidget:
        """누르면 상대가 한 말로 보내는 예시 목록과 걸린 시간."""
        box = QGroupBox("예시 입력 (누르면 상대가 한 말로 보냄)")
        lay = QVBoxLayout(box)
        row = QHBoxLayout()
        row.addWidget(QLabel("분류"))
        self.cmb_category = QComboBox()
        self.cmb_category.addItem(f"{ALL_EXAMPLES} ({len(EXAMPLES)})", ALL_EXAMPLES)
        for category in CATEGORIES:
            count = sum(example.category == category for example in EXAMPLES)
            self.cmb_category.addItem(f"{category} ({count})", category)
        self.cmb_category.currentIndexChanged.connect(self._show_examples)
        row.addWidget(self.cmb_category, 1)
        lay.addLayout(row)
        self.list_examples = QListWidget()
        self.list_examples.setWordWrap(True)
        self.list_examples.setMinimumHeight(220)
        self.list_examples.itemClicked.connect(self._send_example)
        lay.addWidget(self.list_examples)
        self.lbl_timing = QLabel(TIMING_IDLE)
        self.lbl_timing.setWordWrap(True)
        self.lbl_timing.setStyleSheet("font-weight: bold;")
        lay.addWidget(self.lbl_timing)
        hint = QLabel("누를 때마다 새 대화로 시작합니다. 시간은 누른 때부터 답이 화면에 나올 때까지입니다.")
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size: 11px;")
        lay.addWidget(hint)
        self._show_examples()
        return box

    def _show_examples(self, *_args) -> None:
        category = self.cmb_category.currentData()
        self.list_examples.clear()
        for example in EXAMPLES:
            if category in (ALL_EXAMPLES, example.category):
                self.list_examples.addItem(example.text)

    def _send_example(self, item: QListWidgetItem) -> None:
        """앞 예시가 답과 시간에 섞이지 않도록 대화를 비우고 보낸다."""
        text = item.text()
        self.reset_requested.emit()
        self._set_started(self._simulation_enabled)
        self.submitted.emit("them", text)

    def set_timing(self, text: str) -> None:
        self.lbl_timing.setText(text or TIMING_IDLE)

    # ── 시뮬레이션 ───────────────────────────────────────────
    def _build_sim(self) -> QWidget:
        box = QGroupBox("음성 입력 시뮬레이션 (개발자용 · STT 대신 텍스트)")
        lay = QVBoxLayout(box)

        self.chk_dev_mode = QCheckBox("개발자 시뮬레이션 켜기")
        self.chk_dev_mode.toggled.connect(self._on_developer_mode_toggled)
        lay.addWidget(self.chk_dev_mode)

        partial_row = QHBoxLayout()
        partial_row.addWidget(QLabel("상대 부분 발화"))
        self.edit_partial = QLineEdit()
        self.edit_partial.setPlaceholderText("개발자 테스트: 예) 부산에 놀러")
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
        self.edit_free.setPlaceholderText("예시를 누른 뒤 직접 입력… (Enter = 내 발화)")
        self.edit_free.returnPressed.connect(lambda: self._send_free("me"))
        row2.addWidget(self.edit_free, 1)
        self.btn_me = QPushButton("보내기")
        self.btn_me.setFixedWidth(72)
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
        hint = QLabel("‘이대로 말하기’ = 제안을 그대로 발화 → 매칭 경로 검증")
        hint.setStyleSheet("font-size: 11px;")
        lay.addWidget(hint)
        self.lbl_llm_status = QLabel(
            "LLM · STT: AI 서버 설정 확인 중"
        )
        self.lbl_llm_status.setWordWrap(True)
        self.lbl_llm_status.setStyleSheet("font-size: 11px;")
        lay.addWidget(self.lbl_llm_status)
        lay.addWidget(self._build_developer_simulation())
        return box

    def _build_developer_simulation(self) -> QWidget:
        box = QGroupBox("개발자 옵션 — 자동 상대 응답")
        lay = QVBoxLayout(box)
        hint = QLabel(
            "예시 입력을 누른 뒤 내 입력을 선택하면 상대 응답을 자동 생성합니다. "
            "응답 원문은 전사에만 표시하고 오버레이에는 다음 선택지만 표시합니다."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size: 11px;")
        lay.addWidget(hint)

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
        self.lbl_mic_test = QLabel("마이크 테스트 대기")
        self.lbl_mic_test.setStyleSheet("font-size: 11px;")
        lay.addWidget(self.lbl_mic_test)
        return box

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

    # ── 전사 ─────────────────────────────────────────────────
    def _build_transcript(self) -> QWidget:
        box = QGroupBox("전사 (양방향)")
        lay = QVBoxLayout(box)
        self.list_transcript = QListWidget()
        self.list_transcript.setWordWrap(True)
        self.list_transcript.itemDoubleClicked.connect(self._promote)
        lay.addWidget(self.list_transcript)
        hint = QLabel("줄을 더블클릭하면 질문으로 승격합니다 (미탐 복구)")
        hint.setStyleSheet("font-size: 11px;")
        lay.addWidget(hint)
        return box

    def _promote(self, item: QListWidgetItem) -> None:
        self.promote_requested.emit(item.data(Qt.UserRole))

    # ── 선택 판정 ────────────────────────────────────────────
    def _build_selection(self) -> QWidget:
        """내 발화가 어느 제안으로 판정되었는지, 그 근거와 반복 감점을 보여준다."""
        box = QGroupBox("선택 판정 · 반복 패널티")
        lay = QVBoxLayout(box)
        self.list_selection = QListWidget()
        self.list_selection.setWordWrap(True)
        lay.addWidget(self.list_selection)
        hint = QLabel(
            "제안 줄의 p=값은 반복 감점입니다. 값이 클수록 최근에 이미 나온 슬롯이며 "
            "뒤로 밀립니다. 판정 줄의 점수는 내 발화와의 유사도입니다."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size: 11px;")
        lay.addWidget(hint)
        return box

    def show_offered(self, suggestions: list) -> None:
        """제안이 새로 나올 때 감점 상태를 함께 남긴다."""
        if not suggestions:
            return
        parts = []
        for item in suggestions:
            mark = f" p={item.penalty:.2f}" if getattr(item, "penalty", 0.0) else ""
            parts.append(f"{item.index}. {item.text}[{item.intent}]{mark}")
        self._append_selection("제안  " + "   ".join(parts), Qt.GlobalColor.darkGray)

    def show_selection_report(self, report: SelectionReport) -> None:
        via = "클릭" if report.via == "click" else "발화 대조"
        if report.chosen_index == 4:
            head = (
                f"판정  그 외 — 임계 {report.threshold:.2f} 미달 "
                f"(최고 {report.score:.2f}) · {via}"
            )
            color = Qt.GlobalColor.darkRed
        else:
            head = (
                f"판정  {report.chosen_index}. {report.chosen_text} "
                f"— 점수 {report.score:.2f} ≥ {report.threshold:.2f} · {via}"
            )
            color = Qt.GlobalColor.darkGreen
        self._append_selection(f"나  “{report.said}”", Qt.GlobalColor.darkCyan)
        self._append_selection(head, color)
        for candidate in report.candidates:
            item = candidate.suggestion
            self._append_selection(
                f"    {item.index}. {item.text}[{item.intent}]  {candidate.score:.2f}",
                Qt.GlobalColor.gray,
            )

    def _append_selection(self, text: str, color) -> None:
        row = QListWidgetItem(text)
        row.setForeground(color)
        self.list_selection.addItem(row)
        self.list_selection.scrollToBottom()

    # ── 옵션 ─────────────────────────────────────────────────
    def _build_options(self) -> QWidget:
        box = QGroupBox("오버레이")
        lay = QVBoxLayout(box)

        row = QHBoxLayout()
        chk_show = QCheckBox("표시")
        chk_show.setChecked(True)
        chk_show.toggled.connect(self.overlay_visible)
        row.addWidget(chk_show)

        chk_top = QCheckBox("항상 위")
        chk_top.setChecked(True)
        chk_top.toggled.connect(self.overlay_on_top)
        row.addWidget(chk_top)

        row.addWidget(QLabel("투명도"))
        self.sld = QSlider(Qt.Horizontal)
        self.sld.setRange(35, 100)
        self.sld.setValue(96)
        self.lbl_op = QLabel("96%")
        self.sld.valueChanged.connect(self._on_opacity)
        row.addWidget(self.sld, 1)
        row.addWidget(self.lbl_op)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        btn_detail = QPushButton("자세히 실행")
        btn_detail.clicked.connect(self.detail_requested)
        row2.addWidget(btn_detail)
        btn_reset = QPushButton("대화 초기화")
        btn_reset.clicked.connect(self.reset_requested)
        row2.addWidget(btn_reset)
        row2.addStretch(1)
        lay.addLayout(row2)

        row_listen = QHBoxLayout()
        self.btn_listen = QPushButton("실시간 듣기 시작")
        self.btn_listen.setCheckable(True)
        self.btn_listen.toggled.connect(self._toggle_listening)
        row_listen.addWidget(self.btn_listen)
        self.lbl_listen = QLabel("듣지 않음 · 헤드폰 사용 권장")
        self.lbl_listen.setWordWrap(True)
        self.lbl_listen.setStyleSheet("font-size: 11px;")
        row_listen.addWidget(self.lbl_listen, 1)
        lay.addLayout(row_listen)
        self.lbl_problem = QLabel()
        self.lbl_problem.setWordWrap(True)
        self.lbl_problem.hide()
        lay.addWidget(self.lbl_problem)

        row3 = QHBoxLayout()
        self.btn_record = QPushButton("대화 녹음 시작")
        self.btn_record.setCheckable(True)
        self.btn_record.toggled.connect(self._toggle_recording)
        row3.addWidget(self.btn_record)
        self.lbl_recording = QLabel("녹음 안 함")
        self.lbl_recording.setWordWrap(True)
        self.lbl_recording.setStyleSheet("font-size: 11px;")
        row3.addWidget(self.lbl_recording, 1)
        lay.addLayout(row3)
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
            label = f"[나·{utt.lang}]  {utt.text}"
        else:
            badge = {"question": "질문", "chat": "대화", "noise": "노이즈"}[utt.kind]
            label = f"[상대·{utt.lang}·{badge}]  {utt.text}"
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, utt.text)
        if utt.source == "me":
            item.setForeground(Qt.GlobalColor.darkCyan)
        self.list_transcript.addItem(item)
        self.list_transcript.scrollToBottom()

    def set_suggestions(self, suggestions: list, active: bool = True) -> None:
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

    def mark_suggestions_resolved(self) -> None:
        """선택 완료 뒤 마지막 제안을 비활성 상태로 보존한다."""
        if not self._pending:
            return
        self._suggestions_active = False
        self.lbl_suggestions.setText("제안 (판정 완료)")
        self.cmb_sug.setEnabled(False)
        self.btn_say.setEnabled(False)

    def set_state(self, state: str, pending: int, chosen: int) -> None:
        self.lbl_state.setText(f"state={state}   pending={pending}   chosen={chosen}")
