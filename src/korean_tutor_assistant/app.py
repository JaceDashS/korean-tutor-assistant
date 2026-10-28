"""진입점 — 반투명 오버레이 + 컨트롤 창을 띄우고 컨트롤러에 배선한다."""

from __future__ import annotations

import argparse
import os
import sys

from PySide6.QtCore import Qt


def _wire(controller, overlay, control) -> None:
    """컨트롤러 ↔ 두 창. UI는 시그널만 주고받고 로직을 갖지 않는다."""

    def meta(utt) -> str:
        badge = {"question": "질문", "chat": "대화", "noise": "노이즈"}[utt.kind]
        return f"상대 · {utt.lang} · {badge}"

    controller.signal_monitor = control.setup.monitor
    controller.transcript_added.connect(control.add_transcript)
    answer_cache = {"utterance": None, "text": ""}
    def show_answer(utt, text):
        answer_cache.update(utterance=utt, text=text)
        overlay.show_answer(meta(utt), utt.text, text)
    controller.answer_ready.connect(show_answer)
    def show_suggestions(utt, sugs) -> None:
        context = "" if utt.developer_generated else utt.text
        overlay.show_suggestions(meta(utt), context, sugs,
                                 answer_text=answer_cache["text"] if answer_cache["utterance"] is utt else "")
        control.set_suggestions(sugs)
        control.show_offered(sugs)

    controller.suggestions_ready.connect(show_suggestions)
    controller.partial_suggestions_ready.connect(
        lambda utt, sugs: (
            overlay.show_suggestions(meta(utt), utt.text, sugs, preview=True),
            control.set_suggestions(sugs, active=False),
        )
    )
    controller.partial_suggestions_cleared.connect(
        lambda: (
            control.set_suggestions([]),
            overlay.show_note("상대 발화의 의미를 확인하는 중입니다."),
        )
    )
    controller.selection_resolved.connect(
        lambda index, score, text: (overlay.show_waiting(text, score, index),
                                    control.mark_suggestions_resolved())
    )
    controller.selection_explained.connect(control.show_selection_report)
    controller.suggestions_dropped.connect(
        lambda note: (overlay.show_note(note), control.set_suggestions([]))
    )
    controller.state_changed.connect(
        lambda st: control.set_state(st, len(controller.conv.pending),
                                     len(controller.conv.thread.chosen))
    )

    control.submitted.connect(controller.submit)
    control.partial_submitted.connect(controller.submit_partial)
    control.mic_test_requested.connect(controller.start_microphone_test)
    control.mic_test_stop_requested.connect(controller.stop_microphone_test)
    control.promote_requested.connect(controller.promote_to_question)
    control.detail_requested.connect(controller.detail)
    control.reset_requested.connect(
        lambda: (controller.reset(), control.reset_simulation(), overlay.show_idle())
    )
    control.developer_mode_toggled.connect(controller.set_developer_mode)
    control.overlay_visible.connect(overlay.setVisible)
    control.overlay_opacity.connect(overlay.setWindowOpacity)
    control.recording_toggled.connect(
        lambda enabled: controller.start_recording()
        if enabled else controller.stop_recording()
    )
    def listen(enabled):
        if enabled and control.setup.monitor.is_running:
            control.set_listening_error("입력 테스트를 중지한 뒤 수업을 시작하세요.")
            return
        if enabled:
            settings = controller.pipeline_settings
            if settings:
                os.environ["KTA_MIC_DEVICE"] = settings.mic_device
                os.environ["KTA_LOOPBACK_DEVICE"] = settings.loopback_device
            controller.start_listening()
        else:
            controller.stop_listening()
    control.listening_toggled.connect(listen)
    controller.listening_changed.connect(control.set_listening)
    controller.listening_error.connect(control.set_listening_error)
    controller.recording_started.connect(control.set_recording_started)
    controller.recording_finished.connect(control.set_recording_finished)
    controller.recording_error.connect(control.set_recording_error)
    controller.llm_status.connect(control.set_llm_status)
    controller.llm_error.connect(control.set_llm_error)
    controller.stt_status.connect(control.set_stt_status)
    controller.stt_error.connect(control.set_stt_error)
    controller.model_catalog_ready.connect(control.set_model_catalog)
    controller.model_settings_ready.connect(control.set_model_settings)
    controller.models_error.connect(control.set_models_error)
    controller.models_busy.connect(control.set_models_busy)
    control.models_refresh_requested.connect(controller.refresh_models)
    control.models_apply_requested.connect(controller.apply_models)
    control.set_servers([profile.name for profile in controller.servers], controller.server_name)
    control.server_selected.connect(controller.select_server)
    controller.server_changed.connect(control.set_server)
    def apply(settings):
        try:
            if control.setup.monitor.is_running:
                raise ValueError("입력 테스트를 먼저 중지하세요.")
            controller.configure_pipeline(settings)
            settings.save()
            control.setup.set_settings(settings)
            controller.prepare_pipeline()
        except Exception as exc:
            control.setup.connection_status.setText(f"설정을 적용하지 못했습니다: {exc}")
    control.setup.apply_requested.connect(apply)
    controller.pipeline_status.connect(control.setup.show_status)
    controller.models_busy.connect(control.setup.set_busy)
    def capture_lock(*_args):
        control.setup.set_locked(controller.listener.is_running or controller.recorder.is_recording
                                 or controller._mic_test_task is not None)
    controller.listening_changed.connect(capture_lock)
    controller.recording_started.connect(capture_lock)
    controller.recording_finished.connect(capture_lock)
    controller.recording_error.connect(capture_lock)
    controller.mic_test_state.connect(capture_lock)
    controller.mic_test_state.connect(control.set_mic_test_state)
    controller.mic_test_status.connect(control.set_mic_test_status)
    controller.mic_test_error.connect(control.set_mic_test_error)
    control.overlay_on_top.connect(
        lambda on: (overlay.setWindowFlag(Qt.WindowStaysOnTopHint, on), overlay.show())
    )

    overlay.picked.connect(controller.pick)
    overlay.detail_requested.connect(controller.detail)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="korean-tutor-assistant")
    parser.add_argument("--smoke-test", metavar="REPORT", help="연결 없이 UI를 열고 진단 JSON과 화면을 저장한 뒤 종료")
    parser.add_argument("--smoke-audio", metavar="WAV", help="진단 실행에서만 로컬 STT로 공개 테스트 WAV를 전사")
    parser.add_argument("--no-control", action="store_true",
                        help="컨트롤 창 없이 오버레이만 띄운다")
    parser.add_argument("--ai-url", help="AI 컴퓨터 주소, 예: http://192.168.0.10:8765")
    parser.add_argument("--ai-servers", help="앱에서 고를 AI 서버 목록 JSON (Model Lab 설정과 같은 형식)")
    parser.add_argument("--mic-device", help="내 마이크의 장치 ID 또는 정확한 이름")
    parser.add_argument("--loopback-device", help="상대 오디오 입력의 장치 ID 또는 이름 (Mac 가상 입력)")
    parser.add_argument("--list-audio-devices", action="store_true")
    args = parser.parse_args(argv)
    if args.smoke_audio and not args.smoke_test:
        parser.error("--smoke-audio requires --smoke-test")
    if args.mic_device:
        os.environ["KTA_MIC_DEVICE"] = args.mic_device
    if args.loopback_device:
        os.environ["KTA_LOOPBACK_DEVICE"] = args.loopback_device
    if args.list_audio_devices:
        import json
        from .audio.devices import list_inputs
        print(json.dumps(list_inputs(), ensure_ascii=False, indent=2))
        return 0
    if args.ai_url:
        os.environ["KTA_AI_URL"] = args.ai_url
    if args.ai_servers:
        os.environ["KTA_AI_SERVERS"] = args.ai_servers

    from .logging_setup import configure_logging

    from .workspace import PipelineSettings, user_directory
    configure_logging(user_directory() / "logs" / "app.log")

    from PySide6.QtWidgets import QApplication

    from .controller import Controller
    from .ui.control import ControlWindow
    from .ui.overlay import OverlayWindow

    app = QApplication(sys.argv[:1])
    from PySide6.QtGui import QPalette, QColor
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in ((QPalette.Window, "#f4f7fb"), (QPalette.WindowText, "#243247"),
                        (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, "#edf2f9"),
                        (QPalette.Text, "#243247"), (QPalette.Button, "#f5f8fc"),
                        (QPalette.ButtonText, "#243247"), (QPalette.Highlight, "#245dcc"),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#ffffff"),
                        (QPalette.ToolTipText, "#243247")):
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor("#8792a4"))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#8792a4"))
    app.setPalette(palette)
    from PySide6.QtGui import QPalette, QColor
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in ((QPalette.Window, "#f4f7fb"), (QPalette.WindowText, "#243247"),
                        (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, "#edf2f9"),
                        (QPalette.Text, "#243247"), (QPalette.Button, "#f5f8fc"),
                        (QPalette.ButtonText, "#243247"), (QPalette.Highlight, "#245dcc"),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#ffffff"),
                        (QPalette.ToolTipText, "#243247")):
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor("#8792a4"))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#8792a4"))
    app.setPalette(palette)
    settings = PipelineSettings.load()
    controller = Controller(autostart=False)
    controller.configure_pipeline(settings)
    controller.recorder.output_root = user_directory() / "recordings"
    overlay = OverlayWindow()
    control = ControlWindow(settings)
    _wire(controller, overlay, control)
    app.aboutToQuit.connect(control.setup.monitor.stop)
    app.aboutToQuit.connect(controller.shutdown)

    screen = app.primaryScreen().availableGeometry()
    overlay.move(screen.right() - overlay.width() - 40, screen.top() + 60)
    overlay.show()
    if not args.no_control:
        control.move(screen.left() + 60, screen.top() + 60)
        control.show()
    if args.smoke_test:
        from PySide6.QtCore import QTimer
        def report():
            import json
            from pathlib import Path
            from .knowledge.retriever import _knowledge_root
            path = Path(args.smoke_test).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            screenshot = path.with_suffix(".png")
            control.grab().save(str(screenshot))
            result = {"frozen": bool(getattr(sys, "frozen", False)),
                "tabs": control.tabs.count(), "visible": control.isVisible(),
                "knowledge_bundled": (_knowledge_root() / "pronunciation_rules.json").exists(),
                "devices": control.setup.devices["me"].count() - 1,
                "stt_loaded": getattr(controller.stt, "_model", None) is not None,
                "screenshot": str(screenshot)}
            if args.smoke_audio:
                try:
                    if settings.stt.url != "local":
                        raise ValueError("STT diagnostic requires local STT")
                    text, info = controller.stt.transcribe(str(Path(args.smoke_audio).resolve()))
                    result["stt_test"] = {"text": text, "language": info.language,
                        "device": controller.stt.device, "compute_type": controller.stt.compute_type}
                except Exception as exc:
                    result["stt_test"] = {"error": f"{type(exc).__name__}: {exc}"}
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            app.quit()
        QTimer.singleShot(1800, report)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
