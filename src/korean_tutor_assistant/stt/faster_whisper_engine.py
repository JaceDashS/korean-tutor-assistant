"""faster-whisper large-v3-turbo 래퍼."""

from __future__ import annotations

from typing import Any

from ..config import DEFAULT_STT_MODEL
from ..inference.settings import resolve_stt_runtime


class FasterWhisperEngine:
    def __init__(self, model_name: str = DEFAULT_STT_MODEL,
                 device: str = "auto", compute_type: str = "auto") -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model: Any | None = None

    def load(self) -> "FasterWhisperEngine":
        if self._model is not None:
            return self
        self.device, self.compute_type = resolve_stt_runtime(self.device, self.compute_type)
        from faster_whisper import WhisperModel

        self._model = WhisperModel(
            self.model_name,
            device=self.device,
            compute_type=self.compute_type,
        )
        return self

    def unload(self) -> None:
        self._model = None
        import gc
        gc.collect()

    def transcribe(self, audio: Any, language: str | None = None) -> tuple[str, Any]:
        self.load()
        segments, info = self._model.transcribe(
            audio,
            language=language,
            vad_filter=True,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        return text, info
