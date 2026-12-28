"""Friendly presets, per role connections and inference free input checks."""
from __future__ import annotations

import os
from copy import deepcopy
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout, QLabel,
    QComboBox, QLineEdit, QPushButton, QCheckBox, QProgressBar, QFileDialog)
from ..config import LLM_MAIN_HOST, LLM_NODE_HOST
from ..workspace import PipelineSettings, Endpoint, PRESET_LABELS, apply_preset
from ..audio.signal_test import SignalMonitor
from .widgets import card, label, set_mark

ROLE_NAMES = {"stt": "음성 인식", "judge": "응답 필요 판단", "llm": "답변과 제안 생성"}


class SetupPanel(QWidget):
    """Edit independent model hosts and verify audio before starting a lesson."""
    apply_requested = Signal(object)
    start_requested = Signal(object)

    def __init__(self, settings: PipelineSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = deepcopy(settings)
        self.monitor = SignalMonitor(self)
        self._locked = False
        self._busy = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        preset_box, preset_layout, _header = card("모델 구성")
        self.preset = QComboBox()
        self.preset.setAccessibleName("실행 프리셋")
        for key, name in PRESET_LABELS.items():
            self.preset.addItem(name, key)
        self.preset.addItem("직접 설정", "custom")
        preset_layout.addWidget(self.preset)
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        self.role_hosts, self.role_states = {}, {}
        for row, (role, name) in enumerate(ROLE_NAMES.items()):
            title = QLabel(name)
            title.setObjectName("muted")
            self.role_hosts[role] = QLabel()
            self.role_states[role] = QLabel()
            self.role_states[role].setObjectName("state")
            for column, widget in enumerate((title, self.role_hosts[role], self.role_states[role])):
                grid.addWidget(widget, row, column)
        preset_layout.addLayout(grid)
        preset_layout.addWidget(label("실험용 프리셋입니다. 수업 앱과 함께 사용할 때의 성능은 추가 확인이 필요합니다.", "small"))
        self.btn_start_servers = QPushButton("Mac 서버 켜고 모델 준비")
        self.btn_start_servers.setObjectName("primary")
        self.btn_start_servers.setToolTip("꺼진 Mac 서버를 켠 뒤 모델을 준비합니다. 이미 켜진 서버는 그대로 둡니다.")
        self.btn_apply = QPushButton("설정 저장 및 모델 준비")
        self.btn_apply.setToolTip("서버를 켜지 않고, 이미 켜진 서버에서 모델만 준비합니다.")
        actions = QHBoxLayout()
        actions.addWidget(self.btn_start_servers, 1)
        actions.addWidget(self.btn_apply, 1)
        preset_layout.addLayout(actions)
        self.connection_status = label("서버가 꺼져 있으면 왼쪽 단추를, 이미 켜져 있으면 오른쪽 단추를 누르세요.", "muted")
        preset_layout.addWidget(self.connection_status)
        self.details_toggle = QPushButton("모델별 컴퓨터와 연결 설정 펼치기")
        self.details_toggle.setObjectName("link")
        self.details_toggle.setCheckable(True)
        preset_layout.addWidget(self.details_toggle)
        root.addWidget(preset_box)

        self.details = QWidget()
        details_layout = QVBoxLayout(self.details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        self.fields = {}
        details_layout.setSpacing(12)
        for role, title in ROLE_NAMES.items():
            box, box_layout, _header = card(title)
            form = QFormLayout()
            box_layout.addLayout(form)
            form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            fields = {}
            fields["computer"] = QComboBox()
            fields["computer"].setEditable(True)
            fields["computer"].addItems(["MAIN-PC", "LLM-Main", "LLM-Node"])
            fields["url"] = QLineEdit()
            fields["url"].setPlaceholderText("http://컴퓨터주소:포트" if role != "stt" else "이 컴퓨터에서 실행: local / 원격: http://주소:포트")
            fields["model"] = QComboBox()
            fields["model"].setEditable(True)
            fields["model"].addItems({"stt": ["large-v3-turbo", "small", "medium", "base", "tiny"],
                                     "judge": ["kev-latest"], "llm": ["qwen3.5:9b", "qwen3.5:4b", "qwen3.6:35b"]}[role])
            fields["token"] = QLineEdit()
            fields["token"].setEchoMode(QLineEdit.Password)
            fields["token"].setPlaceholderText("해당 서버의 인증 토큰")
            for key, name in (("computer", "컴퓨터"), ("url", "연결 주소"), ("model", "모델"), ("token", "인증 토큰")):
                form.addRow(name, fields[key])
            self.fields[role] = fields
            fields["computer"].currentTextChanged.connect(lambda name, r=role: self._computer_changed(r, name))
            details_layout.addWidget(box)
        self.judge_enabled = QCheckBox("판단 모델 사용 · 끄면 기존 규칙으로 판단")
        details_layout.addWidget(self.judge_enabled)
        buttons = QHBoxLayout()
        import_button = QPushButton("기존 서버 목록 가져오기")
        import_button.clicked.connect(self._import_servers)
        buttons.addWidget(import_button)
        details_layout.addLayout(buttons)
        details_layout.addWidget(label("설정과 인증 정보는 이 Windows 사용자 계정의 앱 데이터 폴더에 저장됩니다.", "small"))
        root.addWidget(self.details)
        self.details.hide()
        self.details_toggle.toggled.connect(self._toggle_details)

        self.audio_box, audio, _header = card("음성 입력 확인")
        self.devices = {}
        for source, name in (("me", "내 마이크"), ("them", "상대 소리")):
            form = QFormLayout()
            combo = QComboBox()
            combo.setMinimumContentsLength(20)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.devices[source] = combo
            form.addRow(name, combo)
            audio.addLayout(form)
        test_row = QHBoxLayout()
        self.btn_devices = QPushButton("장치 새로고침")
        self.test_source = QComboBox()
        self.test_source.addItem("내 마이크 확인", "me")
        self.test_source.addItem("상대 소리 확인", "them")
        self.btn_test = QPushButton("입력 테스트 시작")
        test_row.addWidget(self.btn_devices)
        test_row.addWidget(self.test_source)
        test_row.addWidget(self.btn_test)
        audio.addLayout(test_row)
        self.meter = QProgressBar()
        self.meter.setRange(0, 60)
        self.meter.setValue(0)
        self.meter.setFormat("입력 대기")
        audio.addWidget(self.meter)
        self.audio_status = label("소리 신호만 확인합니다. 저장·음성 인식·모델 호출을 하지 않습니다.", "small")
        audio.addWidget(self.audio_status)
        root.addWidget(self.audio_box)
        self.btn_devices.clicked.connect(self.refresh_devices)
        self.btn_test.clicked.connect(self._toggle_test)
        self.monitor.level.connect(self._show_level)
        self.monitor.running.connect(self._test_running)
        self.monitor.error.connect(self._audio_error)

        self.btn_apply.clicked.connect(lambda: self._apply(self.apply_requested))
        self.btn_start_servers.clicked.connect(lambda: self._apply(self.start_requested))
        self.preset.currentIndexChanged.connect(self._preset_changed)
        self.set_settings(settings)
        self.refresh_devices()
        for fields in self.fields.values():
            for widget in fields.values():
                (widget.currentTextChanged if isinstance(widget, QComboBox) else widget.textChanged).connect(self._draft_changed)
        self.judge_enabled.toggled.connect(self._draft_changed)

    def _toggle_details(self, visible):
        self.details.setVisible(visible)
        self.details_toggle.setText("모델별 컴퓨터와 연결 설정 접기" if visible else "모델별 컴퓨터와 연결 설정 펼치기")

    def set_voice_visible(self, visible: bool) -> None:
        """Show or hide the audio check; the selected devices stay in the settings."""
        self.audio_box.setVisible(visible)

    def _show_roles(self) -> None:
        """Describe which computer runs each model in the current draft."""
        for role, host in self.role_hosts.items():
            fields = self.fields[role]
            host.setText(f"{fields['computer'].currentText()} · {fields['model'].currentText()}")
        if not self.judge_enabled.isChecked():
            self.role_hosts["judge"].setText("모델 없이 기존 규칙으로 판단")
        self._show_states(dict.fromkeys(self.role_states, "준비 전"))

    def _show_states(self, states: dict[str, str], tone: str = "") -> None:
        for role, text in states.items():
            self.role_states[role].setText(text)
            set_mark(self.role_states[role], "tone", tone)

    def set_settings(self, settings: PipelineSettings) -> None:
        """Fill editors without emitting preset changes or losing credential values."""
        self.settings = deepcopy(settings)
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(max(0, self.preset.findData(settings.preset)))
        self.preset.blockSignals(False)
        for role, fields in self.fields.items():
            endpoint = getattr(settings, role)
            for key, widget in fields.items():
                widget.blockSignals(True)
                if isinstance(widget, QComboBox):
                    widget.setCurrentText(getattr(endpoint, key))
                else:
                    widget.setText(getattr(endpoint, key))
                widget.blockSignals(False)
        self.judge_enabled.blockSignals(True)
        self.judge_enabled.setChecked(settings.judge_enabled)
        self.judge_enabled.blockSignals(False)
        self._show_roles()

    def read_settings(self) -> PipelineSettings:
        """Collect and validate the current draft without contacting any model host."""
        settings = deepcopy(self.settings)
        for role, fields in self.fields.items():
            values = {key: (widget.currentText() if isinstance(widget, QComboBox) else widget.text()).strip()
                      for key, widget in fields.items()}
            setattr(settings, role, Endpoint(**values))
        settings.judge_enabled = self.judge_enabled.isChecked()
        settings.mic_device = self.devices["me"].currentData() or ""
        settings.loopback_device = self.devices["them"].currentData() or ""
        settings.validate()
        return settings

    def _computer_changed(self, role, name):
        addresses = {"MAIN-PC": "http://127.0.0.1:8765", "LLM-Main": f"http://{LLM_MAIN_HOST}:8765", "LLM-Node": f"http://{LLM_NODE_HOST}:8765"}
        if name in addresses:
            url = "local" if role == "stt" and name == "MAIN-PC" else addresses[name]
            if role == "judge":
                url = url.replace(":8765", ":18765")
            self.fields[role]["url"].setText(url)
            self.fields[role]["token"].clear()

    def _preset_changed(self):
        if self.preset.currentData() == "custom":
            return
        try:
            self.set_settings(apply_preset(self.read_settings(), self.preset.currentData()))
        except ValueError as exc:
            self.connection_status.setText(str(exc))

    def _draft_changed(self):
        self.settings.preset = "custom"
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(self.preset.findData("custom"))
        self.preset.blockSignals(False)
        self._show_roles()

    def _import_servers(self):
        path, _ = QFileDialog.getOpenFileName(self, "서버 목록 선택", "", "JSON (*.json)")
        if not path:
            return
        try:
            from ..inference.client import load_server_profiles
            profiles, _ = load_server_profiles(path)
            for role in ("llm", "stt"):
                fields = self.fields[role]
                profile = next((p for p in profiles if p.name == fields["computer"].currentText()), None)
                if profile and not (role == "stt" and fields["url"].text() == "local"):
                    fields["url"].setText(profile.url)
                    fields["token"].setText(profile.token)
            self.connection_status.setText("서버 정보를 가져왔습니다. 판단 서버 토큰은 별도로 입력하세요.")
        except Exception as exc:
            self.connection_status.setText(f"서버 목록을 읽지 못했습니다: {type(exc).__name__}")

    def refresh_devices(self) -> None:
        """Refresh actual audio devices while retaining disconnected selections explicitly."""
        try:
            from ..audio.devices import list_inputs
            devices = list_inputs()
            for source, combo in self.devices.items():
                selected = combo.currentData() if combo.count() else getattr(self.settings, "mic_device" if source == "me" else "loopback_device")
                combo.clear()
                combo.addItem("Windows 기본 마이크" if source == "me" else "Windows 기본 출력의 소리", "")
                for device in devices:
                    combo.addItem(device["name"] + (" · 출력 소리" if device["loopback"] else ""), device["id"])
                if selected and combo.findData(selected) < 0:
                    combo.addItem("연결되지 않은 장치 · 다시 선택하세요", selected)
                combo.setCurrentIndex(max(0, combo.findData(selected)))
        except Exception as exc:
            self._audio_error(f"장치 목록 확인 실패: {type(exc).__name__}")

    def _toggle_test(self):
        if self.monitor.is_running:
            self.monitor.stop()
            return
        if self._locked or self._busy:
            return
        me = self.devices["me"].currentData() or ""
        them = self.devices["them"].currentData() or ""
        if me and me == them:
            self._audio_error("내 마이크와 상대 소리를 서로 다른 장치로 선택하세요.")
            return
        os.environ["KTA_MIC_DEVICE"], os.environ["KTA_LOOPBACK_DEVICE"] = me, them
        self.btn_test.setEnabled(False)
        self.audio_status.setText("입력 장치를 여는 중입니다…")
        self.monitor.start(self.test_source.currentData())

    def _show_level(self, db, peak):
        self.meter.setValue(int(max(0, min(60, db + 60))))
        self.meter.setFormat(f"{db:.0f} dBFS")
        self.audio_status.setText("소리가 너무 큽니다 · 입력 볼륨을 낮추세요" if peak >= .98 else
                                  ("소리 신호가 들어오고 있습니다" if db > -50 else "입력 대기 · 말하거나 상대 소리를 재생하세요"))

    def _test_running(self, running):
        self.btn_test.setEnabled(True)
        self.btn_test.setText("입력 테스트 중지" if running else "입력 테스트 시작")
        for widget in [*self.devices.values(), self.test_source, self.btn_devices, self.btn_apply,
                       self.btn_start_servers]:
            widget.setEnabled(not running and not self._locked and not self._busy)
        if not running:
            self.meter.setValue(0)
            self.meter.setFormat("중지됨")

    def _audio_error(self, message):
        self.audio_status.setText(message)

    def _apply(self, requested):
        try:
            requested.emit(self.read_settings())
        except ValueError as exc:
            self.connection_status.setText(str(exc))

    def set_busy(self, busy: bool) -> None:
        """Disable all configuration controls while preparing models."""
        self._busy = busy
        self._update_locked()
        if busy:
            self._show_states(dict.fromkeys(self.role_states, "준비 중…"), "warn")
            self.connection_status.setText("모델을 준비하는 중입니다. 첫 실행에는 모델 다운로드로 시간이 걸릴 수 있습니다.")

    def show_starting(self) -> None:
        """Explain the longer wait while the Mac servers start."""
        if self._busy:
            self.connection_status.setText("Mac 서버를 켜고 모델을 준비하는 중입니다. 판단 모델을 적재하느라 몇 분 걸릴 수 있습니다.")

    def set_locked(self, locked: bool) -> None:
        """Prevent changes during lesson capture, recording or developer microphone tests."""
        self._locked = locked
        self._update_locked()

    def _update_locked(self):
        enabled = not self._locked and not self._busy and not self.monitor.is_running
        for widget in (self.details, self.preset, self.btn_apply, self.btn_start_servers, self.btn_devices, self.test_source, *self.devices.values()):
            widget.setEnabled(enabled)
        self.btn_test.setEnabled(self.monitor.is_running or (not self._locked and not self._busy))

    def show_status(self, statuses: dict) -> None:
        """Display per model readiness and actionable connection failures."""
        problems = {role: value for role, value in statuses.items() if value != "준비 완료"}
        for role in statuses:
            self._show_states({role: "준비 실패" if role in problems else "준비 완료"},
                              "bad" if role in problems else "good")
        self.connection_status.setText("\n".join(f"{ROLE_NAMES[role]}: {value}" for role, value in problems.items())
                                       or "모델이 모두 준비됐습니다. 수업 탭에서 시작하세요.")
