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

    controller.transcript_added.connect(control.add_transcript)
    controller.answer_ready.connect(
        lambda utt, text: overlay.show_answer(meta(utt), utt.text, text)
    )
    def show_suggestions(utt, sugs) -> None:
        context = "" if utt.developer_generated else utt.text
        overlay.show_suggestions(meta(utt), context, sugs)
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
    control.listening_toggled.connect(
        lambda enabled: controller.start_listening()
        if enabled else controller.stop_listening()
    )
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
    parser.add_argument("--no-control", action="store_true",
                        help="컨트롤 창 없이 오버레이만 띄운다")
    parser.add_argument("--ai-url", help="AI 컴퓨터 주소, 예: http://192.168.0.10:8765")
    parser.add_argument("--ai-servers", help="앱에서 고를 AI 서버 목록 JSON (Model Lab 설정과 같은 형식)")
    parser.add_argument("--mic-device", help="내 마이크의 장치 ID 또는 정확한 이름")
    parser.add_argument("--loopback-device", help="상대 오디오 입력의 장치 ID 또는 이름 (Mac 가상 입력)")
    parser.add_argument("--list-audio-devices", action="store_true")
    args = parser.parse_args(argv)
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

    configure_logging()

    from PySide6.QtWidgets import QApplication

    from .controller import Controller
    from .ui.control import ControlWindow
    from .ui.overlay import OverlayWindow

    app = QApplication(sys.argv[:1])
    controller = Controller()
    overlay = OverlayWindow()
    control = ControlWindow()
    _wire(controller, overlay, control)
    controller.refresh_models()
    app.aboutToQuit.connect(controller.shutdown)

    screen = app.primaryScreen().availableGeometry()
    overlay.move(screen.right() - overlay.width() - 40, screen.top() + 60)
    overlay.show()
    if not args.no_control:
        control.move(screen.left() + 60, screen.top() + 60)
        control.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
