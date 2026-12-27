> Archived 2026-10-29: The shared server selector was replaced by independent role settings. Replaced by [Desktop Workflow](../../../testing/test-cases/desktop/40-desktop-workflow.md).

# AI Server Selection

## AI Server Selection Scenarios
- Design: [AI Server Selection](../../design/30-ai-server-selection.md#representative-scenario)

### Start From Default Server
- Input: `default`가 LLM-Main인 서버 파일을 `KTA_AI_SERVERS`로 지정
- Steps: 컨트롤러 생성 → `load_server_profiles()` → 시작 서버로 클라이언트 생성
- Expected result: `server_name`은 LLM-Main, 요청 대상은 LLM-Main 주소
- Test: `test_controller_flow.py` → `test_servers_file_sets_initial_server`; `test_inference_client.py` → `test_reads_model_lab_servers_and_default`, `test_first_server_is_default_when_unset`

### Switch Server
- Input: LLM-Main 사용 중 컨트롤 창에서 LLM-Node 선택
- Steps: `select_server()` → `retarget()` → LLM·STT 준비 → 모델 목록 조회
- Expected result: 요청 대상과 토큰이 LLM-Node로 바뀌고, 모델 목록이 LLM-Node 기준으로 갱신되며, 전환 잠금이 풀린다
- Test: `test_controller_flow.py` → `test_select_server_retargets_and_reloads_catalog`; `test_inference_client.py` → `test_retarget_changes_url_and_token`

### Refuse Switch While Busy
- Input: 모델 전환, 마이크 테스트 또는 실시간 듣기 중에 다른 서버 선택
- Steps: `select_server()`가 바쁜 상태를 확인
- Expected result: 오류 문구를 표시하고 콤보가 이전 서버로 돌아가며, 요청 대상은 바뀌지 않는다
- Test: `test_controller_flow.py` → `test_select_server_is_refused_while_models_switch`

### Invalid Server File
- Input: 목록에 없는 `default` 또는 `token`이 빠진 서버
- Steps: `load_server_profiles()`
- Expected result: `ValueError`로 앱 시작을 멈춘다
- Test: `test_inference_client.py` → `test_rejects_unknown_default_and_missing_token`

### Fix to 16GB After Comparison
- Input: 32GB(LLM-Main)에서 모델을 비교한 결과 품질 차이가 없음
- Steps: 서버 파일의 `default`를 LLM-Node로 바꾸고 앱을 다시 실행
- Expected result: 앱이 처음부터 LLM-Node로 연결되고, 서버 선택 콤보에 LLM-Node가 표시된다
