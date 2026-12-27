# Service Shutdown

Closing the control window or normally quitting the app stops models and project servers on all configured remote computers, including servers already running before launch. Previously configured hosts remain included until the app exits. Model files, credentials and host operating systems remain intact. Supported management targets are LLM Main and LLM Node through the existing verified SSH identities. Unsupported hosts, including former addresses of the Macs, must produce an explicit failure.

The app stops audio and waits for active work, stops remote services in parallel, checks remaining processes and ports, then releases the local Whisper model when idle. Failures are shown and saved. UI smoke tests skip remote shutdown. Force termination and unreachable computers cannot guarantee cleanup. Servers stay down until the user starts them from the setup tab or on the Mac.

Servers that stay unused while the app is open, or after it crashed, are covered by [Idle Shutdown](60-idle-shutdown.md).

## Example
- Input: Main has Kev and an API, Node has Ollama and an API, app has local Whisper.
- Steps: Close control window, finish audio, stop project services, verify ports, release local model.
- Expected result: Both remote service stacks are stopped and the app exits; model files remain.

- [Design](../../design/inference/50-service-shutdown.md)
