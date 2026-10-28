"""개발자 모드에서 기본 마이크를 한 발화로 전사하는 작업."""

from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np
from PySide6.QtCore import QObject, QRunnable, Signal


SAMPLE_RATE = 16_000
BLOCK_SIZE = 2_048
PARTIAL_INTERVAL_SEC = 0.8
MIN_PARTIAL_FRAMES = 8_000
MAX_TEST_DURATION_SEC = 30.0


class MicTestSignals(QObject):
    partial = Signal(str)
    finished = Signal(str)
    error = Signal(str)


class MicTestTask(QRunnable):
    """마이크를 녹음하면서 중간 전사와 최종 전사를 순서대로 보낸다."""

    def __init__(self, stt: Any, stop_event: threading.Event) -> None:
        super().__init__()
        self.stt = stt
        self.stop_event = stop_event
        self.signals = MicTestSignals()

    @staticmethod
    def _mono(samples: Any) -> np.ndarray:
        array = np.asarray(samples, dtype=np.float32)
        if array.ndim == 2:
            array = array.mean(axis=1)
        if array.ndim != 1:
            raise ValueError(f"마이크 샘플 차원이 올바르지 않습니다: {array.shape}")
        return array

    def _transcribe(self, chunks: list[np.ndarray]) -> str:
        if not chunks:
            return ""
        audio = np.concatenate(chunks)
        text, _info = self.stt.transcribe(audio)
        return str(text).strip()

    def run(self) -> None:
        try:
            from .devices import microphone as select_microphone

            from .devices import audio_thread
            with audio_thread():
                microphone = select_microphone()

                chunks: list[np.ndarray] = []
                started_at = time.monotonic()
                last_partial_at = started_at
                total_frames = 0
                with microphone.recorder(
                    samplerate=SAMPLE_RATE,
                    channels=max(1, int(getattr(microphone, "channels", 1))),
                    blocksize=BLOCK_SIZE,
                ) as recorder:
                    while (
                        not self.stop_event.is_set()
                        and time.monotonic() - started_at < MAX_TEST_DURATION_SEC
                    ):
                        samples = self._mono(recorder.record(numframes=BLOCK_SIZE))
                        if samples.size == 0:
                            continue
                        chunks.append(samples)
                        total_frames += int(samples.size)
                        now = time.monotonic()
                        if (
                            total_frames >= MIN_PARTIAL_FRAMES
                            and now - last_partial_at >= PARTIAL_INTERVAL_SEC
                        ):
                            text = self._transcribe(chunks)
                            if text:
                                self.signals.partial.emit(text)
                            last_partial_at = now

            self.signals.finished.emit(self._transcribe(chunks))
        except Exception as exc:
            self.signals.error.emit(f"마이크 테스트 실패: {type(exc).__name__}: {exc}")
