#!/bin/bash
# Install an isolated macOS runtime for the shared project.
set -euo pipefail
PROJECT=$(cd "$(dirname "$0")/.." && pwd)
RUNTIME="$HOME/Library/Application Support/korean-tutor-assistant"
mkdir -p "$RUNTIME/downloads" "$RUNTIME/tools" "$RUNTIME/logs"
if [ "$(uname -s)" != Darwin ]; then echo 'macOS required' >&2; exit 1; fi
if [ ! -x "$RUNTIME/tools/uv" ]; then
  curl -fL --retry 3 https://github.com/astral-sh/uv/releases/download/0.13.5/uv-aarch64-apple-darwin.tar.gz -o "$RUNTIME/downloads/uv.tar.gz"
  tar -xzf "$RUNTIME/downloads/uv.tar.gz" -C "$RUNTIME/tools" --strip-components=1
fi
if [ ! -x "$RUNTIME/ollama/ollama" ]; then
  mkdir -p "$RUNTIME/ollama"
  if [ ! -f "$RUNTIME/downloads/ollama-darwin.tgz" ]; then
    curl -fL --retry 3 https://github.com/ollama/ollama/releases/download/v0.40.11/ollama-darwin.tgz -o "$RUNTIME/downloads/ollama-darwin.tgz"
  fi
  curl -fL --retry 3 https://github.com/ollama/ollama/releases/download/v0.40.11/sha256sum.txt -o "$RUNTIME/downloads/sha256sum.txt"
  (cd "$RUNTIME/downloads"; grep "ollama-darwin.tgz" sha256sum.txt | shasum -a 256 -c -)
  tar -xzf "$RUNTIME/downloads/ollama-darwin.tgz" -C "$RUNTIME/ollama"
fi
export UV_PYTHON_INSTALL_DIR="$RUNTIME/python"
"$RUNTIME/tools/uv" python install 3.12
if [ ! -x "$RUNTIME/venv/bin/python" ]; then "$RUNTIME/tools/uv" venv --python 3.12 "$RUNTIME/venv"; fi
"$RUNTIME/tools/uv" pip install --python "$RUNTIME/venv/bin/python" -e "$PROJECT[ai]"
echo 'Runtime ready'
