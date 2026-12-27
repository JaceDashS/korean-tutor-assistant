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
JUDGE="$HOME/.cache/kta-judge-bench"
# Stop idle project servers on this shared Mac. One watcher runs per Mac; extra starts exit at once.
# The subshell detaches it, so stopping a server does not take its watcher down as a child process.
start_idle_watch() {
  mkdir -p "$RUNTIME/logs"
  (nohup "$RUNTIME/venv/bin/python" -m korean_tutor_assistant.inference.idle_watch \
    </dev/null >>"$RUNTIME/logs/idle-watch.log" 2>&1 &)
}
case "${1:-}" in
  ollama) start_idle_watch; exec "$RUNTIME/ollama/ollama" serve ;;
  pull) shift; exec "$RUNTIME/ollama/ollama" pull "$@" ;;
  judge)
    [ -n "${2:-}" ] || { echo 'Usage: bash scripts/run_mac.sh judge MODEL' >&2; exit 2; }
    for PYTHON in "$JUDGE"/kev-src-*/.venv/bin/python; do [ -x "$PYTHON" ] && break; done
    [ -x "$PYTHON" ] || { echo "Kev is not installed under $JUDGE" >&2; exit 1; }
    start_idle_watch
    unset PYTHONPATH
    set -a; . "$JUDGE/kev-api.env"; set +a
    # The request log is also how the idle watcher sees that the judge is in use.
    exec "$PYTHON" -u -m kev.serve --run "$2" --host 0.0.0.0 --port 18765 --device auto >>"$RUNTIME/logs/judge.log" 2>&1 ;;
  api)
    export KTA_AI_TOKEN=$(cat "$RUNTIME/api-token")
    MEMORY=$(/usr/sbin/sysctl -n hw.memsize)
    GB=$((MEMORY / 1073741824))
    start_idle_watch
    exec "$RUNTIME/venv/bin/python" -m korean_tutor_assistant.inference.server --host 0.0.0.0 --memory-gb "$GB" --llm-model qwen3.5:9b --stt-model small ;;
  *) echo 'Usage: bash scripts/run_mac.sh ollama|pull MODEL|judge MODEL|api' >&2; exit 2 ;;
esac
