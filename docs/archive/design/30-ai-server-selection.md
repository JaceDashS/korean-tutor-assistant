> Archived 2026-10-29: The shared server selector was replaced by independent role settings. Replaced by [Desktop Workflow](../../design/desktop/40-desktop-workflow.md).

# AI Server Selection

- [Specification](../specs/30-ai-server-selection.md)
- [Architecture](../../architecture/10-overview.md)
- [Scenarios](../testing/scenarios/30-ai-server-selection.md)

## Server Profiles
- Input: `KTA_AI_SERVERS` 경로의 JSON. `servers`는 표시 이름별 `url`과 `token`, 선택 키 `default`는 시작 서버 이름
- Output: `ServerProfile(name, url, token)` 목록과 시작 서버 이름
- Code: `src/korean_tutor_assistant/inference/client.py` → `ServerProfile`, `load_server_profiles()`
- 빈 `servers`, 문자열이 아닌 `url`·`token`, 목록에 없는 `default`는 `ValueError`로 시작을 멈춘다.

## Client Retargeting
- Input: 새 서버의 URL과 토큰
- Output: 이후 요청의 대상 변경
- Code: `src/korean_tutor_assistant/inference/client.py` → `InferenceClient.retarget()`
- 컨트롤러의 `RemoteLlmEngine`과 `RemoteSttEngine`은 같은 `InferenceClient`를 공유하므로 한 번의 `retarget`으로 함께 바뀐다. URL 검증은 생성자와 같은 규칙을 쓴다.

## Server Switch
- Input: 컨트롤 창에서 고른 서버 이름
- Output: `server_changed(name)`, 새 서버의 `model_catalog_ready(catalog)`, LLM·STT 상태 문구
- Code: `src/korean_tutor_assistant/controller.py` → `Controller.__init__()`, `Controller.select_server()`; `src/korean_tutor_assistant/ui/control.py` → `ControlWindow.set_servers()`, `set_server()`, `server_selected`; `src/korean_tutor_assistant/app.py` → `_wire()`, `main()`
- Steps: 같은 서버이거나 모르는 이름이면 무시한다. 바쁜 상태(듣기, 마이크 테스트, 모델 전환)면 `models_error`를 보내고 `server_changed(이전 이름)`으로 콤보를 되돌린다. 아니면 `reset()` → `retarget()` → LLM 워커에서 `warm_up()`, `stt.load()`, `models()` 순서로 실행하고 결과 목록을 보낸다.
- 전환 중에는 `models_busy(True)`로 서버·모델 콤보와 버튼을 잠근다. 실패하면 대상은 새 서버로 남고 `llm_error`에 서버 이름과 원인을 표시한다. 다시 다른 서버를 고를 수 있다.

```mermaid
flowchart LR
  A["server_selected"] --> B{"바쁜 상태?"}
  B -- "예" --> C["models_error + 이전 서버로 되돌림"]
  B -- "아니요" --> D["reset + retarget"]
  D --> E["warm_up, stt.load, models"]
  E --> F["model_catalog_ready"]
```

## Representative Scenario
- Input: LLM-Main으로 시작한 앱에서 LLM-Node 선택
- Steps: `select_server("LLM-Node")` → `retarget("http://192.168.0.150:8765", token)` → 준비와 목록 조회
- Expected result: `ai_client.url`이 LLM-Node 주소가 되고 `model_catalog_ready`가 한 번 발생한다
- All scenarios: [AI Server Selection Scenarios](../testing/scenarios/30-ai-server-selection.md#ai-server-selection-scenarios)
