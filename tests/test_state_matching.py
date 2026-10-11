from __future__ import annotations

import unittest

from src.korean_tutor_assistant.models import Suggestion
from src.korean_tutor_assistant.state import MATCH_THRESHOLD, best_match, match_score


class StateMatchingTests(unittest.TestCase):
    def test_korean_paraphrase_matches_same_suggestion(self) -> None:
        suggestion = Suggestion(1, "부산에서 무엇을 먹었니?", "질문")

        score = match_score("부산에서 뭐먹었어요?", suggestion)
        match, _ = best_match("부산에서 뭐먹었어요?", [suggestion])

        self.assertGreaterEqual(score, MATCH_THRESHOLD)
        self.assertIs(match, suggestion)

    def test_short_korean_core_phrase_matches_same_suggestion(self) -> None:
        suggestion = Suggestion(1, "부산에서 무엇을 먹었니?", "질문")

        score = match_score("뭐 먹었", suggestion)
        match, _ = best_match("뭐 먹었", [suggestion])

        self.assertGreaterEqual(score, MATCH_THRESHOLD)
        self.assertIs(match, suggestion)

    def test_context_only_fragment_does_not_match(self) -> None:
        suggestion = Suggestion(1, "부산에서 무엇을 먹었니?", "질문")

        score = match_score("부산", suggestion)
        match, _ = best_match("부산", [suggestion])

        self.assertLess(score, MATCH_THRESHOLD)
        self.assertIsNone(match)

    def test_unrelated_korean_sentence_does_not_match(self) -> None:
        suggestion = Suggestion(1, "부산에서 무엇을 먹었니?", "질문")

        score = match_score("오늘은 집에서 영화를 봤어요", suggestion)
        match, _ = best_match("오늘은 집에서 영화를 봤어요", [suggestion])

        self.assertLess(score, MATCH_THRESHOLD)
        self.assertIsNone(match)

    def test_korean_paraphrase_matches_location_slot(self) -> None:
        suggestion = Suggestion(3, "가장 인상 깊은 곳", "장소")

        score = match_score("부산에서 제일 인상깊었던 곳이 어디예요?", suggestion)
        match, _ = best_match("부산에서 제일 인상깊었던 곳이 어디예요?", [suggestion])

        self.assertGreaterEqual(score, MATCH_THRESHOLD)
        self.assertIs(match, suggestion)

    def test_first_matching_substring_wins(self) -> None:
        first = Suggestion(1, "무슨 음식", "음식")
        later = Suggestion(2, "가장 인상 깊은 곳", "장소")

        match, score = best_match(
            "음식도 좋았지만 인상 깊은 곳도 기억에 남아요",
            [first, later],
        )

        self.assertIs(match, first)
        self.assertEqual(score, 1.0)

    def test_companion_alias_matches_particle_variant(self) -> None:
        suggestion = Suggestion(1, "누구와 함께", "동행")

        match, score = best_match("누구랑 갔어요?", [suggestion])

        self.assertIs(match, suggestion)
        self.assertEqual(score, 1.0)


if __name__ == "__main__":
    unittest.main()
