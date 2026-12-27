from __future__ import annotations

import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

import numpy as np

from src.korean_tutor_assistant.audio.recorder import (
    SessionRecorder,
    _float_to_pcm16,
)


class _FakeStream:
    def __init__(self, recorded: threading.Event) -> None:
        self.recorded = recorded

    def __enter__(self) -> _FakeStream:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def record(self, numframes: int) -> np.ndarray:
        time.sleep(0.001)
        self.recorded.set()
        return np.zeros((numframes, 1), dtype=np.float32)


class _FakeDevice:
    channels = 1

    def __init__(self) -> None:
        self.recorded = threading.Event()

    def recorder(self, **kwargs: object) -> _FakeStream:
        return _FakeStream(self.recorded)


class RecorderTests(unittest.TestCase):
    def test_float_samples_are_clipped_to_pcm16(self) -> None:
        pcm, frames = _float_to_pcm16(
            np.array([[-2.0], [-0.5], [0.5], [2.0]], dtype=np.float32),
            1,
        )

        self.assertEqual(frames, 4)
        self.assertEqual(np.frombuffer(pcm, dtype="<i2").tolist(), [-32767, -16383, 16383, 32767])

    def test_session_writes_both_tracks_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            devices = {"them": _FakeDevice(), "me": _FakeDevice()}
            device_factories = {name: lambda device=device: device for name, device in devices.items()}
            recorder = SessionRecorder(
                Path(directory),
                device_factories=device_factories,
                samplerate=8_000,
                blocksize=8,
            )

            self.assertTrue(recorder.start())
            # 첫 실행은 오디오 라이브러리를 불러오느라 늦게 시작하므로 실제 녹음을 기다린다.
            for device in devices.values():
                self.assertTrue(device.recorded.wait(5))
            self.assertTrue(recorder.stop(wait=True))
            self.assertFalse(recorder.is_recording)

            session_dir = next(Path(directory).iterdir())
            for name in ("them.wav", "me.wav", "manifest.json"):
                self.assertTrue((session_dir / name).exists())
            with wave.open(str(session_dir / "them.wav"), "rb") as audio:
                self.assertEqual(audio.getframerate(), 8_000)
                self.assertEqual(audio.getnchannels(), 1)
                self.assertGreater(audio.getnframes(), 0)


if __name__ == "__main__":
    unittest.main()
