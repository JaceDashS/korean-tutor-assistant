from __future__ import annotations

import unittest

from src.korean_tutor_assistant.models import Suggestion
from src.korean_tutor_assistant.state import (
    MATCH_THRESHOLD,
    PENALTY_CHOSEN,
    PENALTY_OFFERED,
    ConversationState,
    Thread,
    apply_penalties,
    avoid_intents,
    explain_match,
)
from src.korean_tutor_assistant.suggestions import predict_core_suggestions


def _sugs() -> list[Suggestion]:
    return [
        Suggestion(1, "무슨 음식", "음식", match_terms=("음식", "먹")),
        Suggestion(2, "인상 깊은 곳", "장소", match_terms=("장소", "어디")),
        Suggestion(3, "누구와 함께", "동행", match_terms=("누구", "친구")),
    ]


class PenaltyMemoryTests(unittest.TestCase):
    def test_offered_slot_gets_penalty_and_chosen_gets_more(self) -> None:
        thread = Thread()
        thread.note_offered(_sugs())
        thread.note_chosen(_sugs()[0])

        self.assertAlmostEqual(thread.penalty("장소"), PENALTY_OFFERED)
        self.assertAlmostEqual(thread.penalty("음식"), PENALTY_OFFERED + PENALTY_CHOSEN)
        self.assertEqual(thread.penalty("처음보는슬롯"), 0.0)

    def test_penalty_decays_over_turns_and_is_forgotten(self) -> None:
        thread = Thread()
        thread.note_offered(_sugs())
        first = thread.penalty("장소")

        thread.advance_turn()
        self.assertLess(thread.penalty("장소"), first)

        for _ in range(6):
            thread.advance_turn()
        self.assertEqual(thread.penalty("장소"), 0.0)

    def test_intent_is_the_comparison_unit_not_the_label(self) -> None:
        thread = Thread()
        thread.note_offered([Suggestion(1, "무슨 음식", "음식")])

        # 표시 문구가 달라도 같은 슬롯이면 감점을 물려받는다.
        self.assertGreater(thread.penalty_of(Suggestion(1, "먹은 음식", "음식")), 0.0)

    def test_apply_penalties_pushes_repeated_slot_back_and_renumbers(self) -> None:
        thread = Thread()
        thread.note_chosen(Suggestion(1, "무슨 음식", "음식"))

        ordered = apply_penalties(_sugs(), thread)

        self.assertEqual([item.text for item in ordered],
                         ["인상 깊은 곳", "누구와 함께", "무슨 음식"])
        self.assertEqual([item.index for item in ordered], [1, 2, 3])
        self.assertGreater(ordered[-1].penalty, 0.0)
        self.assertEqual(ordered[0].penalty, 0.0)

    def test_penalised_slot_still_returns_when_nothing_else_is_left(self) -> None:
        """하드 제외가 아니라 감점이므로 후보가 고갈되지 않는다."""
        thread = Thread()
        for suggestion in _sugs():
            thread.note_chosen(suggestion)

        ordered = apply_penalties(_sugs(), thread)

        self.assertEqual(len(ordered), 3)

    def test_rule_based_prediction_avoids_recently_used_slot(self) -> None:
        thread = Thread()
        text = "지난 주말에 부산 다녀왔어요"
        first = predict_core_suggestions(text, "ko", penalty=thread.penalty)
        thread.note_offered(first)

        second = predict_core_suggestions(text, "ko", penalty=thread.penalty)

        self.assertNotEqual([item.intent for item in first],
                            [item.intent for item in second])

    def test_avoid_intents_lists_recent_slots_first(self) -> None:
        thread = Thread()
        thread.note_offered(_sugs())
        thread.note_chosen(_sugs()[2])

        self.assertEqual(avoid_intents(thread)[0], "동행")

    def test_discard_clears_penalty_memory_with_the_thread(self) -> None:
        conv = ConversationState()
        conv.offer(_sugs())
        conv.choose(_sugs()[0])
        self.assertGreater(conv.thread.penalty("음식"), 0.0)

        conv.discard()

        self.assertEqual(conv.thread.penalty("음식"), 0.0)


class SelectionReportTests(unittest.TestCase):
    def test_report_names_the_matched_suggestion_with_all_scores(self) -> None:
        pending = _sugs()

        report = explain_match("뭐 먹었어요?", pending)

        self.assertEqual(report.chosen_index, 1)
        self.assertEqual(report.chosen_text, "무슨 음식")
        self.assertGreaterEqual(report.score, MATCH_THRESHOLD)
        self.assertEqual(len(report.candidates), 3)
        # 후보는 점수 내림차순이고, 1등은 실제로 선택된 제안이다.
        scores = [candidate.score for candidate in report.candidates]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertIs(report.candidates[0].suggestion, pending[0])
        self.assertTrue(report.candidates[0].passed)

    def test_unmatched_utterance_is_reported_as_other(self) -> None:
        report = explain_match("내일 비가 온대요", _sugs())

        self.assertEqual(report.chosen_index, 4)
        self.assertEqual(report.chosen_text, "그 외")
        self.assertLess(report.score, MATCH_THRESHOLD)
        self.assertTrue(all(not c.passed for c in report.candidates))


if __name__ == "__main__":
    unittest.main()
