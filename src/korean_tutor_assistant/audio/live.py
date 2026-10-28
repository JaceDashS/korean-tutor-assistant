"""상대 루프백과 내 마이크를 상시 캡처해 발화 단위로 전사한다.

캡처는 장치마다 스레드 하나, 전사는 워커 하나로 직렬화한다. 상대 발화가
답변 지연을 좌우하므로 큐에서 항상 먼저 처리한다.
"""

from __future__ import annotations

import heapq
import itertools
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

import numpy as np
from PySide6.QtCore import QObject, Signal

from .segmenter import SAMPLE_RATE, UtteranceSegmenter

Source = Literal["them", "me"]
DeviceFactory = Callable[[], Any]

BLOCK_SIZE = 1_600                 # 100ms


def job_priority(source: str, final: bool) -> int:
    """작을수록 먼저 처리한다. 내 부분 전사는 쓰지 않으므로 큐에 넣지 않는다."""
    if source == "them":
        return 0 if final else 1
    return 2


@dataclass(order=True)
class TranscriptionJob:
    priority: int
    seq: int
    source: str = field(compare=False)
    audio: np.ndarray = field(compare=False, repr=False)
    final: bool = field(compare=False)
    utterance_id: int = field(compare=False)


class TranscriptionQueue:
    """상대 우선 전사 큐. 오래된 부분 전사는 새 구간이 오면 버린다."""

    def __init__(self) -> None:
        self._heap: list[TranscriptionJob] = []
        self._seq = itertools.count()
        self._cond = threading.Condition()
        self._closed = False

    def put(self, source: str, audio: np.ndarray, *, final: bool, utterance_id: int) -> bool:
        if source != "them" and not final:
            return False
        with self._cond:
            if self._closed:
                return False
            # 같은 화자의 대기 중 부분 전사는 새 구간이 대신하므로 지운다.
            self._heap = [job for job in self._heap
                          if job.final or job.source != source]
            heapq.heapify(self._heap)
            heapq.heappush(self._heap, TranscriptionJob(
                job_priority(source, final), next(self._seq), source, audio, final, utterance_id,
            ))
            self._cond.notify()
            return True

    def get(self, timeout: float | None = None) -> TranscriptionJob | None:
        with self._cond:
            if not self._heap and not self._closed:
                self._cond.wait(timeout)
            return heapq.heappop(self._heap) if self._heap else None

    def close(self) -> None:
        """더 받지 않는다. 남은 최종 구간은 처리하고 부분 전사는 버린다."""
        with self._cond:
            self._closed = True
            self._heap = [job for job in self._heap if job.final]
            heapq.heapify(self._heap)
            self._cond.notify_all()

    @property
    def closed(self) -> bool:
        with self._cond:
            return self._closed

    def __len__(self) -> int:
        with self._cond:
            return len(self._heap)


def _mono(samples: Any) -> np.ndarray:
    array = np.asarray(samples, dtype=np.float32)
    if array.ndim == 2:
        array = array.mean(axis=1)
    if array.ndim != 1:
        raise ValueError(f"오디오 샘플 차원이 올바르지 않습니다: {array.shape}")
    return array


class LiveListener(QObject):
    """두 입력을 듣고 전사 결과를 시그널로 보낸다. 시그널은 UI 스레드로 전달된다."""

    partial = Signal(str, str)     # source, text
    final = Signal(str, str)       # source, text
    error = Signal(str)
    running_changed = Signal(bool)

    def __init__(
        self,
        stt: Any,
        *,
        device_factories: dict[str, DeviceFactory] | None = None,
        blocksize: int = BLOCK_SIZE,
    ) -> None:
        super().__init__()
        self.stt = stt
        self.blocksize = blocksize
        self._device_factories = device_factories
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._queue = TranscriptionQueue()
        self._threads: list[threading.Thread] = []
        self._worker: threading.Thread | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def is_stopping(self) -> bool:
        """Whether stopped capture or transcription threads still need to release their engines."""
        return not self.is_running and any(thread.is_alive() for thread in
            [*self._threads, *([self._worker] if self._worker is not None else [])])

    def start(self) -> bool:
        if self.is_stopping:
            self.error.emit("이전 듣기를 정리하는 중입니다. 잠시 후 다시 시작하세요.")
            return False
        with self._lock:
            if self._running:
                return False
            try:
                factories = self._device_factories or _default_device_factories()
            except Exception as exc:
                self.error.emit(f"실시간 듣기 장치를 준비하지 못했습니다: {exc}")
                return False
            self._stop_event = threading.Event()
            self._queue = TranscriptionQueue()
            self._threads = [
                threading.Thread(target=self._capture, args=(source, factories[source]),
                                 name=f"listen-{source}", daemon=True)
                for source in ("them", "me")
            ]
            self._worker = threading.Thread(target=self._transcribe_loop,
                                            name="listen-stt", daemon=True)
            self._running = True
            for thread in (*self._threads, self._worker):
                thread.start()
        self.running_changed.emit(True)
        return True

    def stop(self, *, wait: bool = False) -> bool:
        with self._lock:
            if not self._running:
                return False
            self._running = False
            self._stop_event.set()
            threads = list(self._threads)
            worker = self._worker
            queue = self._queue
        if wait:
            for thread in threads:
                thread.join(timeout=3.0)
            queue.close()
            if worker is not None:
                worker.join(timeout=10.0)
        else:
            threading.Thread(target=self._close_after, args=(threads, queue), daemon=True).start()
        self.running_changed.emit(False)
        return True

    @staticmethod
    def _close_after(threads: list[threading.Thread], queue: TranscriptionQueue) -> None:
        for thread in threads:
            thread.join(timeout=3.0)
        queue.close()

    def _capture(self, source: str, factory: DeviceFactory) -> None:
        queue = self._queue
        segmenter = UtteranceSegmenter(partials=source == "them")
        try:
            from .devices import audio_thread
            with audio_thread():
                device = factory()
                channels = max(1, int(getattr(device, "channels", 1)))
                with device.recorder(samplerate=SAMPLE_RATE, channels=channels,
                                     blocksize=self.blocksize) as recorder:
                    while not self._stop_event.is_set():
                        samples = _mono(recorder.record(numframes=self.blocksize))
                        for segment in segmenter.feed(samples):
                            queue.put(source, segment.audio, final=segment.final,
                                      utterance_id=segment.utterance_id)
        except Exception as exc:
            if not self._stop_event.is_set():
                self.error.emit(f"{source} 실시간 듣기 실패: {type(exc).__name__}: {exc}")
        finally:
            for segment in segmenter.flush():
                queue.put(source, segment.audio, final=True, utterance_id=segment.utterance_id)

    def _transcribe_loop(self) -> None:
        queue = self._queue
        while True:
            job = queue.get(timeout=0.2)
            if job is None:
                if queue.closed:
                    return
                continue
            try:
                text, _info = self.stt.transcribe(job.audio)
            except Exception as exc:
                self.error.emit(f"실시간 전사 실패: {type(exc).__name__}: {exc}")
                continue
            text = str(text).strip()
            if not text:
                continue
            (self.final if job.final else self.partial).emit(job.source, text)


def _default_device_factories() -> dict[str, DeviceFactory]:
    from .devices import counterpart, microphone

    loopback = counterpart()
    mic = microphone()
    return {"them": lambda: loopback, "me": lambda: mic}
