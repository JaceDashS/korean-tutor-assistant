"""Qt desktop interaction tests run separately from the core application's QCoreApplication."""
import os
import subprocess
import sys
import unittest


class DesktopUiTests(unittest.TestCase):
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
assert panel.read_settings().llm.url == 'http://192.168.0.221:8765'
assert panel.preset.currentData() == 'custom'
panel.set_busy(True)
assert not panel.btn_test.isEnabled()
panel.set_busy(False)
assert panel.btn_test.isEnabled()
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
