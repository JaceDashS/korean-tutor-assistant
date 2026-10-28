"""Transient audio level metering without recording, transcription or network access."""
from __future__ import annotations

import threading
import logging
import numpy as np
from PySide6.QtCore import QObject, Signal


def signal_levels(samples) -> tuple[float, float]:
    """Return RMS dBFS and absolute peak across channels without cancelling stereo signals."""
    array = np.nan_to_num(np.asarray(samples, dtype=np.float32))
    if not array.size:
        return -90.0, 0.0
    rms = float(np.sqrt(np.mean(np.square(np.clip(array, -1, 1)))))
    return max(-90.0, 20 * float(np.log10(max(rms, 1e-9)))), float(np.max(np.abs(array)))


class SignalMonitor(QObject):
    """Capture one selected input at a time, emit levels, and discard each block immediately."""
    level = Signal(float, float)
    error = Signal(str)
    running = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        """Whether the capture thread still owns the selected device."""
        return self._thread is not None and self._thread.is_alive()

    def start(self, source: str) -> None:
        """Open the current mic or counterpart device without touching inference engines."""
        if self.is_running:
            return
        if source not in {"me", "them"}:
            raise ValueError("unknown audio source")
        self._stop.clear()
        self._thread = threading.Thread(target=self._capture, args=(source,), daemon=True)
        self._thread.start()

    def _capture(self, source: str) -> None:
        try:
            from .devices import microphone, counterpart, audio_thread
            with audio_thread():
                device = microphone() if source == "me" else counterpart()
                with device.recorder(samplerate=48000, channels=max(1, int(device.channels)), blocksize=2400) as recorder:
                    self.running.emit(True)
                    while not self._stop.is_set():
                        samples = recorder.record(numframes=2400)
                        self.level.emit(*signal_levels(samples))
        except Exception as exc:
            logging.getLogger(__name__).exception("audio signal device failure")
            self.error.emit(f"입력 장치 확인 실패: {type(exc).__name__}: {exc}")
        finally:
            self.running.emit(False)

    def stop(self) -> None:
        """Request capture stop and wait briefly for device release."""
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)
