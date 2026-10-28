"""Windows에서 pip로 설치된 NVIDIA DLL을 CTranslate2가 찾게 만든다.

배경
  `nvidia-cudnn-cu12` / `nvidia-cublas-cu12`는 DLL을
  `site-packages/nvidia/*/bin/` 아래에 넣는데, 이 경로는 기본 DLL 탐색 경로가 아니다.
  그래서 아무 조치 없이 GPU 추론을 하면 이렇게 실패한다:

      RuntimeError: Library cublas64_12.dll is not found or cannot be loaded

주의
  `os.add_dll_directory()`로는 해결되지 않는다. CTranslate2는 확장 탐색 플래그 없이
  DLL을 로드하므로 그 경로를 보지 않는다. **PATH 앞에 붙이는 방법만 통한다.**
  또한 ctranslate2를 import 하기 **전에** 호출해야 한다.
"""

from __future__ import annotations

import glob
import os
import site
import sys

_applied = False


def nvidia_dll_dirs() -> list[str]:
    """pip로 설치된 NVIDIA 라이브러리의 bin 디렉터리 목록."""
    dirs: list[str] = []
    roots = [*site.getsitepackages(), site.getusersitepackages()]
    if getattr(sys, "frozen", False):
        roots.insert(0, sys._MEIPASS)
    for root in roots:
        dirs.extend(glob.glob(os.path.join(root, "nvidia", "*", "bin")))
    return sorted(set(dirs))


def ensure_cuda_dlls() -> list[str]:
    """PATH 선두에 NVIDIA DLL 경로를 추가한다. 반환값은 추가된 경로."""
    global _applied
    if _applied or sys.platform != "win32":
        return []
    dirs = nvidia_dll_dirs()
    if dirs:
        os.environ["PATH"] = os.pathsep.join(dirs) + os.pathsep + os.environ.get("PATH", "")
    _applied = True
    return dirs
