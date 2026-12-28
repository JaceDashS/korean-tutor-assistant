# Glossary

## Pipeline Preset
- Definition: 음성 인식·응답 필요 판단·답변 생성의 모델과 사용 여부를 고르는 실험용 실행 설정. 컴퓨터와 인증 정보는 프리셋 변경 시 유지한다.
- Code: `PipelineSettings`, `apply_preset`, `SetupPanel`
- Related: [Desktop Workflow](specs/desktop/40-desktop-workflow.md)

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
- Definition: AI 서버 하나의 표시 이름, URL, 토큰. 서버 목록 JSON의 `servers` 항목 하나에 해당하며, 앱의 역할별 연결 설정으로 가져온다.
- Code: `ServerProfile`, `load_server_profiles()`, `KTA_AI_SERVERS`
- Avoid: "호스트"와 섞어 쓰지 않는다. 앱 화면에서는 "서버"라고 부른다.
- Related: [Desktop Workflow](specs/desktop/40-desktop-workflow.md)

## Runtime
각 Mac의 로컬 Python 가상환경과 Ollama 실행 파일. 공유 소스와 분리한다.

## Decode Throughput
- Definition: 모델이 생성 완료 상태에서 출력한 토큰 수를 생성 시간으로 나눈 값.
- Code: Ollama `eval_count`, `eval_duration`
- Avoid: 전체 요청 지연과 같은 의미로 사용하지 않는다.
- Related: [Model Structure Experiment](design/inference/10-mac-model-lab.md#model-structure-experiment)

## Prompt Processing
- Definition: 출력 토큰을 만들기 전에 입력 토큰을 모델이 처리하는 단계.
- Code: Ollama `prompt_eval_count`, `prompt_eval_duration`
- Notes: 흔히 prefill이라고 부른다. 첫 출력 지연에는 모델 적재와 요청 처리도 포함될 수 있다.
- Related: [Model Structure Experiment](design/inference/10-mac-model-lab.md#model-structure-experiment)

## Desktop Theme
- Definition: 컨트롤 창에 적용하는 라이트 또는 다크 색상과 사용자별 저장된 선택. 통화 오버레이의 대비 배경과 구분한다.
- Code: `THEMES`, `apply_theme`, `load_theme`, `save_theme`
- Related: [Desktop Appearance](design/desktop/40-desktop-workflow.md#desktop-appearance)

## Service Shutdown
- Definition: 정상 앱 종료 시 구성된 원격 컴퓨터의 프로젝트 모델과 서버 프로세스를 함께 종료하는 동작. 모델 파일 삭제나 컴퓨터 종료와 구분한다.
- Code: `shutdown_host`, `Controller.shutdown`
- Related: [Service Shutdown](design/inference/50-service-shutdown.md)

## Idle Shutdown
- Definition: 한 Mac의 프로젝트 서버를 1시간 이상 쓰지 않으면 그 Mac에서 스스로 모두 내리는 동작. 앱을 닫을 때의 Service Shutdown과 구분한다.
- Code: `IdleWatch`, `mark_use`, `KTA_IDLE_MINUTES`
- Avoid: Ollama의 `keep_alive`(모델만 해제하고 서버는 남긴다)와 섞어 쓰지 않는다.
- Related: [Idle Shutdown](design/inference/60-idle-shutdown.md)

## Server Start
- Definition: 사용자가 앱의 버튼으로 필요한 Mac 서버를 켜는 동작. 모델 적재만 하는 모델 준비와 구분한다.
- Code: `start_servers`, `START_TOOLS`
- Related: [Server Start](design/inference/70-server-start.md)

## App Computer
- Definition: 화면, 마이크·루프백 캡처, 녹음과 대화 상태를 관리하는 컴퓨터.
- Code: Controller, RemoteLlmEngine, RemoteSttEngine.

## AI Computer
- Definition: LAN 요청으로 Qwen·Whisper 추론과 공식 지식 검색을 수행하는 컴퓨터.
- Code: InferenceService, create_server.

## Inference API
- Definition: 토큰으로 인증하는 버전 1 HTTP 인터페이스. 최근 대화 맥락은 매 요청에 전달하고 서버에는 세션 상태를 저장하지 않는다.
- Code: `inference/server.py`의 `Handler`. 경로 목록은 [LAN Deployment](guides/20-lan-deployment.md#api-and-errors)에 있다.

## Partial Transcript
- Definition: 발화 종료 전 누적한 음성을 전사한 임시 결과. 최종 결과에서 대화 상태를 한 번 갱신한다.
- Code: MicTestTask, Controller.submit_partial.

## Memory Guide
- Definition: OS 예약 4GB와 LLM·STT 모델별 추정량을 합친 설정 검증 기준. 전체 메모리에 추가 안전 여유 1GB를 남긴다. 실측 피크나 GPU VRAM을 보장하지 않는다.
- Code: ServerSettings.estimated_memory, ModelOption.memory_gb.

## Virtual Audio Input
- Definition: macOS에서 통화 출력음을 입력 장치로 전달하는 별도 오디오 장치. 내 마이크와 다른 입력으로 선택한다.
- Code: audio.devices.counterpart, KTA_LOOPBACK_DEVICE.

## LLM Request Channel
- Definition: 앱이 AI 서버에 보내는 LLM 요청의 종류(judge, answer, suggestions, reply). 같은 채널의 새 요청이 오면 이전 결과를 버린다. 질문 답변(answer)은 대기 중인 제안·시뮬레이션 응답을 함께 무효화한다.
- Code: `LLM_CHANNELS`, `Controller._run_llm(channel=...)`, `Controller._invalidate_llm`.
- Avoid: "요청 ID"(채널 구분 없는 단일 번호를 뜻하던 이전 방식).

## Keyword Slot
- Definition: 제안 하나가 담는 짧은 대화 방향(예: "무슨 음식", "다음 계획"). 화면에는 핵심어로 표시하고, 내 발화와는 슬롯의 대조 표현으로 맞춘다.
- Code: `Suggestion.text`, `Suggestion.intent`, `Suggestion.match_terms`.
- Avoid: "제안 문장"(초기 설계의 완성 문장형 제안과 구분).

## Example Input
- Definition: 상대가 한 말로 처리하는, 눌러서 보내는 예시 문장. 말하거나 듣지 않고 답변과 제안을 시험한다.
- Code: `EXAMPLES`, `ControlWindow.list_examples`.
- Avoid: "프리셋"(모델 실행 설정을 뜻한다).

## Response Time
- Definition: 상대 발화가 텍스트로 들어온 때부터 답이 화면에 나올 때까지의 시간. 음성 인식 시간은 빼고, 판단과 생성, 대기 시간을 나눠 보인다.
- Code: `ResponseTiming`, `Controller.timing_changed`.

## Live Listening
- Definition: 상대 입력(루프백·가상 입력)과 내 마이크를 계속 캡처해 발화가 끝날 때마다 전사하는 모드. 컨트롤 창 토글로 켜고 끈다.
- Code: `LiveListener`, `Controller.start_listening`, `ControlWindow.btn_listen`.
- Avoid: "마이크 테스트"(개발자 모드의 한 발화 전사와 구분).

## Speech Segmentation
- Definition: 연속 오디오에서 소리 크기와 적응형 소음 바닥으로 한 발화의 시작과 끝을 찾는 처리. 진행 중에는 최근 구간으로 부분 구간을 만든다.
- Code: `UtteranceSegmenter`, `Segment`.
- Avoid: "VAD 모델"(현재는 모델을 쓰지 않는다).

## Transcription Queue
- Definition: 발화 구간을 STT 워커 하나로 보내는 우선순위 큐. 상대 최종 > 상대 부분 > 내 최종 순이며, 오래된 부분 구간은 새 구간이 대신한다.
- Code: `TranscriptionQueue`, `job_priority`.
