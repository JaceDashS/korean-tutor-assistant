from __future__ import annotations

import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

from src.korean_tutor_assistant.controller import Controller
from src.korean_tutor_assistant.llm.ollama_engine import OllamaEngine
from src.korean_tutor_assistant.models import Utterance
from src.korean_tutor_assistant.state import State, best_match
from src.korean_tutor_assistant.suggestions import (
    is_meaningful_partial,
    partial_matches_final,
    predict_core_suggestions,
)


class CoreSuggestionTests(unittest.TestCase):
    def test_llm_compact_label_format_is_parsed(self) -> None:
        engine = OllamaEngine()
        engine._generate = lambda *args, **kwargs: (
            '{"suggestions":[{"label":"무슨 음식","intent":"음식",'
            '"match_terms":["음식","뭐 먹","먹"]}]}'
        )

        suggestions = engine.suggestions(
            Utterance(source="them", text="부산에 놀러갔어요", lang="ko", kind="chat")
        )

        self.assertEqual(suggestions[0].text, "무슨 음식")
        self.assertEqual(suggestions[0].match_terms[1], "뭐 먹")

    def test_travel_partial_returns_compact_slots(self) -> None:
        suggestions = predict_core_suggestions("부산에 놀러", "ko")

        self.assertEqual(
            [item.text for item in suggestions],
            ["무슨 음식", "가장 인상 깊은 곳", "누구와 함께"],
        )
        self.assertTrue(all("?" not in item.text for item in suggestions))

    def test_partial_prediction_matches_natural_full_question(self) -> None:
        suggestions = predict_core_suggestions("부산에 놀러갔어요", "ko")

        match, score = best_match("부산에서 뭐 먹었어요?", suggestions)

        self.assertEqual(match.text if match else None, "무슨 음식")
        self.assertGreaterEqual(score, 0.45)

    def test_question_and_backchannel_do_not_start_preview(self) -> None:
        self.assertTrue(is_meaningful_partial("부산에 놀러"))
        self.assertFalse(is_meaningful_partial("부산에서 뭐 먹"))
        self.assertFalse(is_meaningful_partial("그렇군요"))

    def test_final_text_can_reuse_prefix_prediction(self) -> None:
        self.assertTrue(partial_matches_final("부산에 놀러", "부산에 놀러갔어요"))
        self.assertFalse(partial_matches_final("부산에 놀러", "오늘은 집에 있었어요"))


class ControllerPartialSuggestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_partial_preview_is_not_active_until_final_transcript(self) -> None:
        with patch.object(Controller, "_prepare_llm"), patch.object(Controller, "_prepare_stt"):
            controller = Controller()
        self.addCleanup(controller.shutdown)

        previews: list[list[str]] = []
        controller.partial_suggestions_ready.connect(
            lambda _utt, suggestions: previews.append([item.text for item in suggestions])
        )
        controller._run_llm = lambda *_args, **_kwargs: self.fail(
            "호환되는 부분 예측은 최종 확정에서 LLM을 다시 호출하면 안 됩니다"
        )

        controller.submit_partial("them", "부산에 놀러")

        self.assertEqual(controller.conv.state, State.IDLE)
        self.assertEqual(controller.conv.thread.window, [])
        self.assertEqual(previews[-1][0], "무슨 음식")

        controller.submit_partial("them", "부산에 놀러갔어요", final=True)

        self.assertEqual(controller.conv.state, State.SUGGESTED)
        self.assertEqual(controller.conv.pending[0].text, "무슨 음식")


if __name__ == "__main__":
    unittest.main()
