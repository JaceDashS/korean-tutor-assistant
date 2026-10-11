from __future__ import annotations

import json
import unittest

from src.korean_tutor_assistant.config import DEFAULT_LLM_MODEL
from src.korean_tutor_assistant.llm.ollama_engine import OllamaEngine, OllamaError
from src.korean_tutor_assistant.models import Utterance


class OllamaEngineTests(unittest.TestCase):
    def test_default_model_is_qwen_3b(self) -> None:
        self.assertEqual(OllamaEngine().model, DEFAULT_LLM_MODEL)
        self.assertIn("3b", DEFAULT_LLM_MODEL)

    def test_parse_json_from_markdown_fence(self) -> None:
        data = OllamaEngine._parse_json(
            '```json\n{"suggestions": [{"text": "안녕하세요"}]}\n```'
        )

        self.assertEqual(data["suggestions"][0]["text"], "안녕하세요")

    def test_suggestions_keep_three_valid_rows(self) -> None:
        engine = OllamaEngine()
        engine._generate = lambda *args, **kwargs: json.dumps(
            {
                "suggestions": [
                    {"text": "첫 번째", "intent": "확장", "gloss": "one"},
                    {"text": "두 번째", "intent": "질문", "gloss": "two"},
                    {"text": "세 번째", "intent": "전환", "gloss": "three"},
                    {"text": "네 번째", "intent": "초과", "gloss": "four"},
                ],
            },
            ensure_ascii=False,
        )

        suggestions = engine.suggestions(
            Utterance(source="them", text="안녕하세요", lang="ko", kind="chat")
        )

        self.assertEqual([item.index for item in suggestions], [1, 2, 3])
        self.assertEqual(suggestions[0].gloss, None)

    def test_suggestions_pad_short_model_response(self) -> None:
        engine = OllamaEngine()
        engine._generate = lambda *args, **kwargs: json.dumps(
            {"suggestions": [{"label": "무슨 음식", "intent": "음식"}]},
            ensure_ascii=False,
        )

        suggestions = engine.suggestions(
            Utterance(source="them", text="부산에 놀러갔어요", lang="ko", kind="chat")
        )

        self.assertEqual([item.index for item in suggestions], [1, 2, 3])
        self.assertEqual(
            [item.text for item in suggestions],
            ["무슨 음식", "가장 인상 깊은 곳", "누구와 함께"],
        )

    def test_suggestions_prompt_contains_recent_six_utterances(self) -> None:
        engine = OllamaEngine()
        prompts: list[str] = []
        engine._generate = lambda _system, prompt, _num_predict, **_kwargs: (
            prompts.append(prompt)
            or json.dumps({"suggestions": [{"text": "다음 문장", "intent": "이어가기"}]}, ensure_ascii=False)
        )
        context = tuple(
            Utterance(
                source="them" if index % 2 == 0 else "me",
                text=f"발화 {index}",
                lang="ko",
                kind="chat",
            )
            for index in range(7)
        )

        engine.suggestions(context[-1], conversation_context=context)

        self.assertNotIn("발화 0", prompts[0])
        for index in range(1, 7):
            self.assertIn(f"발화 {index}", prompts[0])

    def test_non_korean_suggestion_keeps_korean_gloss(self) -> None:
        engine = OllamaEngine()
        engine._generate = lambda *args, **kwargs: json.dumps(
            {
                "suggestions": [
                    {
                        "text": "釜山で何を食べましたか？",
                        "intent": "음식에 대해 묻기",
                        "gloss": "부산에서 무엇을 먹었어요?",
                    },
                ],
            },
            ensure_ascii=False,
        )

        suggestions = engine.suggestions(
            Utterance(source="them", text="週末に釜山へ行きました", lang="ja", kind="chat")
        )

        self.assertEqual(suggestions[0].gloss, "부산에서 무엇을 먹었어요?")

    def test_reply_retries_content_free_response(self) -> None:
        engine = OllamaEngine()
        responses = iter(("그럼?", "부산에서 밀면을 먹었어요."))
        calls: list[str] = []
        engine._generate = lambda _system, prompt, _num_predict, **_kwargs: (
            calls.append(prompt) or next(responses)
        )

        response = engine.reply(
            Utterance(source="them", text="지난 주말에 부산 다녀왔어요", lang="ko", kind="chat"),
            "부산에서 무엇을 먹었어요?",
        )

        self.assertEqual(response, "부산에서 밀면을 먹었어요.")
        self.assertEqual(len(calls), 2)

    def test_reply_retries_question_only_response(self) -> None:
        engine = OllamaEngine()
        responses = iter(("부산 맛집에 가보셨어요?", "부산에서 밀면을 먹었어요."))
        calls: list[str] = []
        engine._generate = lambda _system, prompt, _num_predict, **_kwargs: (
            calls.append(prompt) or next(responses)
        )

        response = engine.reply(
            Utterance(source="them", text="지난 주말에 부산 다녀왔어요", lang="ko", kind="chat"),
            "부산에서 무엇을 먹었어요?",
        )

        self.assertEqual(response, "부산에서 밀면을 먹었어요.")
        self.assertEqual(len(calls), 2)

    def test_reply_retries_question_after_detail_request(self) -> None:
        engine = OllamaEngine()
        responses = iter(("해물 파전은 정말 맛있었어요?", "해물 파전은 바삭하고 정말 맛있었어요."))
        calls: list[str] = []
        engine._generate = lambda _system, prompt, _num_predict, **_kwargs: (
            calls.append(prompt) or next(responses)
        )

        response = engine.reply(
            Utterance(source="them", text="부산에서 해물 파전을 먹었어요", lang="ko", kind="chat"),
            "자세하게 들려주세요",
        )

        self.assertEqual(response, "해물 파전은 바삭하고 정말 맛있었어요.")
        self.assertEqual(len(calls), 2)

    def test_answer_prompt_contains_rule_context_for_natural_pronunciation_question(self) -> None:
        engine = OllamaEngine()
        prompts: list[str] = []
        engine._generate = lambda _system, prompt, _num_predict, **_kwargs: (
            prompts.append(prompt) or "설명"
        )

        engine.answer(
            Utterance(
                source="them",
                text="왜 같이를 가치처럼 발음해요?",
                lang="ko",
                kind="question",
            )
        )

        self.assertIn("구개음화", prompts[0])
        self.assertIn("표준 발음법 제17항", prompts[0])
        self.assertIn("표기 → 실제 발음", prompts[0])

    def test_invalid_json_raises_ollama_error(self) -> None:
        with self.assertRaises(OllamaError):
            OllamaEngine._parse_json("not json")


if __name__ == "__main__":
    unittest.main()
