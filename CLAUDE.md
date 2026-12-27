# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Korean Tutor Assistant is a PySide6 overlay for Windows. It listens to a video call, transcribes both sides, and shows answers and conversation suggestions. Models run on the app PC and on two Mac minis over the LAN.

## Commands

Run from the repository root with the project virtual environment. There is no linter or type checker.

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests                 # all unit tests, a few seconds
.venv/Scripts/python.exe -m unittest tests.test_idle_watch             # one file
.venv/Scripts/python.exe -m unittest tests.test_presets.<Class>.<test> # one test
.venv/Scripts/python.exe -B scripts/test_lan_inference.py              # HTTP API with fake models
.venv/Scripts/python.exe -B scripts/test_platform_models.py            # platform and model rules
.venv/Scripts/kta.exe                                                  # run the app
.venv/Scripts/python.exe scripts/build_distribution.py                 # wheel and per role ZIP files
.venv/Scripts/python.exe scripts/build_desktop.py                      # Windows EXE (needs requirements-build.txt)
```

- CI (`.github/workflows/platforms.yml`) runs the tests, both scripts and the distribution build on Windows and macOS. POSIX process tests in `tests/test_idle_watch.py` and `tests/test_mac_servers.py` are skipped on Windows, so CI is where they run.
- Tests import `src.korean_tutor_assistant`; scripts and the installed app import `korean_tutor_assistant`.
- `app.main --smoke-test REPORT` opens the UI without touching any server. A normal run stops the Mac servers when it exits.

## Architecture

Three roles are configured independently (`workspace.PipelineSettings`): speech recognition (Whisper inside the app by default), the judge (Kev on LLM-Main) and generation (this project's API with Ollama on LLM-Node).

- `app._wire` connects `Controller` to the control window and the overlay through Qt signals. UI classes hold no pipeline logic, and `Controller` never touches widgets.
- `Controller` is the pipeline. Speech, typed text and simulation all enter through `submit`. Model calls run on a one thread pool through `_run_llm`. Each request channel (`judge`, `answer`, `suggestions`, `reply`) has a generation counter, and a result from an older generation is dropped.
- With the judge enabled, it alone decides whether to answer, suggest, both or neither. Without it, the rules in `triage.py` decide. A judge error is shown, not replaced by the rules; only developer mode falls back to `mock_engine`.
- The user's own speech does not start a model request outside developer mode. It is matched against the shown suggestions in `state.py` (no match means choice 4, "그 외") and kept as context for later requests.
- `inference/server.py` is the authenticated API on a Mac. It keeps no conversation: the app sends recent utterances with every request. `llm/ollama_engine.py` adds matching rules from `knowledge_base/` to the prompt.
- Kev is third party code. The app only has a client for it (`inference/judge.py`).

## Mac Servers

- The Macs are shared with Neural Desk (the `jace-s-platform` repository). A Neural Desk session ends every process of this project on that Mac and blocks operator SSH. Even a short SSH login can mark the Mac as reserved for 60 minutes, so avoid connecting without a reason. Ports 8888 to 8890 belong to Neural Desk.
- Servers start only on request: the setup tab button (`lifecycle.start_servers`, over SSH) or `scripts/run_mac.sh ollama|judge MODEL|api` on the Mac. They must never keep the SSH connection open, because an open connection keeps the Mac reserved. They run the source from the shared folder. An edit takes effect at the next server start.
- They stop in two ways that share `PROCESS_TOOLS` in `inference/lifecycle.py`: over SSH when the app exits, and by `inference/idle_watch.py` on the Mac after 60 minutes without use (the same period Neural Desk uses). A new endpoint that uses a model must be a POST, because only POST requests count as use.
- `PROCESS_TOOLS` and `START_TOOLS` are source text executed on the Mac, so they may use only the standard library.
- Mac addresses live only in `config.py`. `HostKeyAlias` values in `lifecycle.py` are the addresses where the host keys were first verified; do not update them when an address changes.

## Conventions

- Explanatory comments are full Korean sentences. UI text is Korean. Document headings are English.
- A new production dependency needs the user's approval first.
- `docs/.agent/` stays out of Git here because this repository is public and the notes contain host details.
- Start with `docs/00-index.md`. Documents on one topic share the same area and file name under `docs/specs`, `docs/design` and `docs/testing/test-cases`.
