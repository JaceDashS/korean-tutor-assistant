from __future__ import annotations

import unittest

from src.korean_tutor_assistant.knowledge import get_default_knowledge_base
from src.korean_tutor_assistant.models import Utterance


class PronunciationRetrieverTests(unittest.TestCase):
    def setUp(self) -> None:
        self.knowledge = get_default_knowledge_base()

    def test_natural_question_finds_palatalization_without_rule_name(self) -> None:
        hits = self.knowledge.pronunciation_hits(
            "왜 '같이'를 '가치'처럼 발음해요?"
        )

        self.assertEqual(hits[0].rule.rule_id, "palatalization")
        self.assertEqual(hits[0].examples[0].form, "같이")

    def test_natural_question_finds_nasalization_without_rule_name(self) -> None:
        hits = self.knowledge.pronunciation_hits(
            "왜 '국물'이 '궁물'처럼 들려요?"
        )

        self.assertEqual(hits[0].rule.rule_id, "nasalization")
        self.assertEqual(hits[0].examples[0].pronunciation, "[궁물]")

    def test_english_pronunciation_question_finds_korean_rule(self) -> None:
        hits = self.knowledge.pronunciation_hits(
            "Why is 같이 pronounced like 가치?"
        )

        self.assertEqual(hits[0].rule.rule_id, "palatalization")

    def test_initial_sound_question_finds_du_eum_rule(self) -> None:
        hits = self.knowledge.pronunciation_hits(
            "왜 '여자'는 '녀자'라고 하지 않아요?"
        )

        self.assertEqual(hits[0].rule.rule_id, "du-eum")

    def test_follow_up_uses_recent_context_to_find_target_rule(self) -> None:
        context = (
            Utterance(
                source="them",
                text="국물",
                lang="ko",
                kind="chat",
            ),
        )

        hits = self.knowledge.pronunciation_hits(
            "왜 이렇게 발음해요?",
            conversation_context=context,
        )

        self.assertEqual(hits[0].rule.rule_id, "nasalization")

    def test_sibilant_is_a_concept_entry_but_not_a_pronunciation_rule_name(self) -> None:
        hits = self.knowledge.pronunciation_hits("치찰음에는 어떤 자음이 있어요?")

        self.assertEqual(hits[0].rule.rule_id, "sibilant")
        self.assertIn("ㅅ·ㅆ", hits[0].rule.summary)

    def test_context_contains_official_clause_for_prompt(self) -> None:
        context = self.knowledge.context_for("왜 같이를 가치처럼 발음해요?")

        self.assertIn("구개음화", context)
        self.assertIn("표준 발음법 제17항", context)
        self.assertIn("korean.go.kr", context)

    def test_markdown_search_prefers_collected_grammar_entry(self) -> None:
        context = self.knowledge.context_for("은/는 조사는 왜 이렇게 써요?")

        self.assertIn("000052.md", context)
        self.assertIn("주제", context)


if __name__ == "__main__":
    unittest.main()
