"""P1 환경 진단 — 이 PC에서 무엇이 되고 무엇이 안 되는지 한 번에 판정한다.

    python scripts/check_env.py            # 기본(tiny로 GPU 경로만 확인)
    python scripts/check_env.py --full     # 실제 사용할 STT 모델까지 적재해 VRAM 측정

README의 1순위 명령. 문제가 생기면 여기부터 돌린다.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from korean_tutor_assistant.cuda_dll import ensure_cuda_dlls, nvidia_dll_dirs  # noqa: E402

OK, WARN, FAIL = "[ OK ]", "[WARN]", "[FAIL]"
_results: list[tuple[str, str]] = []


def report(status: str, msg: str) -> None:
    _results.append((status, msg))
    print(f"{status} {msg}")


def section(title: str) -> None:
    print(f"\n── {title} " + "─" * max(0, 56 - len(title)))


def vram() -> tuple[int, int] | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True).stdout
        used, free = (int(x) for x in out.strip().splitlines()[0].split(","))
        return used, free
    except Exception:
        return None


def check_gpu() -> None:
    section("GPU / 드라이버")
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total",
             "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10, check=True).stdout.strip()
        report(OK, f"GPU: {out}")
    except Exception as exc:
        report(FAIL, f"nvidia-smi 실행 불가 — 드라이버 확인 필요 ({exc})")
        return
    mem = vram()
    if mem:
        used, free = mem
        status = OK if free > 2500 else WARN
        report(status, f"VRAM 사용 {used}MiB / 여유 {free}MiB"
                       + ("" if status == OK else "  ← 여유가 적다. 무거운 앱을 닫는 게 좋다"))


def check_cuda_dlls() -> None:
    section("CUDA 런타임 DLL (CTranslate2용)")
    dirs = nvidia_dll_dirs()
    if not dirs:
        report(FAIL, "pip NVIDIA 패키지 없음 → "
                     "pip install nvidia-cudnn-cu12 nvidia-cublas-cu12")
        return
    ensure_cuda_dlls()
    report(OK, f"DLL 경로 {len(dirs)}개를 PATH에 등록: "
               + ", ".join(os.path.basename(os.path.dirname(d)) for d in dirs))
    print("       (os.add_dll_directory로는 해결되지 않는다. PATH 선두 추가만 통한다)")


def check_stt(full: bool) -> None:
    section("STT — 플랫폼별 실행")
    try:
        from korean_tutor_assistant.inference.settings import ServerSettings, resolve_stt_runtime
        settings = ServerSettings.from_environment()
        device, compute_type = resolve_stt_runtime(settings.stt_device, settings.stt_compute_type)
        report(OK, f"{platform.system()} · {device} · {compute_type}")
        if device == "cuda":
            check_gpu()
            check_cuda_dlls()
        from faster_whisper import WhisperModel
        import numpy as np
        model_name = settings.stt_model if full else "tiny"
        t0 = time.perf_counter()
        model = WhisperModel(model_name, device=device, compute_type=compute_type)
        list(model.transcribe(np.zeros(16000, dtype=np.float32), language="ko")[0])
        report(OK, f"{model_name} 적재/추론 성공 · {time.perf_counter()-t0:.1f}s")
    except Exception as exc:
        report(FAIL, f"STT 진단 실패: {type(exc).__name__}: {exc}")


def check_ollama() -> None:
    section("LLM — Ollama")
    try:
        with urllib.request.urlopen(os.environ.get("KTA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/version", timeout=5) as r:
            ver = json.loads(r.read())["version"]
        report(OK, f"Ollama {ver} 응답")
    except Exception:
        report(FAIL, "Ollama에 연결 불가 (http://127.0.0.1:11434) — 실행 중인지 확인")
        return
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            tags = [m["name"] for m in json.loads(r.read())["models"]]
        report(OK if tags else WARN, f"설치된 모델: {', '.join(tags) or '없음'}")
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=5) as r:
            loaded = json.loads(r.read())["models"]
        for m in loaded:
            on_gpu = m["size_vram"] >= m["size"] * 0.99
            report(OK if on_gpu else WARN,
                   f"적재됨: {m['name']} — "
                   + ("전체 GPU 상주" if on_gpu else f"일부만 GPU ({m['size_vram']/m['size']:.0%})"))
    except Exception as exc:
        report(WARN, f"모델 목록 조회 실패: {exc}")


def check_audio() -> None:
    section("오디오 — 루프백 / 마이크")
    try:
        import soundcard as sc
    except ImportError:
        report(WARN, "soundcard 미설치 (P2에서 필요) → pip install soundcard")
        return
    try:
        mics = sc.all_microphones(include_loopback=True)
        loopbacks = [m for m in mics if getattr(m, "isloopback", False)]
        report(OK if loopbacks or platform.system() == "Darwin" else WARN,
               f"입력 장치 {len(mics)}개 / 루프백 {len(loopbacks)}개")
        if platform.system() == "Darwin":
            report(WARN, "통화 녹음에는 가상 오디오 입력과 마이크 권한이 필요합니다.")
        from korean_tutor_assistant.audio.devices import microphone, counterpart
        report(OK, f"내 입력: {microphone(sc).name}")
        try:
            report(OK, f"상대 입력: {counterpart(sc).name}")
        except RuntimeError as exc:
            report(WARN, str(exc))
        for m in mics[:6]:
            kind = "루프백" if getattr(m, "isloopback", False) else "마이크 "
            print(f"       [{kind}] {m.name}")
    except Exception as exc:
        report(FAIL, f"오디오 장치 조회 실패: {exc}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true",
                    help="실제 사용할 STT 모델(large-v3-turbo)까지 적재해 VRAM 측정")
    ap.add_argument("--role", choices=("app", "ai", "all"), default="app",
                    help="컴퓨터 역할에 맞는 항목만 진단")
    args = ap.parse_args()

    print("korean-tutor-assistant — 환경 진단")
    print(f"Python {sys.version.split()[0]}  ({sys.executable})")

    if args.role in {"ai", "all"}:
        check_stt(args.full)
        check_ollama()
    if args.role in {"app", "all"}:
        check_audio()
        section("LAN AI 서버")
        from korean_tutor_assistant.inference.client import InferenceClient
        try:
            health = InferenceClient(timeout=5).health()
            report(OK, f"AI 서버 연결 성공 · 모델 준비 상태: {health['ready']}")
        except Exception as exc:
            report(FAIL, str(exc))

    section("요약")
    fails = sum(1 for s, _ in _results if s == FAIL)
    warns = sum(1 for s, _ in _results if s == WARN)
    print(f"통과 {sum(1 for s, _ in _results if s == OK)} / 경고 {warns} / 실패 {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
