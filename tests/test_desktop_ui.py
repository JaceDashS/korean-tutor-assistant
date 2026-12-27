"""Qt desktop interaction tests run separately from the core application's QCoreApplication."""
import os
import subprocess
import sys
import unittest


class DesktopUiTests(unittest.TestCase):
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
    with patch('korean_tutor_assistant.ui.appearance.save_theme', side_effect=OSError('read only')), patch('korean_tutor_assistant.ui.control.QMessageBox.warning') as warning:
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
        environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
        result = subprocess.run([sys.executable, "-c", scenario], env=environment,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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
        environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
        result = subprocess.run([sys.executable, "-c", scenario], env=environment,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
