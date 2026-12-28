"""Qt desktop interaction tests run separately from the core application's QCoreApplication."""
import os
import subprocess
import sys
import unittest


class DesktopUiTests(unittest.TestCase):
    def _run(self, scenario):
        environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1"}
        result = subprocess.run([sys.executable, "-c", scenario], env=environment,
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_theme_persistence_and_save_failure(self):
        scenario = '''
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPalette
from korean_tutor_assistant.ui.control import ControlWindow
from korean_tutor_assistant.ui.appearance import load_theme, app_icon
from korean_tutor_assistant.workspace import PipelineSettings
app = QApplication([])
with tempfile.TemporaryDirectory() as folder:
    os.environ['KTA_USER_DIR'] = folder
    def window():
        with patch('korean_tutor_assistant.audio.devices.list_inputs', return_value=[]):
            return ControlWindow(PipelineSettings())
    first = window()
    assert first.theme == 'light'
    assert not app_icon().isNull()
    assert len(app_icon().availableSizes()) == 7
    first.setup.fields['llm']['token'].setText('unsaved-token')
    first.setup.fields['llm']['url'].setText('http://localhost:12345')
    first.theme_selector.setCurrentIndex(first.theme_selector.findData('dark'))
    assert first.theme == 'dark' and load_theme() == 'dark'
    assert app.palette().color(QPalette.Window).lightness() < 50
    assert first.setup.read_settings().llm.token == 'unsaved-token'
    assert first.setup.read_settings().llm.url == 'http://localhost:12345'
    assert not (Path(folder) / 'settings.private.json').exists()
    first.close()
    second = window()
    assert second.theme == 'dark'
    with patch('korean_tutor_assistant.ui.control.save_theme', side_effect=OSError('read only')), patch('korean_tutor_assistant.ui.control.QMessageBox.warning') as warning:
        second.theme_selector.setCurrentIndex(second.theme_selector.findData('light'))
        warning.assert_called_once()
    assert second.theme == 'dark' and second.theme_selector.currentData() == 'dark'
    assert load_theme() == 'dark'
    second.theme_selector.setCurrentIndex(second.theme_selector.findData('light'))
    second.close()
    third = window()
    assert third.theme == 'light'
    assert app.palette().color(QPalette.Window).lightness() > 200
    third.close()
    preference = Path(folder) / 'appearance.private.json'
    for bad in ('not json', '{"theme":"unknown"}', '[]', '{"theme":null}'):
        preference.write_text(bad, encoding='utf-8')
        assert load_theme() == 'light'
'''
        self._run(scenario)

    def test_clicked_example_starts_a_new_conversation_every_time(self):
        self._run('''
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from korean_tutor_assistant.examples import EXAMPLES
from korean_tutor_assistant.ui.control import ControlWindow
from korean_tutor_assistant.workspace import PipelineSettings
app = QApplication([])
with patch('korean_tutor_assistant.audio.devices.list_inputs', return_value=[]):
    window = ControlWindow(PipelineSettings())
window.tabs.setCurrentIndex(1)
window.show()
events = []
window.reset_requested.connect(lambda: (events.append('reset'), window.reset_simulation()))
window.submitted.connect(lambda source, text: events.append((source, text)))
examples = window.examples.items
def click(row):
    item = examples.item(row)
    examples.scrollToItem(item)
    QTest.mouseClick(examples.viewport(), Qt.LeftButton, pos=examples.visualItemRect(item).center())
    return item.text()
assert examples.count() == len(EXAMPLES)
first = click(0)
assert click(0) == first
assert events == ['reset', ('them', first)] * 2, events
assert not window.edit_free.isEnabled()
category = window.examples.category
category.setCurrentIndex(category.findData('일본어'))
assert 3 <= examples.count() < len(EXAMPLES)
window.chk_dev_mode.setChecked(True)
last = click(examples.count() - 1)
assert events[-1] == ('them', last)
assert window.edit_free.isEnabled()
window.set_pipeline_busy(True)
sent = len(events)
click(0)
assert len(events) == sent
window.close()
''')

    def test_lesson_shows_answer_time_and_choices_on_one_screen(self):
        self._run('''
import os
import tempfile
import threading
import time
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from korean_tutor_assistant.app import _wire
from korean_tutor_assistant.controller import Controller
from korean_tutor_assistant.inference.client import InferenceError
from korean_tutor_assistant.models import Suggestion
from korean_tutor_assistant.ui.control import ControlWindow
from korean_tutor_assistant.ui.overlay import OverlayWindow
from korean_tutor_assistant.workspace import PipelineSettings
app = QApplication([])
class Judge:
    flags = (True, True)
    allowed = threading.Event()
    def classify(self, text):
        self.allowed.wait(10)
        if self.flags is None:
            raise InferenceError('판단 서버 연결/응답 실패')
        return self.flags
class Llm:
    def answer(self, utterance, **_kwargs):
        return '답변: ' + utterance.text
    def suggestions(self, utterance, **_kwargs):
        return [Suggestion(1, '예문 만들기', '연습'), Suggestion(2, '다시 묻기', '질문'), Suggestion(3, '비교하기', '확장')]
controller = Controller(autostart=False)
controller.judge, controller.llm = Judge(), Llm()
with tempfile.TemporaryDirectory() as folder:
    os.environ['KTA_USER_DIR'] = folder
    with patch('korean_tutor_assistant.audio.devices.list_inputs', return_value=[]):
        window = ControlWindow(PipelineSettings())
overlay = OverlayWindow()
_wire(controller, overlay, window)
window.tabs.setCurrentIndex(1)
window.show()
panel, items = window.response, window.examples.items
def click(row):
    item = items.item(row)
    items.scrollToItem(item)
    QTest.mouseClick(items.viewport(), Qt.LeftButton, pos=items.visualItemRect(item).center())
    return item.text()
def finish():
    deadline = time.time() + 5
    while controller._timing.pending and time.time() < deadline:
        QTest.qWait(10)
    assert not controller._timing.pending
assert window.lbl_ready.text() == '모델 준비 전' and window.notice.isVisible()
controller.pipeline_status.emit(dict.fromkeys(('llm', 'judge', 'stt'), '준비 완료'))
assert window.lbl_ready.text() == '준비 완료' and not window.notice.isVisible()

text = click(2)
deadline = time.time() + 5
while panel.lbl_clock.text() == '0.0초' and time.time() < deadline:
    QTest.qWait(20)
assert float(panel.lbl_clock.text()[:-1]) > 0 and '기다리는 중' in panel.lbl_caption.text(), (panel.lbl_clock.text(), panel.lbl_caption.text())
Judge.allowed.set()
finish()
assert panel.lbl_utterance.text() == text and panel.lbl_answer.text() == '답변: ' + text
assert panel.lbl_clock.text() == f'{controller._timing.ended:.1f}초' and '판단' in panel.lbl_details.text()
assert any(label.text() == '답변: ' + text for label in overlay.findChildren(QLabel))
assert [card.index for card in panel.cards] == [1, 2, 3, 4]
QTest.mouseClick(panel.cards[1], Qt.LeftButton)
assert [card.property('chosen') for card in panel.cards] == [False, True, False, False]
assert controller.conv.thread.chosen[-1].text == '다시 묻기'

Judge.flags = (False, False)
click(3)
finish()
assert not panel.cards and not panel.lbl_answer.isVisible() and '내지 않습니다' in panel.lbl_empty.text()
Judge.flags = None
click(4)
finish()
assert '받지 못했습니다' in panel.lbl_empty.text()
assert window.lbl_problem.isVisible() and window.lbl_ready.text() == '서버 문제'
panel.btn_reset.click()
assert panel.lbl_clock.text() == '–' and not panel.lbl_utterance.isVisible()

assert not window.voice_card.isVisible() and window.setup.audio_box.isHidden()
window.chk_voice.setChecked(True)
assert window.voice_card.isVisible() and not window.setup.audio_box.isHidden()
window.btn_listen.blockSignals(True)
window.btn_listen.setChecked(True)
window.chk_voice.setChecked(False)
assert window.chk_voice.isChecked() and window.voice_card.isVisible()
controller.shutdown(stop_servers=False)
overlay.close()
window.close()
''')

    def test_preset_customization_and_combined_overlay(self):
        scenario = '''
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QLabel
from korean_tutor_assistant.ui.control import ControlWindow
from korean_tutor_assistant.ui.overlay import OverlayWindow
from korean_tutor_assistant.workspace import PipelineSettings
from korean_tutor_assistant.models import Suggestion
app = QApplication([])
with patch('korean_tutor_assistant.audio.devices.list_inputs', return_value=[]):
    window = ControlWindow(PipelineSettings())
panel = window.setup
assert window.tabs.count() == 3
panel.fields['llm']['token'].setText('custom-secret')
panel.fields['llm']['url'].setText('http://192.168.0.42:8765')
panel.preset.setCurrentIndex(panel.preset.findData('fast'))
assert panel.read_settings().stt.model == 'small'
assert panel.read_settings().llm.token == 'custom-secret'
assert panel.read_settings().llm.url == 'http://192.168.0.42:8765'
panel.preset.setCurrentIndex(panel.preset.findData('rules'))
assert panel.preset.currentData() == 'rules'
assert not panel.read_settings().judge_enabled
panel.fields['llm']['computer'].setCurrentText('LLM-Main')
assert panel.read_settings().llm.token == ''
assert panel.read_settings().llm.url == 'http://192.168.0.217:8765'
assert panel.preset.currentData() == 'custom'
requested = []
panel.apply_requested.connect(lambda _settings: requested.append('apply'))
panel.start_requested.connect(lambda _settings: requested.append('start'))
for role in ('llm', 'judge'):
    panel.fields[role]['token'].setText('custom-secret')
panel.btn_start_servers.click()
panel.btn_apply.click()
assert requested == ['start', 'apply']
panel.show_status({'llm': '준비 완료', 'judge': '오류 · 토큰 확인', 'stt': '준비 완료'})
assert [panel.role_states[role].text() for role in ('llm', 'judge')] == ['준비 완료', '준비 실패']
assert '토큰 확인' in panel.connection_status.text()
panel.set_busy(True)
panel.show_starting()
assert 'Mac 서버' in panel.connection_status.text()
assert not panel.btn_start_servers.isEnabled()
assert not panel.btn_test.isEnabled()
panel.set_busy(False)
assert panel.btn_test.isEnabled()
window.set_service_problem('연결 실패')
assert '연결 실패' in window.lbl_problem.text() and not window.lbl_problem.isHidden()
window.set_service_problem('')
assert window.lbl_problem.isHidden()
overlay = OverlayWindow()
overlay.show_suggestions('question', '발화', [Suggestion(1, '다음 질문', '질문')], answer_text='유지해야 하는 답변')
assert any(label.text() == '유지해야 하는 답변' for label in overlay.findChildren(QLabel))
window.close()
overlay.close()
'''
        self._run(scenario)
