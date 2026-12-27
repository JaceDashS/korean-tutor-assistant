"""Windows/macOS 공용 wheel과 역할별 설치 ZIP을 생성한다."""
from __future__ import annotations
import argparse
import fnmatch
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def ignored(_directory: str, names: list[str]) -> list[str]:
    return [name for name in names if name == "__pycache__" or name.endswith(".egg-info")
            or fnmatch.fnmatch(name, "*.private.*") or name.endswith(".pyc")]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = config["project"]["version"]
    with tempfile.TemporaryDirectory(prefix="build.private.", dir=ROOT) as temporary:
        staging = Path(temporary)
        shutil.copytree(ROOT / "src" / "korean_tutor_assistant", staging / "src" / "korean_tutor_assistant", ignore=ignored)
        data = staging / "src" / "korean_tutor_assistant" / "data" / "knowledge_base"
        data.mkdir(parents=True)
        shutil.copy2(ROOT / "knowledge_base" / "pronunciation_rules.json", data / "pronunciation_rules.json")
        shutil.copytree(ROOT / "knowledge_base" / "official" / "markdown", data / "official" / "markdown", ignore=ignored)
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        # 원본의 package-data 목록에 지식 자료를 더한다. 같은 표를 다시 선언하면 TOML 오류가 난다.
        declared = 'korean_tutor_assistant = ["ui/assets/'
        if project.count(declared) != 1:
            raise RuntimeError("package-data in pyproject.toml changed; update build_distribution.py")
        project = project.replace(declared, 'korean_tutor_assistant = ["data/knowledge_base/*.json", "data/knowledge_base/official/markdown/**/*.md", "ui/assets/')
        (staging / "pyproject.toml").write_text(project, encoding="utf-8")
        wheel_dir = staging / "wheels"
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--wheel-dir", str(wheel_dir), str(staging)], check=True)
        wheel = next(wheel_dir.glob("*.whl"))
        shutil.copy2(wheel, output / wheel.name)
        for role in ("app", "ai"):
            archive = output / f"kta-{role}-{version}.zip"
            shell = f'#!/bin/sh\nset -eu\ncd "$(dirname "$0")"\npython3 -m venv .venv\n.venv/bin/python -m pip install "./{wheel.name}[{role}]"\nprintf "설치 완료: .venv/bin/kta{'-ai' if role == 'ai' else ''}\\n"\n'
            powershell = f'param([switch]$Cuda)\n$ErrorActionPreference = "Stop"\nSet-Location -LiteralPath $PSScriptRoot\npython -m venv .venv\nif ($LASTEXITCODE -ne 0) {{ throw "venv creation failed" }}\n$extras = "{role}"\nif ($Cuda) {{ '+('$extras = "ai,cuda"' if role == 'ai' else 'throw "CUDA is only available in the AI package"')+f' }}\n& .venv\\Scripts\\python.exe -m pip install "./{wheel.name}[$extras]"\nif ($LASTEXITCODE -ne 0) {{ throw "dependency installation failed" }}\nWrite-Host "설치 완료"\n'
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
                bundle.write(wheel, wheel.name)
                bundle.writestr("install.sh", shell)
                bundle.writestr("install.ps1", b"\xef\xbb\xbf" + powershell.encode("utf-8"))
                for document in sorted((ROOT / "docs").rglob("*.md")):
                    relative = document.relative_to(ROOT)
                    if any(part.startswith(".") for part in relative.parts):
                        continue
                    if ignored(str(document.parent), [document.name]):
                        continue
                    bundle.write(document, relative.as_posix())
                bundle.writestr("README.txt", f"Python 3.12 이상이 필요합니다.\nWindows: powershell -File install.ps1\nmacOS: sh install.sh\n역할: {role}\n설정 안내: docs/guides/20-lan-deployment.md, docs/guides/30-models-and-platforms.md\nAI 모델과 Ollama는 포함하지 않습니다. 설치 시 OS에 맞는 의존성을 다운로드합니다.\n")
            print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
