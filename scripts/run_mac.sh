#!/bin/bash
# Run services using a Mac-local runtime and shared source.
set -euo pipefail
PROJECT=$(cd "$(dirname "$0")/.." && pwd)
RUNTIME="$HOME/Library/Application Support/korean-tutor-assistant"
export PYTHONPATH="$PROJECT/src"
export KTA_RUNTIME="$RUNTIME"
export KTA_OLLAMA_URL=http://127.0.0.1:11434
export OLLAMA_HOST=127.0.0.1:11434
export OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_NUM_PARALLEL=1
case "${1:-}" in
  ollama) exec "$RUNTIME/ollama/ollama" serve ;;
  pull) shift; exec "$RUNTIME/ollama/ollama" pull "$@" ;;
  api)
    export KTA_AI_TOKEN=$(cat "$RUNTIME/api-token")
    MEMORY=$(/usr/sbin/sysctl -n hw.memsize)
    GB=$((MEMORY / 1073741824))
    exec "$RUNTIME/venv/bin/python" -m korean_tutor_assistant.inference.server --host 0.0.0.0 --memory-gb "$GB" --llm-model qwen3.5:9b --stt-model small ;;
  *) echo 'Usage: bash scripts/run_mac.sh ollama|pull MODEL|api' >&2; exit 2 ;;
esac
