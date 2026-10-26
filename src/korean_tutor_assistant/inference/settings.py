"""16GB 컴퓨터의 모델 선택과 플랫폼별 실행 설정."""
from __future__ import annotations
import math
import os
import platform
from dataclasses import asdict, dataclass
from typing import Any

from ..config import DEFAULT_LLM_MODEL, DEFAULT_STT_MODEL, LLM_CONTEXT, LLM_KEEP_ALIVE


@dataclass(frozen=True)
class ModelOption:
    id: str
    label: str
    memory_gb: float
    note: str


LLM_OPTIONS = (
    ModelOption("qwen3.5:4b", "Qwen 3.5 4B · 속도 비교", 5.5, "2초 목표 비교 후보; 품질 확인 필요"),
    ModelOption("qwen3.5:9b", "Qwen 3.5 9B · 비교 후보", 9.0, "16GB 후보; 실제 지연과 메모리 확인 필요"),
    ModelOption("qwen3.6:35b", "Qwen 3.6 35B MoE · 32GB 비교", 25.0, "32GB 이상; GPU 적재와 메모리 실측 필요"),
    ModelOption("qwen2.5:1.5b-instruct-q4_K_M", "Qwen 2.5 1.5B · 가볍게", 2.5, "속도 우선"),
    ModelOption("qwen2.5:3b-instruct-q4_K_M", "Qwen 2.5 3B · 기본", 4.0, "한국어 튜터 기본값"),
    ModelOption("qwen3:4b", "Qwen 3 4B · 균형", 5.0, "생각 모드를 끄고 실행"),
    ModelOption("gemma3:4b", "Gemma 3 4B · 비교", 5.5, "텍스트 입력만 사용"),
    ModelOption("qwen2.5:7b-instruct-q4_K_M", "Qwen 2.5 7B · 품질", 7.0, "지연시간은 실측 필요"),
    ModelOption("qwen3:8b", "Qwen 3 8B · 품질", 8.0, "작은 STT와 조합 권장"),
)
STT_OPTIONS = (
    ModelOption("tiny", "Whisper tiny · 가장 가볍게", 0.5, "정확도보다 속도 우선"),
    ModelOption("base", "Whisper base · 가볍게", 0.7, "CPU 개발용"),
    ModelOption("small", "Whisper small · 기본", 1.5, "16GB 및 Mac CPU 기본값"),
    ModelOption("medium", "Whisper medium · 품질", 3.0, "CPU에서는 느릴 수 있음"),
    ModelOption("large-v3-turbo", "Whisper large-v3-turbo · GPU 권장", 4.0, "CUDA 환경에서 우선 고려"),
)


@dataclass(frozen=True)
class ServerSettings:
    llm_model: str = DEFAULT_LLM_MODEL
    stt_model: str = DEFAULT_STT_MODEL
    memory_gb: float = 16.0
    context: int = LLM_CONTEXT
    keep_alive: str = LLM_KEEP_ALIVE
    stt_device: str = "auto"
    stt_compute_type: str = "auto"

    @classmethod
    def from_environment(cls) -> "ServerSettings":
        return cls(llm_model=os.environ.get("KTA_LLM_MODEL", cls.llm_model),
                   stt_model=os.environ.get("KTA_STT_MODEL", cls.stt_model),
                   memory_gb=float(os.environ.get("KTA_MEMORY_GB", "16")),
                   context=int(os.environ.get("KTA_LLM_CONTEXT", str(cls.context))),
                   keep_alive=os.environ.get("KTA_LLM_KEEP_ALIVE", cls.keep_alive),
                   stt_device=os.environ.get("KTA_STT_DEVICE", "auto"),
                   stt_compute_type=os.environ.get("KTA_STT_COMPUTE_TYPE", "auto"))

    def validate(self, llm_options: tuple[ModelOption, ...] = LLM_OPTIONS) -> None:
        if not math.isfinite(self.memory_gb) or not 4 <= self.memory_gb <= 1024:
            raise ValueError("memory_gb must be between 4 and 1024")
        if type(self.context) is not int or not 512 <= self.context <= 4096:
            raise ValueError("context must be between 512 and 4096")
        if self.stt_device not in {"auto", "cpu", "cuda"} or self.stt_compute_type not in {"auto", "int8", "int8_float32", "float32", "float16", "int8_float16"}:
            raise ValueError("invalid STT runtime")
        if platform.system() == "Darwin" and self.stt_device == "cuda":
            raise ValueError("macOS STT uses CPU; CUDA is unavailable")
        stt = next((m for m in STT_OPTIONS if m.id == self.stt_model), None)
        llm = next((m for m in llm_options if m.id == self.llm_model), None)
        if stt is None or llm is None:
            raise ValueError("choose a listed model; custom LLM models must be installed in Ollama")
        if self.estimated_memory(llm_options) > self.memory_gb - 1.0:
            raise ValueError("model combination exceeds the configured memory guide; choose smaller models")
        if not isinstance(self.keep_alive, str) or len(self.keep_alive) > 32:
            raise ValueError("invalid keep_alive")

    def estimated_memory(self, llm_options: tuple[ModelOption, ...] = LLM_OPTIONS) -> float:
        llm = next(m for m in llm_options if m.id == self.llm_model)
        stt = next(m for m in STT_OPTIONS if m.id == self.stt_model)
        return round(4.0 + llm.memory_gb * (self.context / 2048) ** 0.25 + stt.memory_gb, 1)

    def public(self, llm_options: tuple[ModelOption, ...] = LLM_OPTIONS) -> dict[str, Any]:
        return {**asdict(self), "platform": platform.system(),
                "memory_kind": "unified" if platform.system() == "Darwin" else "system",
                "memory_limit_gb": self.memory_gb - 1.0,
                "estimated_memory_gb": self.estimated_memory(llm_options),
                "memory_note": "OS 예약 4GB와 추가 안전 여유 1GB를 적용한 가이드입니다. 실측 피크를 보장하지 않습니다."}


def resolve_stt_runtime(device: str = "auto", compute_type: str = "auto") -> tuple[str, str]:
    if platform.system() == "Darwin":
        if device == "cuda":
            raise ValueError("macOS does not support CUDA STT")
        device = "cpu"
    elif device == "auto":
        from ..cuda_dll import ensure_cuda_dlls
        ensure_cuda_dlls()
        import ctranslate2
        device = "cuda" if ctranslate2.get_cuda_device_count() else "cpu"
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"
    if device == "cpu" and compute_type in {"float16", "int8_float16"}:
        raise ValueError("CPU STT requires int8, int8_float32 or float32")
    return device, compute_type
