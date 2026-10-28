"""상대 루프백과 내 마이크를 세션별 WAV 파일로 저장한다."""

from __future__ import annotations

import json
import threading
import wave
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Literal

import numpy as np
from PySide6.QtCore import QObject, Signal

Source = Literal["them", "me"]
DeviceFactory = Callable[[], Any]

SAMPLE_RATE = 48_000
BLOCK_SIZE = 2_048


@dataclass(frozen=True)
class RecordingSummary:
    """종료된 녹음 세션의 파일과 오류 정보."""

    directory: Path
    tracks: dict[str, Path]
    frames: dict[str, int]
    errors: tuple[str, ...]
    started_at: datetime
    stopped_at: datetime


def _float_to_pcm16(samples: Any, channels: int) -> tuple[bytes, int]:
    """soundcard의 부동소수점 샘플을 WAV용 PCM16으로 변환한다."""
    array = np.asarray(samples, dtype=np.float32)
    if array.size == 0:
        return b"", 0
    if array.ndim == 1:
        array = array.reshape(-1, 1)
    if array.ndim != 2:
        raise ValueError(f"오디오 샘플 차원이 올바르지 않습니다: {array.shape}")

    channels = max(1, channels)
    if array.shape[1] != channels:
        if array.shape[1] == 1:
            array = np.repeat(array, channels, axis=1)
        else:
            array = array[:, :channels]
            if array.shape[1] < channels:
                array = np.pad(array, ((0, 0), (0, channels - array.shape[1])))

    array = np.nan_to_num(array, nan=0.0, posinf=1.0, neginf=-1.0)
    pcm = (np.clip(array, -1.0, 1.0) * 32767.0).astype("<i2")
    return pcm.tobytes(), int(pcm.shape[0])


class SessionRecorder(QObject):
    """두 입력 장치를 별도 작업 스레드에서 녹음하는 세션 관리자."""

    started = Signal(str)          # 세션 디렉터리
    finished = Signal(object)      # RecordingSummary
    error = Signal(str)

    def __init__(
        self,
        output_root: str | Path = "recordings",
        *,
        device_factories: dict[Source, DeviceFactory] | None = None,
        samplerate: int = SAMPLE_RATE,
        blocksize: int = BLOCK_SIZE,
    ) -> None:
        super().__init__()
        self.output_root = Path(output_root)
        self.samplerate = samplerate
        self.blocksize = blocksize
        self._device_factories = device_factories
        self._lock = threading.Lock()
        self._recording = False
        self._stop_event = threading.Event()
        self._threads: list[threading.Thread] = []
        self._stop_thread: threading.Thread | None = None
        self._session_dir: Path | None = None
        self._track_paths: dict[str, Path] = {}
        self._frames: dict[str, int] = {"them": 0, "me": 0}
        self._errors: list[str] = []
        self._started_at: datetime | None = None

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def start(self, output_root: str | Path | None = None) -> bool:
        """새 세션을 시작하고 두 입력 장치의 녹음 스레드를 실행한다."""
        with self._lock:
            if self._recording:
                self.error.emit("이미 녹음 중입니다.")
                return False

            try:
                factories = self._device_factories or _default_device_factories()
                root = Path(output_root) if output_root is not None else self.output_root
                root.mkdir(parents=True, exist_ok=True)
                started_at = datetime.now()
                session_dir = root / f"session-{started_at:%Y%m%d-%H%M%S-%f}"
                session_dir.mkdir()
            except Exception as exc:
                self.error.emit(f"녹음 장치를 준비하지 못했습니다: {exc}")
                return False

            self._device_factories = factories
            self._stop_event = threading.Event()
            self._threads = []
            self._stop_thread = None
            self._session_dir = session_dir
            self._track_paths = {
                "them": session_dir / "them.wav",
                "me": session_dir / "me.wav",
            }
            self._frames = {"them": 0, "me": 0}
            self._errors = []
            self._started_at = started_at
            self._recording = True

            for source in ("them", "me"):
                thread = threading.Thread(
                    target=self._capture_source,
                    args=(source, factories[source], self._track_paths[source]),
                    name=f"record-{source}",
                    daemon=True,
                )
                self._threads.append(thread)
                thread.start()

        self.started.emit(str(session_dir))
        return True

    def stop(self, *, wait: bool = False) -> bool:
        """녹음을 중지하고 파일 헤더를 마무리한다."""
        with self._lock:
            if not self._recording:
                return False
            self._stop_event.set()
            if self._stop_thread is None or not self._stop_thread.is_alive():
                self._stop_thread = threading.Thread(
                    target=self._finish_stop,
                    name="record-stop",
                    daemon=True,
                )
                stop_thread = self._stop_thread
                stop_thread.start()
            else:
                stop_thread = self._stop_thread

        if wait and stop_thread is not None:
            stop_thread.join(timeout=5.0)
        return True

    def _capture_source(
        self,
        source: Source,
        factory: DeviceFactory,
        path: Path,
    ) -> None:
        try:
            from .devices import audio_thread
            with audio_thread():
                device = factory()
                channels = max(1, int(getattr(device, "channels", 1)))
                with device.recorder(
                    samplerate=self.samplerate,
                    channels=channels,
                    blocksize=self.blocksize,
                ) as recorder, wave.open(str(path), "wb") as output:
                    output.setnchannels(channels)
                    output.setsampwidth(2)
                    output.setframerate(self.samplerate)

                    while not self._stop_event.is_set():
                        samples = recorder.record(numframes=self.blocksize)
                        pcm, frames = _float_to_pcm16(samples, channels)
                        if pcm:
                            output.writeframes(pcm)
                            with self._lock:
                                self._frames[source] += frames
        except Exception as exc:
            if not self._stop_event.is_set():
                message = f"{source} 녹음 실패: {type(exc).__name__}: {exc}"
                with self._lock:
                    self._errors.append(message)
                self.error.emit(message)

    def _finish_stop(self) -> None:
        for thread in self._threads:
            thread.join(timeout=5.0)

        with self._lock:
            if self._session_dir is None or self._started_at is None:
                self._recording = False
                return
            summary = RecordingSummary(
                directory=self._session_dir,
                tracks=dict(self._track_paths),
                frames=dict(self._frames),
                errors=tuple(self._errors),
                started_at=self._started_at,
                stopped_at=datetime.now(),
            )
            self._recording = False

        self._write_manifest(summary)
        self.finished.emit(summary)

    def _write_manifest(self, summary: RecordingSummary) -> None:
        manifest = {
            "started_at": summary.started_at.isoformat(timespec="milliseconds"),
            "stopped_at": summary.stopped_at.isoformat(timespec="milliseconds"),
            "samplerate": self.samplerate,
            "tracks": {name: path.name for name, path in summary.tracks.items()},
            "frames": summary.frames,
            "errors": summary.errors,
        }
        try:
            (summary.directory / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            self.error.emit(f"녹음 메타데이터 저장 실패: {exc}")


def _default_device_factories() -> dict[Source, DeviceFactory]:
    """운영체제에 맞는 상대 입력과 내 마이크를 선택한다."""
    from .devices import counterpart, microphone

    loopback = counterpart()
    mic = microphone()
    return {"them": lambda: loopback, "me": lambda: mic}
