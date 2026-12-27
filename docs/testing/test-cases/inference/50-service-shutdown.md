# Service Shutdown Scenarios

- [Design](../../../design/inference/50-service-shutdown.md)

## Stop Both Hosts
- Input: Main and Node have project Ollama and inference API processes, with models loaded.
- Steps: Close the app, run shutdown concurrently, inspect process lists and ports through SSH.
- Expected result: Both APIs, Ollama servers and their model runners stop; model files remain. Repeated shutdown does not repeat commands.
- Test: `tests/test_controller_flow.py` shutdown idempotence and mixed results; physical Mac verification recorded separately.

## Stop Judge
- Input: Kev is running from the configured project judge cache.
- Steps: Run shutdown for its configured host, inspect processes and port 18765.
- Expected result: Kev and descendants stop even if the judge role is disabled.
- Test: `tests/test_inference_client.py` process selection; real loaded Kev verification is separate.

## Refuse Unrecognized Processes
- Input: Unrelated Python or system Ollama processes, or an unknown server host.
- Steps: Apply process selection or invoke shutdown for the unknown host.
- Expected result: Unrelated processes are untouched; unknown hosts and remaining listeners produce errors.
- Test: `tests/test_inference_client.py` process selection and shutdown refusal.

## Changed Mac Address
- Input: LLM Main moved to a new LAN address and another computer now uses the old one.
- Steps: Shut down the new address, then the old address.
- Expected result: The new address is checked against the host key verified earlier. The old address is refused without connecting.
- Test: `tests/test_inference_client.py` shutdown refusal and host key alias.

## Report Partial Failure
- Input: One host reachable and the other unavailable or a service remains listening.
- Steps: Quit normally, attempt both hosts and collect results.
- Expected result: Reachable host is stopped, failure warning is shown and the per user report retains success and error details.
- Test: `tests/test_controller_flow.py` mixed results; `tests/test_inference_client.py` incomplete shutdown.

## Offline Diagnostics
- Input: UI smoke test or test cleanup with model servers running independently.
- Steps: Quit diagnostic app with remote shutdown disabled.
- Expected result: No remote shutdown is requested.

## Next Session
- Input: Services stopped by the preceding app session.
- Steps: Restart services manually, open app, prepare models.
- Expected result: App can reconnect. Automatic startup is outside this change.

## Physical Mac Verification
- Input: Both Macs with Qwen 9B and Whisper small prepared; Main also running cached Kev 0.8B on MLX.
- Steps: On 2026-11-04 execute the real desktop main, schedule the control window close, read the shutdown report and verify remaining processes and listening ports.
- Expected result: Application exit code 0, both hosts report no remaining processes or listeners, no errors.
- Observed result: Passed from source and rebuilt Windows EXE. Each run stopped 5 Main processes and 4 Node processes. Both returned exit code 0 with empty remaining processes, listeners and errors. An independent SSH lsof check also found none of ports 8765, 18765 or 11434 listening.
