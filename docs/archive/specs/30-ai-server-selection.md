> Archived 2026-10-29: The shared server selector was replaced by independent role settings. Replaced by [Desktop Workflow](../../specs/desktop/40-desktop-workflow.md).

# AI Server Selection

앱은 설정 파일에 등록된 여러 AI 서버(예: 32GB Mac과 16GB Mac) 중 하나를 컨트롤 창에서 골라, 다시 실행하지 않고 전환한다. 32GB에서 여러 모델을 비교해 본 뒤 품질 차이가 없으면 16GB 서버를 시작 서버로 고정해 쓰는 운영을 지원한다.

- [Design](../design/30-ai-server-selection.md)
- [Scenarios](../testing/scenarios/30-ai-server-selection.md)

## Requirements
- 서버 목록은 Model Lab과 같은 형식의 JSON 파일에서 읽는다. 파일 경로는 `KTA_AI_SERVERS` 또는 `kta --ai-servers`로 지정한다.
- 파일의 `default`가 시작 서버다. 없으면 첫 서버를 쓴다. 파일이 지정되면 `KTA_AI_URL`·`KTA_AI_TOKEN`보다 우선한다.
- 파일이 없으면 서버 선택 줄을 숨기고 기존처럼 `KTA_AI_URL`·`KTA_AI_TOKEN`의 서버 하나만 쓴다.
- 서버를 바꾸면 대기 제안을 초기화하고, 새 서버의 LLM과 STT를 준비한 뒤 그 서버의 모델 목록과 현재 설정을 표시한다.
- 실시간 듣기, 마이크 테스트, 모델 전환 중에는 서버를 바꾸지 않고 선택을 이전 서버로 되돌린다.
- 마지막 선택은 저장하지 않는다. 고정할 서버는 파일의 `default`로 정한다.
- 토큰은 화면과 로그에 표시하지 않는다. 설정 파일은 버전 관리에 넣지 않는다.

## Example
- Input: `default`가 LLM-Main인 서버 파일로 앱 실행 후 컨트롤 창에서 LLM-Node 선택
- Steps: 대기 제안 초기화 → LLM-Node로 요청 대상 변경 → LLM·STT 준비 → 모델 목록 갱신
- Expected result: 모델 목록과 상태 줄이 LLM-Node 기준으로 바뀌고, 이후 제안과 답변은 LLM-Node가 생성
