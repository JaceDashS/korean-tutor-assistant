"""Windows 루프백과 macOS 가상 오디오 입력을 공통으로 선택한다."""
from __future__ import annotations
import os
import platform
from typing import Any


def _input_by_id(sc: Any, device_id: str) -> Any:
    matches = [item for item in sc.all_microphones(include_loopback=True)
               if str(item.id) == device_id or item.name == device_id]
    if len(matches) != 1:
        raise RuntimeError("입력 장치 ID 또는 정확한 이름을 확인하세요: " + device_id)
    return matches[0]


def microphone(sc: Any | None = None) -> Any:
    if sc is None:
        import soundcard as sc
    selected = os.environ.get("KTA_MIC_DEVICE", "")
    device = _input_by_id(sc, selected) if selected else sc.default_microphone()
    if device is None:
        raise RuntimeError("마이크가 없습니다. macOS에서는 실행 앱의 마이크 권한도 확인하세요.")
    return device


def counterpart(sc: Any | None = None) -> Any:
    if sc is None:
        import soundcard as sc
    selected = os.environ.get("KTA_LOOPBACK_DEVICE", "")
    if selected:
        device = _input_by_id(sc, selected)
    elif platform.system() == "Darwin":
        raise RuntimeError("macOS 통화 녹음은 가상 오디오 입력이 필요합니다. KTA_LOOPBACK_DEVICE에 장치 ID 또는 이름을 지정하세요.")
    else:
        speaker = sc.default_speaker()
        if speaker is None:
            raise RuntimeError("기본 출력 장치가 없습니다.")
        device = sc.get_microphone(id=speaker.id, include_loopback=True)
    if device is None:
        raise RuntimeError("통화 입력 장치를 찾을 수 없습니다.")
    if str(device.id) == str(microphone(sc).id):
        raise RuntimeError("상대 오디오와 내 마이크는 서로 다른 입력 장치여야 합니다.")
    return device


def list_inputs() -> list[dict[str, Any]]:
    import soundcard as sc
    return [{"id": str(item.id), "name": item.name,
             "loopback": bool(getattr(item, "isloopback", False))}
            for item in sc.all_microphones(include_loopback=True)]
