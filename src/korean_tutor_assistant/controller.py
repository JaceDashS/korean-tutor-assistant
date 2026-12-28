"""파이프라인 오케스트레이션 — UI에서 분리된 상태 기계."""

from __future__ import annotations

from collections.abc import Callable
import logging
import os
from typing import Any
import threading
import time
from urllib.parse import urlsplit
import weakref

from PySide6.QtCore import QObject, QThreadPool, Signal

from . import mock_engine
from .audio.live import LiveListener
from .audio.mic_test import MicTestTask
from .audio.recorder import SessionRecorder
from .inference.client import (
    InferenceClient,
    RemoteLlmEngine,
    RemoteSttEngine,
    ServerProfile,
    load_server_profiles,
)
from .models import MatchCandidate, SelectionReport, State, Suggestion, Utterance
from .state import (
    MATCH_THRESHOLD,
    ConversationState,
    apply_penalties,
    avoid_intents,
    explain_match,
    first_substring_match,
)
from .suggestions import (
    complete_suggestions,
    is_meaningful_partial,
    partial_matches_final,
    predict_core_suggestions,
)
from .tasks import Task
from .timing import ResponseTiming
from .triage import triage


logger = logging.getLogger(__name__)

# LLM 요청 채널. 질문 답변은 끼어든 제안·시뮬레이션 응답을 무효화하지만,
# 제안 요청은 앞선 답변을 무효화하지 않는다.
LLM_CHANNELS = ("answer", "suggestions", "reply", "judge")
_LLM_SUPERSEDES = {
    "answer": ("answer", "suggestions", "reply"),
    "suggestions": ("suggestions",),
    "reply": ("reply",),
    "judge": ("judge", "answer", "suggestions", "reply"),
}


# 수업 중임을 Mac 서버에 알리는 최소 간격(초).
USE_REPORT_SECONDS = 60.0


def describe_problem(message: str) -> str:
    """작업 오류에서 예외 이름을 떼고, 연결 실패면 해결 방법을 덧붙인다."""
    text = message.removeprefix("InferenceError: ")
    if "연결/응답 실패" in text:
        text += " · 서버가 꺼져 있으면 시작 준비에서 ‘Mac 서버 켜고 모델 준비’를 누르세요."
    return text


