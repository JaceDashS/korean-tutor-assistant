# Service Shutdown

## Contract
- Inputs: Current and previously configured role endpoint hostnames, existing user SSH identities and known hosts.
- Outputs: Verified shutdown reports or visible errors, and a per user shutdown report.
- Code: `src/korean_tutor_assistant/inference/lifecycle.py` exposes `MANAGED_HOSTS`, `PROCESS_TOOLS`, `REMOTE_PROGRAM`, `endpoint_hosts` and `shutdown_host`. `endpoint_hosts` includes disabled judge hosts; The current Mac addresses are `LLM_MAIN_HOST` and `LLM_NODE_HOST` in `src/korean_tutor_assistant/config.py`, shared by the default settings, the setup panel and the shutdown list. `HostKeyAlias` checks a Mac at a new address against the host key verified at its first address. `shutdown_host` refuses unknown hosts, uses batch SSH with strict host verification and a 40 second deadline, and checks the returned JSON and exit code.
- Code: `src/korean_tutor_assistant/controller.py` records hosts during `configure_pipeline`. Idempotent `shutdown(stop_servers=True)` closes audio, waits for workers, calls both hosts concurrently through `stop_servers` in `lifecycle.py` and saves errors. `stop_servers=False` is for offline diagnostics and tests. Local STT unload occurs only after workers and listener stop.
- Code: `src/korean_tutor_assistant/app.py` shows a warning for shutdown errors and skips remote shutdown for UI smoke diagnostics. `src/korean_tutor_assistant/ui/control.py` uses `ControlWindow.closeEvent` to quit the entire app including the overlay.

## Process Selection
The remote program enumerates only processes owned by the SSH user. It recognizes the exact project runtime Ollama server, its runners, project virtualenv inference API and Kev servers under the existing judge cache. It captures descendants, sends TERM then KILL after 8 seconds, checks PID command identity before each signal and verifies no selected processes remain. Ports 8765, 18765 and 11434 must be closed. Unknown listeners are reported and never killed. The same `PROCESS_TOOLS` code runs on the Mac for [Idle Shutdown](60-idle-shutdown.md). No machine shutdown or global process name matching is used. No HTTP API or credentials are added.

```mermaid
flowchart LR
 A["Normal quit"] --> B["Stop audio and wait for work"]
 B --> C["SSH to configured Macs"]
 C --> D["Stop verified project services"]
 D --> E["Check processes and ports"]
 E --> F["Save report and show failures"]
```

## Example
- Input: Existing Main and Node services are active before app startup.
- Steps: Configure endpoints, close the control window, stop both hosts and verify processes and ports.
- Expected result: Existing services also stop; the next session requires manual service startup.

- [Specification](../../specs/inference/50-service-shutdown.md)
- [Architecture](../../architecture/10-overview.md)
- [All Scenarios](../../testing/test-cases/inference/50-service-shutdown.md)
