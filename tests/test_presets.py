from __future__ import annotations

import unittest

from src.korean_tutor_assistant.ui.control import PRESETS


class PresetTests(unittest.TestCase):
    def test_education_questions_exist_for_each_supported_language(self) -> None:
        question_tags = {tag for tag, _text in PRESETS if "질문" in tag}
        self.assertTrue({"ko · 질문", "ja · 질문", "en · 질문"}.issubset(question_tags))

        questions = {text for tag, text in PRESETS if "질문" in tag}
        self.assertIn("이 문장에서는 왜 '은'이 아니라 '는'을 써요?", questions)
        self.assertIn("この発音はどう練習すればいいですか？", questions)
        self.assertIn("How should I practice this pronunciation?", questions)


if __name__ == "__main__":
    unittest.main()
