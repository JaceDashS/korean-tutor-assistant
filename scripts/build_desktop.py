"""Build a Windows standalone GUI including local Whisper and CUDA runtime libraries."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
import shutil
import hashlib
import json
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Package only explicit public resources, never workspace settings, audio or credentials."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/windows")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Windows EXE builds must run on Windows")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    work = ROOT / "build/desktop"
    work.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
               "--icon", str(ROOT / "src/korean_tutor_assistant/ui/assets/app.ico"),
               "--add-data", str(ROOT / "src/korean_tutor_assistant/ui/assets") + ":korean_tutor_assistant/ui/assets",
               "--name", "KoreanTutorAssistant", "--paths", str(ROOT / "src"),
               "--distpath", str(output), "--workpath", str(work / "work"), "--specpath", str(work),
               "--collect-data", "faster_whisper", "--collect-data", "certifi",
               "--collect-binaries", "ctranslate2", "--collect-binaries", "onnxruntime",
               "--collect-data", "soundcard", "--hidden-import", "soundcard.mediafoundation",
               "--collect-data", "_sounddevice_data", "--collect-binaries", "_sounddevice_data",
               "--exclude-module", "torch", "--exclude-module", "tensorflow", "--exclude-module", "matplotlib",
               "--add-data", str(ROOT / "knowledge_base/pronunciation_rules.json") + ":korean_tutor_assistant/data/knowledge_base",
               "--add-data", str(ROOT / "knowledge_base/official/markdown") + ":korean_tutor_assistant/data/knowledge_base/official/markdown"]
    from korean_tutor_assistant.cuda_dll import nvidia_dll_dirs
    libraries = nvidia_dll_dirs()
    if not libraries:
        raise RuntimeError("Install requirements-ai-windows-gpu.txt before building the GPU desktop app")
    for directory in libraries:
        target = "nvidia/" + Path(directory).parent.name + "/bin"
        for dll in Path(directory).glob("*.dll"):
            command.extend(["--add-binary", str(dll) + ":" + target])
    command.append(str(ROOT / "scripts/desktop_entry.py"))
    subprocess.run(command, cwd=ROOT, check=True)
    shutil.copy2(ROOT / "docs/guides/50-standalone-desktop.md", output / "START-HERE.md")
    license_dir = output / "licenses"
    license_dir.mkdir(exist_ok=True)
    for name in ("PySide6", "shiboken6", "soundcard", "sounddevice", "numpy", "cffi", "av",
                 "faster-whisper", "ctranslate2", "onnxruntime", "huggingface-hub", "tokenizers",
                 "PyInstaller", "certifi", "nvidia_cublas_cu12", "nvidia_cudnn_cu12", "nvidia_cuda_nvrtc_cu12"):
        from importlib.metadata import distribution
        package = distribution(name.replace("_", "-"))
        for item in package.files or []:
            if any(word in str(item).lower() for word in ("license", "copying", "notice")) and package.locate_file(item).is_file():
                destination = license_dir / name / str(item).replace("..", "parent")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(package.locate_file(item), destination)
    executable = output / "KoreanTutorAssistant.exe"
    with executable.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = {"file": executable.name, "bytes": executable.stat().st_size,
                "sha256": checksum,
                "pyinstaller": version("pyinstaller"), "python": sys.version,
                "models_included": False, "credentials_included": False,
                "cuda_runtime_included": True}
    (output / "build-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
