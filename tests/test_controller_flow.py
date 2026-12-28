from __future__ import annotations

import json
import os
import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

from src.korean_tutor_assistant.controller import Controller
from src.korean_tutor_assistant.inference.client import InferenceError
from src.korean_tutor_assistant.models import Suggestion, Utterance
from src.korean_tutor_assistant.state import State


class _FakeLlm:
    def answer(self, utterance: Utterance, detailed: bool = False, **kwargs: object) -> str:
        return "튜터 답변"

    def reply(
        self,
        utterance: Utterance,
        selected_text: str,
        **kwargs: object,
    ) -> str:
        return "그렇군요. 더 이야기해 주세요."

    def suggestions(self, utterance: Utterance, **kwargs: object) -> list[Suggestion]:
        return [
            Suggestion(1, "첫 번째 후속 문장", "확장"),
            Suggestion(2, "두 번째 후속 문장", "질문"),
            Suggestion(3, "세 번째 후속 문장", "전환"),
        ]


class ControllerFlowTests(unittest.TestCase):
    def test_shutdown_stops_each_configured_host_once_and_reports_failure(self):
        controller = self._controller()
        controller._shutdown_hosts.update({'192.168.0.221', '192.168.0.150'})
        def stop(host):
            if host.endswith('221'):
                raise RuntimeError('connection failed')
            return {'host': host, 'ok': True}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'KTA_USER_DIR': folder}), \
                patch('src.korean_tutor_assistant.inference.lifecycle.shutdown_host', side_effect=stop) as shutdown:
            controller.shutdown()
            controller.shutdown()
            self.assertEqual(shutdown.call_count, 2)
            report = json.loads((Path(folder) / 'shutdown.private.json').read_text(encoding='utf-8'))
            self.assertEqual(len(report['errors']), 1)
            self.assertEqual(len(report['servers']), 1)

    def test_judge_routes_all_four_outcomes(self) -> None:
        for flags in ((False, False), (True, False), (False, True), (True, True)):
            controller = self._controller()
            controller.judge = type("Judge", (), {"classify": lambda _, text, f=flags: f})()
            controller._run_llm = lambda operation, fallback, on_success, **_: on_success(operation())
            answers, suggestions = [], []
            controller.answer_ready.connect(lambda *_: answers.append(True))
            controller.suggestions_ready.connect(lambda *_: suggestions.append(True))
            controller.submit("them", "그렇군요")
            self.assertEqual((bool(answers), bool(suggestions)), flags)

    def test_independent_configuration_does_not_prepare_or_share_clients(self) -> None:
        from src.korean_tutor_assistant.workspace import PipelineSettings
        from src.korean_tutor_assistant.inference.client import InferenceClient
        controller = self._controller()
        settings = PipelineSettings()
        settings.stt.url = "http://192.168.0.42:8765"
        with patch.object(InferenceClient, "request", side_effect=AssertionError("unexpected network")):
            controller.configure_pipeline(settings)
        self.assertEqual(controller.stt.client.url, settings.stt.url)
        self.assertEqual(controller.llm.client.url, settings.llm.url)
        self.assertIsNot(controller.stt.client, controller.llm.client)
        self.assertEqual(controller.judge.url, settings.judge.url)
        self.assertIs(controller.listener.stt, controller.stt)
        self.assertFalse(controller.pipeline_ready)

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def _controller(self) -> Controller:
        with patch.object(Controller, "_prepare_llm"), patch.object(Controller, "_prepare_stt"):
            controller = Controller()
        controller.llm = _FakeLlm()
        self.addCleanup(lambda: controller.shutdown(stop_servers=False))
        return controller

    def _offer(self, controller: Controller) -> None:
        controller.conv.offer([
            Suggestion(1, "부산에서 무엇을 먹었어요?", "질문"),
            Suggestion(2, "부산에서 무엇을 했어요?", "질문"),
            Suggestion(3, "다음에는 어디에 가고 싶어요?", "전환"),
        ])

    def test_unmatched_direct_input_resolves_to_fourth_choice(self) -> None:
        controller = self._controller()
        self._offer(controller)
        resolved: list[tuple[int, float, str]] = []
        controller.selection_resolved.connect(
            lambda index, score, text: resolved.append((index, score, text))
        )

        controller.submit("me", "오늘은 전혀 다른 이야기를 할래요")

        self.assertEqual(resolved[0][0], 4)
        self.assertEqual(resolved[0][2], "그 외")
        self.assertEqual(controller.conv.state, State.AWAITING_REPLY)
        self.assertEqual(controller.conv.thread.chosen[-1].index, 4)

    def test_developer_mode_adds_counterpart_to_transcript_and_offers_next_choices(self) -> None:
        controller = self._controller()
        controller.last_counterpart = Utterance(
            source="them", text="지난 주말에 부산 다녀왔어요", lang="ko", kind="chat"
        )
        self._offer(controller)
        controller.set_developer_mode(True)
        controller._run_llm = lambda operation, fallback, on_success, **_: on_success(operation())

        transcript: list[tuple[str, str]] = []
        generated_contexts: list[Utterance] = []
        controller.transcript_added.connect(
            lambda utt: transcript.append((utt.source, utt.text))
        )
        controller.suggestions_ready.connect(
            lambda utt, _suggestions: generated_contexts.append(utt)
        )

        controller.submit("me", "부산에서 무엇을 먹었어요?")

        self.assertEqual(transcript[0][0], "me")
        self.assertEqual(transcript[1], ("them", "그렇군요. 더 이야기해 주세요."))
        self.assertTrue(generated_contexts[-1].developer_generated)
        self.assertEqual(controller.conv.state, State.SUGGESTED)
        self.assertEqual(len(controller.conv.pending), 3)

    def test_async_llm_result_reaches_controller(self) -> None:
        controller = self._controller()
        results: list[str] = []

        controller._run_llm(
            lambda: "비동기 결과",
            lambda: "fallback",
            results.append,
        )

        deadline = time.time() + 2.0
        while time.time() < deadline and not results:
            self.app.processEvents()
            time.sleep(0.01)

        self.assertEqual(results, ["비동기 결과"])

    def _drain(self, done) -> None:
        deadline = time.time() + 2.0
        while time.time() < deadline and not done():
            self.app.processEvents()
            time.sleep(0.01)

    def _timed(self, controller: Controller, text: str) -> list[str]:
        shown: list[str] = []
        controller.timing_changed.connect(lambda timing: shown.append(
            f"{timing.caption()} {timing.seconds:.1f}초: {timing.details()}" if timing else ""))
        controller.submit("them", text)
        self._drain(lambda: shown and "중…" not in shown[-1])
        return shown

    def test_response_time_covers_judge_answer_and_model_load(self) -> None:
        controller = self._controller()

        class Judge:
            def classify(self, _text: str) -> tuple[bool, bool]:
                time.sleep(0.1)
                return True, True

        class Llm(_FakeLlm):
            load_seconds = 2.0

            def answer(self, utterance: Utterance, detailed: bool = False, **kwargs: object) -> str:
                time.sleep(0.2)
                return "답변"

        controller.judge, controller.llm = Judge(), Llm()
        shown = self._timed(controller, "은/는은 왜 달라요?")
        self.assertRegex(shown[0], r"^응답을 기다리는 중 0\.\d초: 판단 중…$")
        self.assertIn("답변 생성 중…", shown[-3])
        self.assertRegex(shown[-1], r"^응답까지 걸린 시간 0\.[3-9]초: 판단 0\.\d초 · 답변 생성 0\.\d초 · 제안 생성 0\.0초")
        self.assertRegex(shown[-1], r"답변 0\.\d초, 제안 0\.\d초에 표시")
        self.assertIn("모델을 다시 불러온 4.0초 포함", shown[-1])
        controller.reset()
        self.assertEqual(shown[-1], "")

    def test_response_time_names_silence_failure_and_mock(self) -> None:
        controller = self._controller()
        controller.judge = type("Judge", (), {"classify": lambda _self, _text: (False, False)})()
        self.assertIn("필요 없는 말로 판단", self._timed(controller, "그렇군요")[-1])

        def fail(_self, _text):
            raise InferenceError("판단 서버 연결/응답 실패")

        controller.judge = type("Judge", (), {"classify": fail})()
        self.assertTrue(self._timed(controller, "바다가 좋았어요")[-1].startswith("실패까지"))
        controller.set_developer_mode(True)
        controller.llm.answer = lambda *_args, **_kwargs: fail(None, None)
        self.assertIn("가짜 응답", self._timed(controller, "은/는은 왜 달라요?")[-1])
        controller.judge = None
        self.assertEqual(self._timed(controller, "네")[-1], "모델에 보낸 요청이 없습니다. 0.0초: ")

    def test_late_result_does_not_change_the_time_of_a_newer_input(self) -> None:
        controller = self._controller()

        class Judge:
            def classify(self, text: str) -> tuple[bool, bool]:
                time.sleep(0.2 if text == "먼저 한 말" else 0)
                return False, False

        controller.judge = Judge()
        controller.submit("them", "먼저 한 말")
        shown = self._timed(controller, "나중에 한 말")
        self.assertEqual(sum("필요 없는" in text for text in shown), 1)
        self.assertRegex(shown[-1], r"판단 0\.0초 · 대기 등 0\.\d초")

    def test_later_suggestion_request_keeps_pending_answer(self) -> None:
        controller = self._controller()
        answers: list[str] = []
        suggestions: list[str] = []

        controller._run_llm(lambda: "답변", lambda: "", answers.append, channel="answer")
        controller._run_llm(lambda: "제안", lambda: "", suggestions.append, channel="suggestions")
        self._drain(lambda: answers and suggestions)

        self.assertEqual(answers, ["답변"])
        self.assertEqual(suggestions, ["제안"])

    def test_question_discards_pending_suggestions(self) -> None:
        controller = self._controller()
        answers: list[str] = []
        suggestions: list[str] = []

        controller._run_llm(lambda: "제안", lambda: "", suggestions.append, channel="suggestions")
        controller._run_llm(lambda: "답변", lambda: "", answers.append, channel="answer")
        self._drain(lambda: answers)

        self.assertEqual(answers, ["답변"])
        self.assertEqual(suggestions, [])


    def test_live_final_from_me_resolves_pending_suggestion(self) -> None:
        controller = self._controller()
        self._offer(controller)
        resolved: list[int] = []
        controller.selection_resolved.connect(lambda index, _score, _text: resolved.append(index))

        controller._on_live_final("me", "부산에서 무엇을 먹었어요?")

        self.assertEqual(resolved, [1])
        self.assertEqual(controller.conv.state, State.AWAITING_REPLY)

    def test_live_final_from_counterpart_requests_suggestions(self) -> None:
        controller = self._controller()
        channels: list[str] = []
        controller._run_llm = lambda *_args, channel="suggestions", **_kw: channels.append(channel)

        controller._on_live_final("them", "지난 주말에 부산에 다녀왔는데 정말 좋았어요")

        self.assertEqual(channels, ["suggestions"])

    def test_server_problem_is_explained_until_a_request_succeeds(self) -> None:
        controller = self._controller()
        problems: list[str] = []
        statuses: list[str] = []
        controller.service_problem.connect(problems.append)
        controller.llm_error.connect(statuses.append)
        controller.llm_status.connect(statuses.append)

        def fail() -> str:
            raise InferenceError("AI 서버 연결/응답 실패: URLError")

        controller._run_llm(fail, lambda: "", lambda _text: None, channel="answer")
        self._drain(lambda: problems)
        self.assertTrue(problems[0].startswith("AI 서버 연결/응답 실패"))
        self.assertIn("Mac 서버 켜고 모델 준비", problems[0])
        self.assertIn("URLError", statuses[-1])
        controller._run_llm(lambda: "답변", lambda: "", lambda _text: None, channel="answer")
        self._drain(lambda: len(problems) == 2)
        self.assertEqual(problems[1], "")

    def test_start_failure_is_shown_only_for_roles_on_that_mac(self) -> None:
        from src.korean_tutor_assistant.workspace import PipelineSettings
        controller = self._controller()
        settings = PipelineSettings()
        controller.configure_pipeline(settings)
        prepared: list[str] = []
        controller.ai_client.request = lambda path, payload=None: prepared.append(path) or {}
        controller.judge.prepare = lambda: prepared.append("judge")
        controller.stt.load = lambda: prepared.append("stt")
        statuses: list[dict] = []
        controller.pipeline_status.connect(statuses.append)
        main = settings.judge.url.split("//")[1].split(":")[0]
        with patch("src.korean_tutor_assistant.inference.lifecycle.start_servers",
                   return_value={main: "LLM-Main: Neural Desk 세션이 사용 중입니다."}) as start:
            controller.prepare_pipeline(start_servers=True)
            self._drain(lambda: statuses)
            controller.prepare_pipeline()
            self._drain(lambda: len(statuses) == 2)
        start.assert_called_once_with(settings)
        self.assertIn("Neural Desk", statuses[0]["judge"])
        self.assertEqual((statuses[0]["llm"], statuses[0]["stt"]), ("준비 완료", "준비 완료"))
        self.assertEqual(statuses[1]["judge"], "준비 완료")
        self.assertTrue(controller.pipeline_ready)

    def test_lesson_speech_reports_use_to_both_macs_at_most_once_a_minute(self) -> None:
        class Server:
            def __init__(self) -> None:
                self.reports = 0

            def report_use(self) -> None:
                self.reports += 1
                raise RuntimeError("server is down")

        controller = self._controller()
        generation, judge = Server(), Server()
        controller.ai_client, controller.judge = generation, judge
        controller._on_live_final("me", "준비 전 발화")
        controller.pipeline_ready = True
        controller._on_live_final("me", "오늘은 날씨가 좋네요")
        controller._on_live_final("me", "산책하러 갈까요")
        self._drain(lambda: judge.reports)
        self.assertEqual((generation.reports, judge.reports), (1, 1))
        controller._use_reported -= 61
        controller._on_live_final("me", "내일은 어때요")
        self._drain(lambda: judge.reports == 2)
        self.assertEqual((generation.reports, judge.reports), (2, 2))

    def test_listening_is_refused_while_models_switch(self) -> None:
        controller = self._controller()
        controller._models_busy = True
        errors: list[str] = []
        controller.listening_error.connect(errors.append)

        controller.start_listening()

        self.assertTrue(errors)
        self.assertFalse(controller.listener.is_running)


    def _server_controller(self) -> Controller:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "servers.json"
        path.write_text(json.dumps({"default": "LLM-Main", "servers": {
            "LLM-Main": {"url": "http://192.168.0.221:8765", "token": "main"},
            "LLM-Node": {"url": "http://192.168.0.150:8765", "token": "node"},
        }}), encoding="utf-8")
        with patch.dict(os.environ, {"KTA_AI_SERVERS": str(path)}):
            return self._controller()

    def test_servers_file_sets_initial_server(self) -> None:
        controller = self._server_controller()

        self.assertEqual(controller.server_name, "LLM-Main")
        self.assertEqual(controller.ai_client.url, "http://192.168.0.221:8765")

    def test_select_server_retargets_and_reloads_catalog(self) -> None:
        controller = self._server_controller()
        controller.llm.warm_up = lambda: None
        controller.stt.load = lambda: controller.stt
        catalog = {"llm": [], "stt": [], "settings": {"llm_model": "qwen3.5:9b"}}
        controller.ai_client.models = lambda: catalog
        changed: list[str] = []
        catalogs: list[dict] = []
        controller.server_changed.connect(changed.append)
        controller.model_catalog_ready.connect(catalogs.append)

        controller.select_server("LLM-Node")
        self._drain(lambda: catalogs)

        self.assertEqual(changed, ["LLM-Node"])
        self.assertEqual(controller.ai_client.url, "http://192.168.0.150:8765")
        self.assertEqual(controller.ai_client.token, "node")
        self.assertEqual(catalogs, [catalog])
        self.assertFalse(controller._models_busy)

    def test_select_server_is_refused_while_models_switch(self) -> None:
        controller = self._server_controller()
        controller._models_busy = True
        changed: list[str] = []
        errors: list[str] = []
        controller.server_changed.connect(changed.append)
        controller.models_error.connect(errors.append)

        controller.select_server("LLM-Node")

        self.assertTrue(errors)
        self.assertEqual(changed, ["LLM-Main"])
        self.assertEqual(controller.ai_client.url, "http://192.168.0.221:8765")


if __name__ == "__main__":
    unittest.main()
