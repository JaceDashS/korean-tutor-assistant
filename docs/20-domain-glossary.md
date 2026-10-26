# Domain Glossary

## App Computer
- Definition: 화면, 마이크·루프백 캡처, 녹음과 대화 상태를 관리하는 컴퓨터.
- Code: Controller, RemoteLlmEngine, RemoteSttEngine.

## AI Computer
- Definition: LAN 요청으로 Qwen·Whisper 추론과 공식 지식 검색을 수행하는 컴퓨터.
- Code: InferenceService, create_server.

## Inference API
- Definition: 토큰으로 인증하는 버전 1 HTTP 인터페이스. 최근 대화 맥락은 매 요청에 전달하고 서버에는 세션 상태를 저장하지 않는다.
- Code: /v1/llm, /v1/stt, /v1/prepare, /health.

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
- Definition: 앱이 AI 서버에 보내는 LLM 요청의 종류(answer, suggestions, reply). 같은 채널의 새 요청이 오면 이전 결과를 버린다. 질문 답변(answer)은 대기 중인 제안·시뮬레이션 응답을 함께 무효화한다.
- Code: `LLM_CHANNELS`, `Controller._run_llm(channel=...)`, `Controller._invalidate_llm`.
- Avoid: "요청 ID"(채널 구분 없는 단일 번호를 뜻하던 이전 방식).

## Keyword Slot
- Definition: 제안 하나가 담는 짧은 대화 방향(예: "무슨 음식", "다음 계획"). 화면에는 핵심어로 표시하고, 내 발화와는 슬롯의 대조 표현으로 맞춘다.
- Code: `Suggestion.text`, `Suggestion.intent`, `Suggestion.match_terms`.
- Avoid: "제안 문장"(초기 설계의 완성 문장형 제안과 구분).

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
