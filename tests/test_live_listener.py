from __future__ import annotations

import threading
import time
import unittest

import numpy as np
from PySide6.QtCore import QCoreApplication

from src.korean_tutor_assistant.audio.live import LiveListener, TranscriptionQueue
from src.korean_tutor_assistant.audio.segmenter import SAMPLE_RATE
from src.korean_tutor_assistant.audio.signal_test import SignalMonitor, signal_levels
from unittest.mock import patch, Mock


def _clip(voice_sec: float, *, tail_sec: float = 1.5) -> np.ndarray:
    rng = np.random.default_rng(0)
    t = np.arange(int(voice_sec * SAMPLE_RATE)) / SAMPLE_RATE
    voice = (np.sin(2 * np.pi * 220 * t) * 0.1).astype(np.float32)
    lead = (rng.standard_normal(SAMPLE_RATE) * 0.001).astype(np.float32)
    tail = np.zeros(int(tail_sec * SAMPLE_RATE), dtype=np.float32)
    return np.concatenate((lead, voice, tail))


class SignalMonitorTests(unittest.TestCase):
    def test_stereo_signal_does_not_cancel_and_silence_has_floor(self):
        stereo = np.array([[.1, -.1], [.1, -.1]], dtype=np.float32)
        db, peak = signal_levels(stereo)
        self.assertAlmostEqual(db, -20, places=4)
        self.assertAlmostEqual(peak, .1, places=5)
        self.assertEqual(signal_levels(np.zeros((20, 2)))[0], -90)

    def test_signal_monitor_has_no_transcription_or_network_calls(self):
        application = QCoreApplication.instance() or QCoreApplication([])
        monitor = SignalMonitor()
        observed = []
        monitor.level.connect(lambda db, peak: observed.append(peak))
        device = _Device(np.full(16000, .2, dtype=np.float32))
        with patch("src.korean_tutor_assistant.audio.devices.microphone", return_value=device), \
             patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("network")), \
             patch("src.korean_tutor_assistant.stt.faster_whisper_engine.FasterWhisperEngine.transcribe", side_effect=AssertionError("transcription")):
            monitor.start("me")
            deadline = time.monotonic() + 1
            while not observed and time.monotonic() < deadline:
                application.processEvents()
                time.sleep(.005)
            monitor.stop()
            application.processEvents()
        self.assertFalse(monitor.is_running)
        self.assertTrue(observed)


class _Recorder:
    def __init__(self, audio: np.ndarray) -> None:
        self.audio = audio
        self.position = 0

    def __enter__(self) -> "_Recorder":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def record(self, numframes: int) -> np.ndarray:
        time.sleep(0.001)
        chunk = self.audio[self.position:self.position + numframes]
        self.position += numframes
        if chunk.size < numframes:
            chunk = np.concatenate((chunk, np.zeros(numframes - chunk.size, dtype=np.float32)))
        return chunk.reshape(-1, 1)


class _Device:
    channels = 1

    def __init__(self, audio: np.ndarray) -> None:
        self.audio = audio

    def recorder(self, **_kwargs: object) -> _Recorder:
        return _Recorder(self.audio)


class _FakeStt:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def transcribe(self, audio: np.ndarray, language: str | None = None):
        self.calls.append(audio.size)
        return f"{audio.size / SAMPLE_RATE:.1f}초", None


class TranscriptionQueueTests(unittest.TestCase):
    def test_counterpart_comes_before_me(self) -> None:
        queue = TranscriptionQueue()
        audio = np.zeros(10, dtype=np.float32)
        queue.put("me", audio, final=True, utterance_id=1)
        queue.put("them", audio, final=False, utterance_id=1)

        order = [(job.source, job.final) for job in iter(lambda: queue.get(0), None)]

        self.assertEqual(order, [("them", False), ("me", True)])

    def test_final_replaces_pending_partial_of_same_source(self) -> None:
        queue = TranscriptionQueue()
        audio = np.zeros(10, dtype=np.float32)
        queue.put("me", audio, final=True, utterance_id=1)
        queue.put("them", audio, final=False, utterance_id=1)
        queue.put("them", audio, final=True, utterance_id=1)

        order = [(job.source, job.final) for job in iter(lambda: queue.get(0), None)]

        self.assertEqual(order, [("them", True), ("me", True)])

    def test_newer_partial_replaces_older_partial(self) -> None:
        queue = TranscriptionQueue()
        queue.put("them", np.zeros(1, dtype=np.float32), final=False, utterance_id=1)
        queue.put("them", np.zeros(2, dtype=np.float32), final=False, utterance_id=1)

        self.assertEqual(len(queue), 1)
        self.assertEqual(queue.get(0).audio.size, 2)

    def test_my_partials_are_not_queued(self) -> None:
        queue = TranscriptionQueue()

        self.assertFalse(queue.put("me", np.zeros(1), final=False, utterance_id=1))
        self.assertEqual(len(queue), 0)

    def test_close_keeps_finals_and_drops_partials(self) -> None:
        queue = TranscriptionQueue()
        queue.put("them", np.zeros(1), final=False, utterance_id=2)
        queue.put("me", np.zeros(1), final=True, utterance_id=1)
        queue.close()

        self.assertEqual(len(queue), 1)
        self.assertFalse(queue.put("them", np.zeros(1), final=True, utterance_id=3))


class LiveListenerTests(unittest.TestCase):
    def test_cannot_restart_while_previous_transcription_is_finishing(self):
        listener = LiveListener(_FakeStt())
        listener._worker = Mock()
        listener._worker.is_alive.return_value = True
        errors = []
        listener.error.connect(errors.append)
        self.assertTrue(listener.is_stopping)
        self.assertFalse(listener.start())
        self.assertTrue(errors)
        listener._worker.is_alive.return_value = False
        self.assertFalse(listener.is_stopping)

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_both_sources_are_transcribed(self) -> None:
        stt = _FakeStt()
        listener = LiveListener(stt, device_factories={
            "them": lambda: _Device(_clip(2.0)),
            "me": lambda: _Device(_clip(1.0)),
        })
        lock = threading.Lock()
        finals: list[tuple[str, str]] = []
        partials: list[str] = []

        def on_final(source: str, text: str) -> None:
            with lock:
                finals.append((source, text))

        def on_partial(source: str, _text: str) -> None:
            with lock:
                partials.append(source)

        listener.final.connect(on_final)
        listener.partial.connect(on_partial)
        listener.start()
        deadline = time.time() + 5.0
        while time.time() < deadline:
            self.app.processEvents()
            with lock:
                if len(finals) >= 2:
                    break
            time.sleep(0.01)
        listener.stop(wait=True)
        self.app.processEvents()

        self.assertEqual(sorted(source for source, _ in finals), ["me", "them"])
        self.assertTrue(set(partials) <= {"them"})
        self.assertFalse(listener.is_running)

    def test_device_failure_reports_error(self) -> None:
        def broken():
            raise RuntimeError("장치 없음")

        listener = LiveListener(_FakeStt(), device_factories={
            "them": broken, "me": lambda: _Device(np.zeros(1, dtype=np.float32)),
        })
        errors: list[str] = []
        listener.error.connect(errors.append)
        listener.start()
        deadline = time.time() + 2.0
        while time.time() < deadline and not errors:
            self.app.processEvents()
            time.sleep(0.01)
        listener.stop(wait=True)

        self.assertTrue(any("them" in message for message in errors))


if __name__ == "__main__":
    unittest.main()