class Controller(QObject):
    transcript_added = Signal(object)          # Utterance
    answer_ready = Signal(object, str)         # Utterance, 답변 텍스트
    suggestions_ready = Signal(object, list)   # Utterance(맥락), list[Suggestion]
    partial_suggestions_ready = Signal(object, list)  # 부분 전사 미리보기
    partial_suggestions_cleared = Signal()
    suggestion_chosen = Signal(object, float)  # Suggestion, 매칭 점수
    selection_resolved = Signal(int, float, str)  # 1~3 제안, 4=그 외, 점수, 표시명
    selection_explained = Signal(object)       # SelectionReport — 판정 근거
    suggestions_dropped = Signal(str)          # 사유
    state_changed = Signal(str)
    recording_started = Signal(str)            # 세션 디렉터리
    recording_finished = Signal(object)        # RecordingSummary
    recording_error = Signal(str)
    llm_status = Signal(str)
    llm_error = Signal(str)
    timing_changed = Signal(str)               # 입력부터 응답까지 걸린 시간
    service_problem = Signal(str)              # 수업 화면에 보일 서버 문제, 해결되면 빈 문자열
    stt_status = Signal(str)
    stt_error = Signal(str)
    model_catalog_ready = Signal(object)
    model_settings_ready = Signal(object)
    models_error = Signal(str)
    models_busy = Signal(bool)
    server_changed = Signal(str)
    mic_test_state = Signal(bool)
    mic_test_status = Signal(str)
    mic_test_error = Signal(str)
    listening_changed = Signal(bool)
    listening_error = Signal(str)
    pipeline_status = Signal(object)

    def __init__(self, *, autostart: bool = True) -> None:
        super().__init__()
        self.conv = ConversationState()
        self.last_question: Utterance | None = None
        self.last_counterpart: Utterance | None = None
        self.developer_mode = False
        # KTA_AI_SERVERS가 있으면 그 파일의 시작 서버가 KTA_AI_URL보다 우선한다.
        self.servers: list[ServerProfile] = []
        self.server_name = ""
        servers_path = os.environ.get("KTA_AI_SERVERS")
        if servers_path:
            self.servers, self.server_name = load_server_profiles(servers_path)
            start = next(p for p in self.servers if p.name == self.server_name)
            client = InferenceClient(start.url, start.token)
        else:
            client = InferenceClient()
        self.ai_client = client
        self._models_busy = False
        self.judge = None
        self.pipeline_settings = None
        self.pipeline_ready = False
        self._use_reported: float | None = None
        self._shutdown_hosts: set[str] = set()
        self._shutdown_complete = False
        self.shutdown_errors: list[str] = []
        self.signal_monitor = None
        self.llm = RemoteLlmEngine(client)
        self._llm_pool = QThreadPool(self)
        self._llm_pool.setMaxThreadCount(1)
        self._tasks: set[Task] = set()
        self._llm_generation = dict.fromkeys(LLM_CHANNELS, 0)
        self._timing: ResponseTiming | None = None
        self._partial_revision = 0
        self._partial_preview_text = ""
        self._partial_preview: list[Suggestion] = []
        self._mic_test_task: MicTestTask | None = None
        self._mic_test_stop: threading.Event | None = None
        self._mic_test_source = "me"
        self.stt = RemoteSttEngine(client)
        self._stt_pool = QThreadPool(self)
        self._stt_pool.setMaxThreadCount(1)
        self.recorder = SessionRecorder()
        self.recorder.started.connect(self.recording_started)
        self.recorder.finished.connect(self.recording_finished)
        self.recorder.error.connect(self.recording_error)
        # 리스너 시그널은 캡처·전사 스레드에서 나오므로 메서드에 연결해 UI 스레드에서 처리한다.
        self.listener = LiveListener(self.stt)
        self.listener.partial.connect(self._on_live_partial)
        self.listener.final.connect(self._on_live_final)
        self.listener.error.connect(self.listening_error)
        self.listener.running_changed.connect(self.listening_changed)
        self._llm_name = "LLM"
        self.llm_status.emit("서버 LLM 대기")
        if autostart:
            self._prepare_llm()
            self._prepare_stt()

    def configure_pipeline(self, settings) -> None:
        """Assign independent engines without loading a model or contacting a server."""
        if self._models_busy or self.listener.is_running or self.recorder.is_recording or self._mic_test_task:
            raise ValueError("듣기·녹음·테스트·모델 준비를 중지한 뒤 설정하세요.")
        settings.validate()
        from .inference.lifecycle import endpoint_hosts
        shutdown_hosts = endpoint_hosts(settings)
        if self.listener.is_stopping:
            raise ValueError("이전 듣기를 정리하는 중입니다. 잠시 후 설정하세요.")
        if self._tasks:
            raise ValueError("현재 모델 요청이 끝난 뒤 설정하세요.")
        if self.signal_monitor is not None and self.signal_monitor.is_running:
            raise ValueError("입력 테스트를 중지한 뒤 설정하세요.")
        from .inference.judge import JudgeClient
        from .stt.faster_whisper_engine import FasterWhisperEngine
        llm_client = InferenceClient(settings.llm.url, settings.llm.token, timeout=30)
        stt = (FasterWhisperEngine(settings.stt.model) if settings.stt.url == "local"
               else RemoteSttEngine(InferenceClient(settings.stt.url, settings.stt.token, timeout=30)))
        judge = JudgeClient(settings.judge.url, settings.judge.token, settings.judge.model) if settings.judge_enabled else None
        self.reset()
        old_stt = self.stt
        self.ai_client = llm_client
        self.llm = RemoteLlmEngine(llm_client)
        self.stt = stt
        self.listener.stt = stt
        self.judge = judge
        self.pipeline_settings = settings
        self._shutdown_hosts.update(shutdown_hosts)
        self.pipeline_ready = False
        self._llm_name = settings.llm.model
        for name, value in (("KTA_MIC_DEVICE", settings.mic_device), ("KTA_LOOPBACK_DEVICE", settings.loopback_device)):
            os.environ[name] = value
        if hasattr(old_stt, "unload"):
            old_stt.unload()

    def prepare_pipeline(self, *, start_servers: bool = False) -> None:
        """Prepare only the selected engines on a worker and report each role independently."""
        settings = self.pipeline_settings
        if not settings or self._models_busy or self.listener.is_running or self._mic_test_task:
            return
        self._models_busy = True
        self.models_busy.emit(True)

        def operation():
            from .inference.lifecycle import start_servers as start
            failures = start(settings) if start_servers else {}
            statuses = {}
            for role in ("llm", "judge", "stt"):
                try:
                    host = urlsplit(getattr(settings, role).url).hostname
                    if host in failures and (role != "judge" or self.judge):
                        raise RuntimeError(failures[host])
                    if role == "llm":
                        self.ai_client.request("/v1/config", {"llm_model": settings.llm.model})
                        self.llm.warm_up()
                    elif role == "judge":
                        if self.judge:
                            self.judge.prepare()
                    else:
                        if settings.stt.url != "local":
                            self.stt.client.request("/v1/config", {"stt_model": settings.stt.model})
                        self.stt.load()
                    statuses[role] = "준비 완료"
                except Exception as exc:
                    statuses[role] = f"오류 · {exc}"
            return statuses

        def finish(statuses):
            self._models_busy = False
            self.pipeline_ready = all(value == "준비 완료" for value in statuses.values())
            self.models_busy.emit(False)
            if self.pipeline_ready:
                self.service_problem.emit("")
            self.pipeline_status.emit(statuses)

        self._start_task(self._llm_pool, operation, finish,
                         lambda message: finish({"llm": message, "judge": message, "stt": message}))

    def _prepare_llm(self) -> None:
        """서버 LLM을 워커에서 한 번 호출해 첫 실제 요청을 빠르게 한다."""
        def on_ready(_result: Any) -> None:
            if isinstance(_result, dict) and "settings" in _result:
                self._remember_llm(_result["settings"])
                self.model_settings_ready.emit(_result["settings"])
            self.llm_status.emit(f"서버 {self._llm_name} 준비 완료")

        def on_error(message: str) -> None:
            self.llm_error.emit(message)

        self.llm_status.emit(f"AI 서버 · {self._llm_name} 준비 중")
        self._start_task(self._llm_pool, lambda: (self.llm.warm_up(), self.ai_client.health())[1], on_ready, on_error)

    def _prepare_stt(self) -> None:
        """Whisper 모델을 UI 스레드를 막지 않고 미리 적재한다."""
        def on_ready(_engine: Any) -> None:
            self.stt_status.emit("서버 STT 준비 완료")

        def on_error(message: str) -> None:
            self.stt_error.emit(message)

        self.stt_status.emit("AI 서버 · Whisper STT 준비 중")
        self._start_task(self._stt_pool, self.stt.load, on_ready, on_error)

    def refresh_models(self) -> None:
        def ready(catalog: Any) -> None:
            self.model_catalog_ready.emit(catalog)

        def error(message: str) -> None:
            self.models_error.emit(message)

        self._start_task(self._llm_pool, self.ai_client.models, ready, error)

    def apply_models(self, llm_model: str, stt_model: str) -> None:
        if self._models_busy or self._mic_test_task is not None or self.listener.is_running:
            self.models_error.emit("실시간 듣기·마이크 테스트·모델 전환이 끝난 뒤 다시 적용하세요.")
            return
        self._models_busy = True
        self.models_busy.emit(True)
        self.reset()

        def operation() -> Any:
            self.ai_client.configure(llm_model, stt_model)
            self.llm.warm_up()
            self.stt.load()
            return self.ai_client.models()

        def finish() -> None:
            self._models_busy = False
            self.models_busy.emit(False)

        def ready(catalog: Any) -> None:
            finish()
            if isinstance(catalog, dict) and "settings" in catalog:
                self._remember_llm(catalog["settings"])
            self.model_catalog_ready.emit(catalog)
            self.llm_status.emit(f"서버 {self._llm_name} 준비 완료")
            self.stt_status.emit("서버 STT 준비 완료")

        def error(message: str) -> None:
            finish()
            self.models_error.emit(message)
            self.refresh_models()

        self.llm_status.emit("모델 전환 중")
        self._start_task(self._llm_pool, operation, ready, error)

    def select_server(self, name: str) -> None:
        """설정 파일의 다른 AI 서버로 바꾸고, 그 서버의 모델을 준비한 뒤 목록을 다시 받는다."""
        profile = next((p for p in self.servers if p.name == name), None)
        if profile is None or profile.name == self.server_name:
            return
        if self._models_busy or self._mic_test_task is not None or self.listener.is_running:
            self.models_error.emit("실시간 듣기·마이크 테스트·모델 전환이 끝난 뒤 서버를 바꾸세요.")
            self.server_changed.emit(self.server_name)
            return
        self._models_busy = True
        self.models_busy.emit(True)
        self.reset()
        self.ai_client.retarget(profile.url, profile.token)
        self.server_name = profile.name
        self.server_changed.emit(profile.name)

        def operation() -> Any:
            self.llm.warm_up()
            self.stt.load()
            return self.ai_client.models()

        def finish() -> None:
            self._models_busy = False
            self.models_busy.emit(False)

        def ready(catalog: Any) -> None:
            finish()
            if isinstance(catalog, dict) and "settings" in catalog:
                self._remember_llm(catalog["settings"])
            self.model_catalog_ready.emit(catalog)
            self.llm_status.emit(f"{profile.name} · 서버 {self._llm_name} 준비 완료")
            self.stt_status.emit(f"{profile.name} · 서버 STT 준비 완료")

        def error(message: str) -> None:
            finish()
            self.llm_error.emit(f"{profile.name}: {message}")

        self.llm_status.emit(f"{profile.name}로 서버 전환 중")
        self._start_task(self._llm_pool, operation, ready, error)

    def _remember_llm(self, settings: Any) -> None:
        """상태 문구에 쓸 모델명을 서버가 알려 준 설정에서 가져온다."""
        name = settings.get("llm_model") if isinstance(settings, dict) else None
        if isinstance(name, str) and name:
            self._llm_name = name

    def _start_task(self, pool: QThreadPool, operation: Callable[[], Any],
                    on_result: Callable[[Any], None], on_error: Callable[[str], None]) -> None:
        """작업을 워커에서 실행하고, 끝날 때까지 참조를 유지한 뒤 결과나 오류를 넘긴다."""
        task = Task(operation)
        task.setAutoDelete(False)
        self._tasks.add(task)
        task_ref = weakref.ref(task)

        def result(value: Any) -> None:
            self._release_task(task_ref)
            on_result(value)

        def error(message: str) -> None:
            self._release_task(task_ref)
            on_error(message)

        task.signals.result.connect(result)
        task.signals.error.connect(error)
        pool.start(task)

    def _release_task(self, task_ref: weakref.ReferenceType[Task]) -> None:
        task = task_ref()
        if task is not None:
            self._tasks.discard(task)

    def _invalidate_llm(self, channels: tuple[str, ...] = LLM_CHANNELS) -> None:
        for channel in channels:
            self._llm_generation[channel] += 1

    def _run_llm(
        self,
        operation: Callable[[], Any],
        fallback: Callable[[], Any],
        on_success: Callable[[Any], None],
        *,
        channel: str = "suggestions",
    ) -> None:
        """LAN 호출을 워커에서 실행하고 개발자 모드에만 목업을 허용한다.

        결과는 같은 채널의 더 새로운 요청이 있으면 버린다. 뒤에 들어온
        제안 요청이 앞선 질문의 답변을 무효화하지 않도록 채널을 나눈다.
        """
        if self._models_busy:
            self.llm_error.emit("모델 전환이 끝난 뒤 다시 입력하세요.")
            return
        self._invalidate_llm(_LLM_SUPERSEDES[channel])
        request_id = (channel, self._llm_generation[channel])
        timing = self._timing or ResponseTiming()
        timing.begin(channel)

        def timed() -> Any:
            started = time.perf_counter()
            try:
                return operation()
            finally:
                timing.steps[channel] = time.perf_counter() - started
                if channel != "judge":
                    timing.load_seconds += getattr(self.llm, "load_seconds", 0.0)

        def on_result(result: Any) -> None:
            self._on_llm_result(request_id, result, on_success)
            self._report_timing(request_id, timing)

        def on_error(message: str) -> None:
            self._on_llm_error(request_id, message, fallback, on_success)
            self._report_timing(request_id, timing, failed=True)

        self.llm_status.emit(f"{self._llm_name} 처리 중")
        self._report_timing(None, timing)
        self._start_task(self._llm_pool, timed, on_result, on_error)

    def _report_timing(self, request_id: tuple[str, int] | None, timing: ResponseTiming,
                       *, failed: bool = False) -> None:
        """끝난 요청을 기록하고, 아직 화면에 보이는 입력이면 걸린 시간을 알린다."""
        if timing is not self._timing or (request_id is not None and not self._is_current(request_id)):
            return
        if request_id is not None:
            # 개발자 모드에서는 오류 대신 가짜 응답이 화면에 나온다.
            mocked = failed and self.developer_mode
            timing.mocked |= mocked
            timing.failed |= failed and not mocked
            timing.finish(request_id[0], shown=mocked or not failed)
            if not timing.pending:
                logger.info("response timing total=%.2f steps=%s load=%.2f failed=%s mocked=%s", timing.ended,
                            {name: round(value, 2) for name, value in timing.steps.items()},
                            timing.load_seconds, timing.failed, timing.mocked)
        self.timing_changed.emit(timing.describe())

    def _is_current(self, request_id: tuple[str, int]) -> bool:
        channel, generation = request_id
        return self._llm_generation[channel] == generation

    def _on_llm_result(
        self,
        request_id: tuple[str, int],
        result: Any,
        on_success: Callable[[Any], None],
    ) -> None:
        if not self._is_current(request_id):
            return
        self.llm_status.emit(f"{self._llm_name} 사용")
        self.service_problem.emit("")
        on_success(result)

    def _on_llm_error(
        self,
        request_id: tuple[str, int],
        message: str,
        fallback: Callable[[], Any],
        on_success: Callable[[Any], None],
    ) -> None:
        if not self._is_current(request_id):
            return
        self.llm_error.emit(message)
        self.service_problem.emit(describe_problem(message))
        if self.developer_mode:
            self.llm_status.emit("AI 연결 오류 → 개발자 목업")
            logger.warning("development fallback request_id=%s", request_id)
            on_success(fallback())
        else:
            self.conv.discard()
            self.suggestions_dropped.emit("AI 서버 오류 · 제어 창의 수업 탭에서 이유를 확인하세요.")
            self.state_changed.emit(self.conv.state.value)

    def set_developer_mode(self, enabled: bool) -> None:
        self.developer_mode = enabled
        if not enabled:
            self.stop_microphone_test()

    def start_microphone_test(self, source: str = "me") -> None:
        """개발자 모드에서 마이크 발화를 현재 파이프라인으로 보낸다."""
        if self.signal_monitor is not None and self.signal_monitor.is_running:
            self.mic_test_error.emit("입력 테스트를 먼저 중지하세요.")
            return
        if not self.developer_mode:
            self.mic_test_error.emit("개발자 시뮬레이션을 먼저 켜 주세요.")
            return
        if self._mic_test_task is not None:
            return
        if self._models_busy:
            self.mic_test_error.emit("모델 전환이 끝난 뒤 테스트하세요.")
            return
        if self.listener.is_running:
            self.mic_test_error.emit("실시간 듣기를 멈춘 뒤 테스트하세요.")
            return

        stop_event = threading.Event()
        task = MicTestTask(self.stt, stop_event)
        task.setAutoDelete(False)
        self._tasks.add(task)
        task_ref = weakref.ref(task)
        self._mic_test_task = task
        self._mic_test_stop = stop_event
        self._mic_test_source = source if source in {"me", "them"} else "me"

        def on_partial(text: str) -> None:
            if self._mic_test_source == "them":
                self.submit_partial("them", text)
            self.mic_test_status.emit(f"마이크 중간 전사: {text}")

        def on_finished(text: str) -> None:
            self._release_task(task_ref)
            self._mic_test_task = None
            self._mic_test_stop = None
            self.mic_test_state.emit(False)
            self.mic_test_status.emit("마이크 테스트 대기")
            if not text:
                return
            if self._mic_test_source == "them":
                self.submit_partial("them", text, final=True)
            else:
                self.submit("me", text)

        def on_error(message: str) -> None:
            self._release_task(task_ref)
            self._mic_test_task = None
            self._mic_test_stop = None
            self.mic_test_state.emit(False)
            self.mic_test_error.emit(message)

        task.signals.partial.connect(on_partial)
        task.signals.finished.connect(on_finished)
        task.signals.error.connect(on_error)
        self.mic_test_state.emit(True)
        self.mic_test_status.emit("마이크 테스트 중 · 말한 뒤 중지하세요")
        self._stt_pool.start(task)

    def stop_microphone_test(self) -> None:
        """녹음을 멈추고 마지막 전사를 처리하게 한다."""
        if self._mic_test_stop is None:
            return
        self._mic_test_stop.set()
        self.mic_test_status.emit("마지막 발화를 처리하는 중…")

    def _context_snapshot(self) -> tuple[Utterance, ...]:
        return tuple(self.conv.thread.window)

    # ── 입구: 음성이든 시뮬레이션이든 여기로 합류한다 ──────────
    def submit(
        self,
        source: str,
        text: str,
        *,
        preview_suggestions: list[Suggestion] | None = None,
    ) -> None:
        text = text.strip()
        if not text:
            return
        if preview_suggestions is None and source == "them":
            if partial_matches_final(self._partial_preview_text, text):
                preview_suggestions = list(self._partial_preview)
        self._clear_partial_preview()
        kind, lang = triage(text)
        utt = Utterance(source=source, text=text, lang=lang, kind=kind)  # type: ignore[arg-type]
        self.transcript_added.emit(utt)
        self.conv.thread.remember(utt)
        if utt.source == "them":
            self.last_counterpart = utt
            self.conv.thread.advance_turn()
            self._timing = ResponseTiming()
        self._route(utt, preview_suggestions=preview_suggestions)
        if utt.source == "them" and self._timing is not None:
            self.timing_changed.emit(self._timing.describe())
        self.state_changed.emit(self.conv.state.value)

    def submit_partial(self, source: str, text: str, *, final: bool = False) -> None:
        """Whisper 중간 전사를 받아 선택지만 미리 표시한다.

        부분 전사는 전사 목록과 대화 상태에 기록하지 않는다. 최종 전사가
        들어오면 ``submit``으로 합류해 한 번만 기록하고 선택을 활성화한다.
        """
        text = text.strip()
        if not text:
            return
        if final:
            preview = (
                list(self._partial_preview)
                if source == "them"
                and partial_matches_final(self._partial_preview_text, text)
                else None
            )
            self._clear_partial_preview()
            self.submit(source, text, preview_suggestions=preview)
            return

        if self.judge is not None:
            self._clear_partial_preview()
            return

        self._partial_revision += 1
        if source != "them":
            self._clear_partial_preview()
            return
        if text == self._partial_preview_text:
            return
        kind, lang = triage(text)
        if kind != "chat" or not is_meaningful_partial(text):
            self._clear_partial_preview()
            return

        self._partial_preview_text = text
        self._partial_preview = predict_core_suggestions(
            text, lang, penalty=self.conv.thread.penalty,
        )
        preview_utt = Utterance(source="them", text=text, lang=lang, kind="chat")
        self.partial_suggestions_ready.emit(preview_utt, self._partial_preview)

    def _clear_partial_preview(self) -> None:
        if not self._partial_preview_text and not self._partial_preview:
            return
        self._partial_revision += 1
        self._partial_preview_text = ""
        self._partial_preview = []
        self.partial_suggestions_cleared.emit()

    def _route(
        self,
        utt: Utterance,
        *,
        preview_suggestions: list[Suggestion] | None = None,
    ) -> None:
        if self.conv.expired():
            self.conv.discard()
            self.suggestions_dropped.emit("90초 경과 — 제안 만료")

        if utt.source == "me":
            self._handle_me(utt)
            return

        if self.judge is not None:
            self._run_llm(lambda: self.judge.classify(utt.text),
                          lambda: (utt.kind == "question", utt.kind == "chat"),
                          lambda flags: self._route_judged(utt, flags), channel="judge")
            return

        if utt.kind == "noise":
            return
        if utt.kind == "question":
            # 질문에는 답변만. 제안은 내지 않는다.
            self.last_question = utt
            conversation_context = self._context_snapshot()
            self._run_llm(
                lambda: self.llm.answer(utt, conversation_context=conversation_context),
                lambda: mock_engine.make_answer(
                    utt,
                    conversation_context=conversation_context,
                ),
                lambda answer: self.answer_ready.emit(utt, answer),
                channel="answer",
            )
            return

        # chat → 제안. 최종 전사에 대응하는 부분 예측이 있으면 즉시 확정한다.
        if preview_suggestions:
            self._offer_suggestions(utt, preview_suggestions)
            return

        # chat → 제안. AWAITING_REPLY였다면 이 응답이 갈래 맥락으로 들어간다.
        conversation_context = self._context_snapshot()
        avoid = avoid_intents(self.conv.thread)
        self._run_llm(
            lambda: self.llm.suggestions(
                utt, conversation_context=conversation_context, avoid=avoid,
            ),
            lambda: mock_engine.make_suggestions(utt.lang, text=utt.text),
            lambda suggestions: self._offer_suggestions(utt, suggestions),
            channel="suggestions",
        )

    def _route_judged(self, utt: Utterance, flags: tuple[bool, bool]) -> None:
        if flags[0]:
            utt.kind = "question"
        elif flags[1]:
            utt.kind = "chat"
        context = self._context_snapshot()
        if flags[0]:
            self.last_question = utt
            self._run_llm(lambda: self.llm.answer(utt, conversation_context=context),
                          lambda: mock_engine.make_answer(utt),
                          lambda answer: self.answer_ready.emit(utt, answer), channel="answer")
        if flags[1]:
            self._run_llm(lambda: self.llm.suggestions(utt, conversation_context=context,
                                                       avoid=avoid_intents(self.conv.thread)),
                          lambda: mock_engine.make_suggestions(utt.lang, text=utt.text),
                          lambda suggestions: self._offer_suggestions(utt, suggestions), channel="suggestions")

    def _offer_suggestions(self, utt: Utterance, suggestions: list[Suggestion]) -> None:
        # 어느 경로로 만들어졌든 화면에 나가기 직전에 한 번 더 감점 순서를
        # 적용한다. LLM이 회피 지시를 어겨도 여기서 막힌다.
        raw = list(suggestions or [])
        completed = complete_suggestions(raw, utt.text, utt.lang)
        logger.info(
            "suggestions offer source=%s utterance=%r raw_count=%d raw=%s "
            "completed_count=%d completed=%s",
            utt.source,
            utt.text,
            len(raw),
            [item.text for item in raw],
            len(completed),
            [item.text for item in completed],
        )
        pending = apply_penalties(completed, self.conv.thread)
        logger.info(
            "suggestions pending indices=%s labels=%s penalties=%s",
            [item.index for item in pending],
            [item.text for item in pending],
            [item.penalty for item in pending],
        )
        self.conv.offer(pending)
        self.suggestions_ready.emit(utt, self.conv.pending)
        self.state_changed.emit(self.conv.state.value)

    def _handle_me(self, utt: Utterance) -> None:
        """내 발화는 제안 매칭과 맥락 기록에만 쓴다. 답변을 만들지 않는다."""
        if self.conv.state is not State.SUGGESTED:
            return
        report = explain_match(utt.text, self.conv.pending)
        chosen = next(
            (item for item in self.conv.pending if item.index == report.chosen_index),
            None,
        )
        logger.info(
            "selection said=%r chosen=%d text=%r score=%.3f substring=%r candidates=%s",
            utt.text,
            report.chosen_index,
            report.chosen_text,
            report.score,
            first_substring_match(utt.text, chosen) if chosen else None,
            [(item.suggestion.index, item.suggestion.text, round(item.score, 3))
             for item in report.candidates],
        )
        self.selection_explained.emit(report)
        self._complete_selection(
            report.chosen_index, report.score, report.chosen_text, utt,
        )

    def _complete_selection(
        self,
        index: int,
        score: float,
        display_text: str,
        user_utterance: Utterance | None = None,
    ) -> None:
        if index == 4:
            selected = Suggestion(4, "그 외", "제안과 다른 내용")
        else:
            selected = next(
                (item for item in self.conv.pending if item.index == index),
                None,
            )
            if selected is None:
                return

        self.conv.choose(selected)
        if index != 4:
            self.suggestion_chosen.emit(selected, score)
        self.selection_resolved.emit(index, score, display_text)

        if self.developer_mode:
            if user_utterance is None:
                lang = self.last_counterpart.lang if self.last_counterpart else "ko"
                user_utterance = Utterance(
                    source="me",
                    text=display_text,
                    lang=lang,
                    kind="chat",
                )
                self.transcript_added.emit(user_utterance)
                self.conv.thread.remember(user_utterance)
            self._generate_developer_response(user_utterance)

    def _generate_developer_response(self, user_utterance: Utterance) -> None:
        context = self.last_counterpart
        if context is None:
            return
        self._timing = ResponseTiming()
        conversation_context = self._context_snapshot()
        self._run_llm(
            lambda: self.llm.reply(
                context,
                user_utterance.text,
                conversation_context=conversation_context,
            ),
            lambda: mock_engine.make_reply(context, user_utterance.text),
            lambda text: self._accept_developer_response(context, text),
            channel="reply",
        )

    def _accept_developer_response(self, context: Utterance, text: str) -> None:
        text = str(text).strip()
        if not text:
            return
        response = Utterance(
            source="them",
            text=text,
            lang=context.lang,
            kind="chat",
            developer_generated=True,
        )
        self.last_counterpart = response
        self.transcript_added.emit(response)
        self.conv.thread.remember(response)
        # 자동 상대 응답 뒤에는 모델을 한 번 더 호출하지 않고 핵심 슬롯을
        # 즉시 계산해, 시뮬레이션에서도 불필요한 대기시간을 없앤다.
        self._offer_suggestions(response, predict_core_suggestions(
            response.text, response.lang, penalty=self.conv.thread.penalty,
        ))

    # ── 클릭으로 고르기 ──────────────────────────────────────
    def pick(self, index: int) -> None:
        if self.conv.state is not State.SUGGESTED:
            return
        if index == 4:
            self._explain_click(4, "그 외")
            self._complete_selection(4, 1.0, "그 외")
            self.state_changed.emit(self.conv.state.value)
            return
        for s in self.conv.pending:
            if s.index == index:
                self._explain_click(s.index, s.text)
                self._complete_selection(s.index, 1.0, s.text)
                self.state_changed.emit(self.conv.state.value)
                return

    def _explain_click(self, index: int, text: str) -> None:
        """클릭 선택도 같은 판정 화면에 남긴다. 대조 없이 확정된 것임을 밝힌다."""
        self.selection_explained.emit(SelectionReport(
            said=f"(클릭) {text}",
            chosen_index=index,
            chosen_text=text,
            score=1.0,
            threshold=MATCH_THRESHOLD,
            candidates=tuple(
                MatchCandidate(item, 1.0 if item.index == index else 0.0)
                for item in self.conv.pending
            ),
            via="click",
        ))

    def promote_to_question(self, text: str) -> None:
        """전사 줄을 질문으로 승격 — 미탐 1클릭 복구."""
        utt = Utterance(source="them", text=text, kind="question")
        self.last_question = utt
        self.conv.thread.remember(utt)
        self._timing = ResponseTiming()
        conversation_context = self._context_snapshot()
        self._run_llm(
            lambda: self.llm.answer(utt, conversation_context=conversation_context),
            lambda: mock_engine.make_answer(
                utt,
                conversation_context=conversation_context,
            ),
            lambda answer: self.answer_ready.emit(utt, answer),
            channel="answer",
        )

    def detail(self) -> None:
        """'자세히' — 검색 기반 심화 답변."""
        question = self.last_question
        if question:
            self._timing = ResponseTiming()
            conversation_context = self._context_snapshot()
            self._run_llm(
                lambda: self.llm.answer(
                    question,
                    detailed=True,
                    conversation_context=conversation_context,
                ),
                lambda: mock_engine.make_answer(
                    question,
                    detailed=True,
                    conversation_context=conversation_context,
                ),
                lambda answer: self.answer_ready.emit(question, answer),
                channel="answer",
            )

    def reset(self) -> None:
        self._invalidate_llm()
        self._timing = None
        self.timing_changed.emit("")
        self._clear_partial_preview()
        self.conv.discard()
        self.last_question = None
        self.last_counterpart = None
        self.llm_status.emit(f"{self._llm_name} 대기")
        self.suggestions_dropped.emit("초기화")
        self.state_changed.emit(self.conv.state.value)

    # ── 실시간 듣기 ──────────────────────────────────────────
    def start_listening(self) -> None:
        if self.signal_monitor is not None and self.signal_monitor.is_running:
            self.listening_error.emit("입력 테스트를 먼저 중지하세요.")
            return
        if self.pipeline_settings is not None and not self.pipeline_ready:
            self.listening_error.emit("설정에서 모델 연결 및 준비를 먼저 완료하세요.")
            return
        if self._models_busy or self._mic_test_task is not None:
            self.listening_error.emit("모델 전환이나 마이크 테스트가 끝난 뒤 시작하세요.")
            return
        # 시작에 실패하면 리스너가 listening_error로 이유를 알린다.
        self.listener.start()

    def stop_listening(self) -> None:
        if not self.listener.stop():
            self.listening_changed.emit(False)

    def _on_live_partial(self, source: str, text: str) -> None:
        self.submit_partial(source, text)

    def _report_use(self) -> None:
        """내 말만 이어져 요청이 가지 않는 Mac도 수업 중에는 내려가지 않게 한다."""
        now = time.monotonic()
        if not self.pipeline_ready or (
                self._use_reported is not None and now - self._use_reported < USE_REPORT_SECONDS):
            return
        self._use_reported = now
        clients = [client for client in (self.ai_client, self.judge) if client is not None]

        def report() -> None:
            for client in clients:
                try:
                    client.report_use()
                except Exception as exc:
                    # 실제 요청이 실패하면 화면에 표시되므로 여기서는 기록만 한다.
                    logger.info("Use report failed: %s", exc)

        threading.Thread(target=report, daemon=True).start()

    def _on_live_final(self, source: str, text: str) -> None:
        self._report_use()
        if source == "them":
            self.submit_partial(source, text, final=True)
        else:
            self.submit(source, text)

    # ── 세션 녹음 ────────────────────────────────────────────
    def start_recording(self) -> None:
        if self.signal_monitor is not None and self.signal_monitor.is_running:
            self.recording_error.emit("입력 테스트를 먼저 중지하세요.")
            return
        self.recorder.start()

    def stop_recording(self) -> None:
        self.recorder.stop()

    def shutdown(self, *, stop_servers: bool = True) -> None:
        """Close audio and stop all configured Mac model services, recording failures."""
        if self._shutdown_complete:
            return
        self._shutdown_complete = True
        self._invalidate_llm()
        if self.signal_monitor is not None:
            self.signal_monitor.stop()
        self.stop_microphone_test()
        self.listener.stop(wait=True)
        self.recorder.stop(wait=True)
        self._llm_pool.waitForDone(3000)
        self._stt_pool.waitForDone(3000)
        from .inference.lifecycle import stop_servers as stop
        reports, errors = stop(self._shutdown_hosts if stop_servers else ())
        self.shutdown_errors.extend(errors)
        if self._shutdown_hosts and stop_servers:
            import json
            from .workspace import user_directory
            try:
                target = user_directory() / "shutdown.private.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps({"servers": reports, "errors": self.shutdown_errors},
                                             ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                logger.exception("Could not save shutdown report")
        llm_done = self._llm_pool.waitForDone(5000)
        stt_done = self._stt_pool.waitForDone(5000)
        if llm_done and stt_done and not self.listener.is_stopping and hasattr(self.stt, "unload"):
            self.stt.unload()
        self._tasks.clear()


def suggestion_label(s: Suggestion) -> str:
    return s.text
