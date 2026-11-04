# Glossary

## Pipeline Preset
- Definition: 음성 인식·응답 필요 판단·답변 생성의 모델과 사용 여부를 고르는 실험용 실행 설정. 컴퓨터와 인증 정보는 프리셋 변경 시 유지한다.
- Code: `PipelineSettings`, `apply_preset`, `SetupPanel`
- Related: [Desktop Workflow](specs/40-desktop-workflow.md)

## Signal Check
- Definition: 선택한 입력 장치의 신호 크기를 dBFS와 미터로 확인하는 기능. 전사, 녹음 파일 저장 또는 모델 호출을 하지 않는다.
- Code: `SignalMonitor`, `signal_levels`

## Judge
- Definition: 한국어 질문에 대한 답변과 후속 대화 제안의 필요 여부를 각각 판정하는 모델. 발화 선택 매칭과 구분한다.
- Code: `JudgeClient`, `QUESTIONS`

## Model Lab
Mac 서버와 모델을 선택하고 동일 입력의 응답과 측정 결과를 비교하는 브라우저 도구.

## First Output Latency
요청 전송부터 첫 비어 있지 않은 응답 조각까지의 클라이언트 실측 시간. 전체 생성 지연과 구분한다.

## Server Profile
- Definition: 앱이 고를 수 있는 AI 서버 하나의 표시 이름, URL, 토큰. 서버 목록 JSON의 `servers` 항목 하나에 해당한다.
- Code: `ServerProfile`, `load_server_profiles()`, `KTA_AI_SERVERS`
- Avoid: "호스트"와 섞어 쓰지 않는다. 앱 화면에서는 "서버"라고 부른다.
- Related: [AI Server Selection](specs/40-desktop-workflow.md)

## Runtime
각 Mac의 로컬 Python 가상환경과 Ollama 실행 파일. 공유 소스와 분리한다.

## Decode Throughput
- Definition: 모델이 생성 완료 상태에서 출력한 토큰 수를 생성 시간으로 나눈 값.
- Code: Ollama `eval_count`, `eval_duration`
- Avoid: 전체 요청 지연과 같은 의미로 사용하지 않는다.
- Related: [Model Structure Experiment](design/10-mac-model-lab.md#model-structure-experiment)

## Prompt Processing
- Definition: 출력 토큰을 만들기 전에 입력 토큰을 모델이 처리하는 단계.
- Code: Ollama `prompt_eval_count`, `prompt_eval_duration`
- Notes: 흔히 prefill이라고 부른다. 첫 출력 지연에는 모델 적재와 요청 처리도 포함될 수 있다.
- Related: [Model Structure Experiment](design/10-mac-model-lab.md#model-structure-experiment)


## Desktop Theme
- Definition: 컨트롤 창에 적용하는 라이트 또는 다크 색상과 사용자별 저장된 선택. 통화 오버레이의 대비 배경과 구분한다.
- Code: `THEMES`, `apply_theme`, `load_theme`, `save_theme`
- Related: [Desktop Appearance](design/40-desktop-workflow.md#desktop-appearance)

## Service Shutdown
- Definition: 정상 앱 종료 시 구성된 원격 컴퓨터의 프로젝트 모델과 서버 프로세스를 함께 종료하는 동작. 모델 파일 삭제나 컴퓨터 종료와 구분한다.
- Code: `shutdown_host`, `Controller.shutdown`
- Related: [Service Shutdown](design/50-service-shutdown.md)
