"""Per user paths for portable desktop builds and editable pipeline settings."""
from __future__ import annotations

import json
import os
from pathlib import Path
from dataclasses import asdict, dataclass, field

from .config import LLM_MAIN_HOST, LLM_NODE_HOST


def user_directory() -> Path:
    """Return the writable settings directory without relying on the working directory."""
    override = os.environ.get("KTA_USER_DIR")
    if override:
        return Path(override).expanduser()
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/share"))) / "KoreanTutorAssistant"


@dataclass
class Endpoint:
    """One independently selectable model host; tokens remain in user settings."""
    computer: str
    url: str
    token: str = field(default="", repr=False)
    model: str = ""


@dataclass
class PipelineSettings:
    """Editable STT, judge and generation assignments plus capture device identifiers."""
    preset: str = "quality"
    stt: Endpoint = field(default_factory=lambda: Endpoint("MAIN-PC", "local", model="large-v3-turbo"))
    judge: Endpoint = field(default_factory=lambda: Endpoint("LLM-Main", f"http://{LLM_MAIN_HOST}:18765", model="kev-latest"))
    llm: Endpoint = field(default_factory=lambda: Endpoint("LLM-Node", f"http://{LLM_NODE_HOST}:8765", model="qwen3.5:9b"))
    judge_enabled: bool = True
    mic_device: str = ""
    loopback_device: str = ""

    def validate(self) -> None:
        """Validate every endpoint before changing any active connection."""
        from .inference.client import InferenceClient
        for role in ("stt", "judge", "llm"):
            if role == "judge" and not self.judge_enabled:
                continue
            endpoint = getattr(self, role)
            if not endpoint.computer.strip() or not endpoint.model.strip():
                raise ValueError("컴퓨터 이름과 모델을 입력하세요.")
            if role == "stt" and endpoint.url == "local":
                continue
            InferenceClient(endpoint.url, endpoint.token)
        if self.mic_device and self.mic_device == self.loopback_device:
            raise ValueError("내 마이크와 상대 소리는 서로 다른 장치를 선택하세요.")

    def save(self, path: Path | None = None) -> None:
        """Atomically persist settings, including credentials, outside the executable."""
        self.validate()
        target = path or user_directory() / "settings.private.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".partial")
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        if os.name != "nt":
            temporary.chmod(0o600)
        temporary.replace(target)

    @classmethod
    def load(cls, path: Path | None = None) -> "PipelineSettings":
        """Read persisted settings, or use explicit legacy server configuration on first run."""
        target = path or user_directory() / "settings.private.json"
        if target.exists():
            data = json.loads(target.read_text(encoding="utf-8"))
            for role in ("stt", "judge", "llm"):
                data[role] = Endpoint(**data[role])
            settings = cls(**data)
        else:
            settings = cls(mic_device=os.environ.get("KTA_MIC_DEVICE", ""),
                           loopback_device=os.environ.get("KTA_LOOPBACK_DEVICE", ""))
            if os.environ.get("KTA_AI_SERVERS"):
                from .inference.client import load_server_profiles
                profiles, default = load_server_profiles(os.environ["KTA_AI_SERVERS"])
                selected = next(p for p in profiles if p.name == default)
                settings.llm = Endpoint(selected.name, selected.url, selected.token, settings.llm.model)
            elif os.environ.get("KTA_AI_URL"):
                settings.llm.url = os.environ["KTA_AI_URL"]
                settings.llm.token = os.environ.get("KTA_AI_TOKEN", "")
        settings.validate()
        return settings


PRESET_LABELS = {
    "quality": "정확도 우선 · 추천",
    "fast": "빠른 반응 · GPU 메모리 절약",
    "rules": "판단 모델 없이 · 컴퓨터 2대",
}


def apply_preset(settings: PipelineSettings, preset: str) -> PipelineSettings:
    """Choose benchmark model sizes without overwriting edited hosts or credentials."""
    from copy import deepcopy
    if preset not in PRESET_LABELS:
        raise ValueError("알 수 없는 프리셋입니다.")
    result = deepcopy(settings)
    result.preset = preset
    result.stt.model = "small" if preset == "fast" else "large-v3-turbo"
    result.judge_enabled = preset != "rules"
    result.llm.model = "qwen3.5:9b"
    result.judge.model = "kev-latest"
    return result
