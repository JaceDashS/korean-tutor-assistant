"""실제 HTTP 연결을 사용하는 LAN 추론 통합 검사. 모델은 가짜 엔진으로 대체한다."""
from __future__ import annotations
import base64
import os
import sys
import threading
import unittest
import tempfile
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import numpy as np
from korean_tutor_assistant.inference.client import InferenceClient, InferenceError, RemoteLlmEngine, RemoteSttEngine
from korean_tutor_assistant.inference.server import InferenceService, create_server
from korean_tutor_assistant.models import Utterance, Suggestion


class ModelLabReviewTests(unittest.TestCase):
    def test_review_is_saved_and_rejects_traversal_and_in_progress_results(self):
        from model_lab import Lab
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "config.json"
            config.write_text('{"servers":{}}', encoding="utf-8")
            result_path = root / "123.json"
            result_path.write_text('{"complete":true,"rows":[{"quality":"unreviewed"}]}', encoding="utf-8")
            lab = Lab(config, root)
            lab.call(dict(action="review", id="123", index=0, rating="partial"))
            self.assertEqual(json.loads(result_path.read_text())["rows"][0]["quality"], "partial")
            with self.assertRaisesRegex(ValueError, "invalid result id"):
                lab.call(dict(action="review", id="../123", index=0, rating="partial"))
            with self.assertRaisesRegex(ValueError, "invalid sample"):
                lab.call(dict(action="review", id="123", index=-1, rating="partial"))
            result_path.write_text('{"complete":false,"rows":[{}]}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "still running"):
                lab.call(dict(action="review", id="123", index=0, rating="partial"))


class FakeLlm:
    def __init__(self):
        self.current_in_context = False
        self.prepares = 0

    def warm_up(self):
        self.prepares += 1

    def answer(self, utterance, detailed=False, conversation_context=()):
        self.current_in_context = any(item is utterance for item in conversation_context)
        return "자세한 설명" if detailed else "튜터 답변"

    def suggestions(self, utterance, **kwargs):
        return [Suggestion(1, "무슨 음식", "음식", match_terms=("음식", "먹"))]

    def reply(self, utterance, selected_text, **kwargs):
        return selected_text + " 응답"


class FakeStt:
    def load(self):
        return self

    def transcribe(self, audio, language=None):
        self.audio = audio
        return "안녕하세요", SimpleNamespace(language=language or "ko", language_probability=0.99)


class LanInferenceTests(unittest.TestCase):
    def test_benchmark_endpoint_auth_validation_and_dispatch(self):
        with self.assertRaises(InferenceError):
            InferenceClient(self.client.url, "wrong", 2).request("/v1/benchmark", {"text": "부산에 갔어요"})
        with self.assertRaises(InferenceError):
            self.client.request("/v1/benchmark", {"text": ""})
        with self.assertRaisesRegex(InferenceError, "model changed"):
            self.client.request("/v1/benchmark", {"text": "부산에 갔어요", "expected_model": "different"})
        with patch("korean_tutor_assistant.inference.benchmark.measure", return_value={"total_s": 0.5}):
            self.assertEqual(self.client.request("/v1/benchmark", {"text": "부산에 갔어요"})["total_s"], 0.5)

    def setUp(self):
        self.llm, self.stt = FakeLlm(), FakeStt()
        self.service = InferenceService(self.llm, self.stt)
        self.server = create_server(port=0, token="test-token-at-least-16", service=self.service)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = InferenceClient("http://127.0.0.1:" + str(self.server.server_port), "test-token-at-least-16", 2)
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def test_authenticated_health_and_repeated_prepare_reloads_llm(self):
        self.assertFalse(self.client.health()["ready"]["llm"])
        engine = RemoteLlmEngine(self.client)
        engine.warm_up()
        engine.warm_up()
        self.assertEqual(self.llm.prepares, 2)
        self.assertTrue(self.client.health()["ready"]["llm"])
        with self.assertRaises(InferenceError):
            InferenceClient(self.client.url, "wrong", 2).health()

    def test_llm_context_identity_and_suggestion_round_trip(self):
        engine = RemoteLlmEngine(self.client)
        utterance = Utterance("them", "같이가 왜 가치예요?", kind="question")
        self.assertEqual(engine.answer(utterance, True, [utterance]), "자세한 설명")
        self.assertTrue(self.llm.current_in_context)
        self.assertEqual(engine.suggestions(utterance)[0].match_terms, ("음식", "먹"))
        self.assertEqual(engine.reply(utterance, "밀면"), "밀면 응답")

    def test_model_load_time_reaches_the_app(self):
        engine = RemoteLlmEngine(self.client)
        utterance = Utterance("them", "같이가 왜 가치예요?", kind="question")
        self.llm.load_seconds = 3.0
        engine.answer(utterance)
        self.assertEqual(engine.load_seconds, 0.0)
        answer = self.llm.answer

        def slow(*args, **kwargs):
            self.llm.load_seconds += 1.25
            return answer(*args, **kwargs)

        self.llm.answer = slow
        engine.answer(utterance)
        self.assertEqual(engine.load_seconds, 1.25)

    def test_stt_samples_and_metadata_round_trip(self):
        engine = RemoteSttEngine(self.client)
        engine.load()
        audio = np.array([0.1, -0.2, 0], dtype=np.float32)
        text, info = engine.transcribe(audio, "ja")
        self.assertEqual(text, "안녕하세요")
        self.assertEqual(info.language, "ja")
        np.testing.assert_allclose(self.stt.audio, audio, atol=1 / 32767)
        for invalid in [np.zeros((4, 2)), np.array([np.nan]), np.zeros(480001), np.array([])]:
            with self.assertRaises(ValueError):
                engine.transcribe(invalid)

    def test_legacy_float32_audio_is_still_accepted(self):
        audio = np.array([0.25, -0.5], dtype="<f4")
        result = self.client.request("/v1/stt", {
            "audio": base64.b64encode(audio.tobytes()).decode(), "sample_rate": 16000,
        })
        self.assertEqual(result["text"], "안녕하세요")
        np.testing.assert_array_equal(self.stt.audio, audio)

    def test_pcm16_payload_is_half_the_float32_size(self):
        from korean_tutor_assistant.inference.protocol import encode_audio
        audio = np.zeros(16000, dtype=np.float32)
        payload = encode_audio(audio)
        self.assertEqual(payload["encoding"], "pcm16")
        self.assertLess(len(payload["audio"]), len(base64.b64encode(audio.tobytes())) * 0.6)

    def test_malformed_audio_and_context_are_rejected(self):
        for payload in [
            {"audio": "!!!", "sample_rate": 16000},
            {"audio": "YQ==", "sample_rate": 16000},
            {"audio": base64.b64encode(np.array([np.inf], dtype="<f4")).decode(), "sample_rate": 16000},
            {"audio": "AAAAAA==", "sample_rate": 48000},
            {"audio": "YQ==", "sample_rate": 16000, "encoding": "pcm16"},
            {"audio": "AAAA", "sample_rate": 16000, "encoding": "mp3"},
        ]:
            with self.assertRaises(InferenceError):
                self.client.request("/v1/stt", payload)
        with self.assertRaises(InferenceError):
            self.client.request("/v1/llm", {"operation": "answer", "utterance": {"source": "invalid", "text": "x"}})
        with self.assertRaises(InferenceError):
            self.client.request("/v1/llm", {"operation": "not-a-method"})

    def test_model_failure_is_503(self):
        with patch.object(self.llm, "warm_up", side_effect=RuntimeError("model missing")):
            with self.assertRaisesRegex(InferenceError, "503"):
                RemoteLlmEngine(self.client).warm_up()
        self.assertFalse(self.service.ready["llm"])

    def test_missing_token_and_unsafe_origin(self):
        with self.assertRaises(InferenceError):
            InferenceClient(self.client.url, "").health()
        with self.assertRaises(ValueError):
            create_server(port=0, token="short")
        for url in ["file:///tmp/test", "http://example.com/path", "http://user:pass@example.com"]:
            with self.assertRaises(ValueError):
                InferenceClient(url, "test")

    def test_payload_limit_and_unknown_route(self):
        request = Request(self.client.url + "/v1/stt", data=b"{}", headers={
            "Authorization": "Bearer test-token-at-least-16", "Content-Type": "application/json", "Content-Length": "3000001"})
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=2)
        self.assertEqual(caught.exception.code, 413)
        with self.assertRaisesRegex(InferenceError, "404"):
            self.client.request("/unknown")


class ControllerBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_remote_adapters_and_production_error_do_not_use_mock(self):
        from korean_tutor_assistant.controller import Controller
        with patch.object(Controller, "_prepare_llm"), patch.object(Controller, "_prepare_stt"):
            controller = Controller()
        self.addCleanup(controller.shutdown)
        self.assertIsInstance(controller.llm, RemoteLlmEngine)
        self.assertIsInstance(controller.stt, RemoteSttEngine)
        fallback = []
        results = []
        controller._on_llm_error(("answer", 0), "disconnected", lambda: fallback.append(1) or "mock", results.append)
        self.assertEqual(fallback, [])
        self.assertEqual(results, [])
        controller.set_developer_mode(True)
        controller._on_llm_error(("answer", 0), "disconnected", lambda: "mock", results.append)
        self.assertEqual(results, ["mock"])

    def test_stale_reply_cannot_overwrite_reset_state(self):
        from korean_tutor_assistant.controller import Controller
        with patch.object(Controller, "_prepare_llm"), patch.object(Controller, "_prepare_stt"):
            controller = Controller()
        self.addCleanup(controller.shutdown)
        results = []
        for channel in ("answer", "suggestions", "reply"):
            request_id = (channel, controller._llm_generation[channel])
            controller.reset()
            controller._on_llm_result(request_id, "stale", results.append)
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
