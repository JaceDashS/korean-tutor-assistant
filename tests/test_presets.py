from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from src.korean_tutor_assistant.workspace import PipelineSettings, apply_preset

from src.korean_tutor_assistant.examples import CATEGORIES, EXAMPLES
from src.korean_tutor_assistant.triage import triage


class PresetTests(unittest.TestCase):
    def test_pipeline_preset_preserves_custom_hosts_and_tokens(self) -> None:
        settings = PipelineSettings()
        settings.stt.computer = "My audio PC"
        settings.stt.url = "http://192.168.0.42:8765"
        settings.stt.token = "audio-secret"
        settings.llm.token = "generation-secret"
        result = apply_preset(settings, "fast")
        self.assertEqual(result.stt.model, "small")
        self.assertEqual(result.stt.computer, "My audio PC")
        self.assertEqual(result.stt.token, "audio-secret")
        self.assertEqual(result.llm.token, "generation-secret")
        self.assertEqual(settings.stt.model, "large-v3-turbo")
        self.assertFalse(apply_preset(settings, "rules").judge_enabled)

    def test_pipeline_settings_survive_restart_and_reject_invalid_origin(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.private.json"
            settings = PipelineSettings()
            settings.llm.token = "secret"
            settings.save(path)
            loaded = PipelineSettings.load(path)
            self.assertEqual(loaded.llm.token, "secret")
            self.assertNotIn("secret", repr(loaded))
            loaded.stt.url = "http://example.com/not-an-origin"
            with self.assertRaises(ValueError):
                loaded.save(path)
            self.assertEqual(PipelineSettings.load(path).stt.url, "local")

    def test_education_questions_exist_for_each_supported_language(self) -> None:
        questions = {text for _category, text in EXAMPLES if triage(text)[0] == "question"}
        self.assertEqual({triage(text)[1] for text in questions}, {"ko", "ja", "en"})
        self.assertIn("이 문장에서는 왜 '은'이 아니라 '는'을 써요?", questions)
        self.assertIn("この発音はどう練習すればいいですか？", questions)
        self.assertIn("How should I practice this pronunciation?", questions)

    def test_examples_are_plentiful_and_unique(self) -> None:
        texts = [text for _category, text in EXAMPLES]
        self.assertGreaterEqual(len(texts), 100)
        self.assertEqual(len(texts), len(set(texts)))
        self.assertEqual([text for text in texts if text != text.strip() or not text], [])
        for category in CATEGORIES:
            self.assertGreaterEqual(sum(row.category == category for row in EXAMPLES), 3, category)


if __name__ == "__main__":
    unittest.main()
