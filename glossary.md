# 용어집

## 앱 컴퓨터
- Definition: 화면, 마이크·루프백 캡처, 녹음과 대화 상태를 관리하는 컴퓨터.
- Code: Controller, RemoteLlmEngine, RemoteSttEngine.

## AI 컴퓨터
- Definition: LAN 요청으로 Qwen·Whisper 추론과 공식 지식 검색을 수행하는 컴퓨터.
- Code: InferenceService, create_server.

## 추론 API
- Definition: 토큰으로 인증하는 버전 1 HTTP 인터페이스. 최근 대화 맥락은 매 요청에 전달하고 서버에는 세션 상태를 저장하지 않는다.
- Code: /v1/llm, /v1/stt, /v1/prepare, /health.

## 부분 전사
- Definition: 발화 종료 전 누적한 음성을 전사한 임시 결과. 최종 결과에서 대화 상태를 한 번 갱신한다.
- Code: MicTestTask, Controller.submit_partial.

## 메모리 가이드
- Definition: OS 예약 4GB와 LLM·STT 모델별 추정량을 합친 설정 검증 기준. 전체 메모리에 추가 안전 여유 1GB를 남긴다. 실측 피크나 GPU VRAM을 보장하지 않는다.
- Code: ServerSettings.estimated_memory, ModelOption.memory_gb.

## 가상 오디오 입력
- Definition: macOS에서 통화 출력음을 입력 장치로 전달하는 별도 오디오 장치. 내 마이크와 다른 입력으로 선택한다.
- Code: audio.devices.counterpart, KTA_LOOPBACK_DEVICE.

## LLM 요청 채널
- Definition: 앱이 AI 서버에 보내는 LLM 요청의 종류(answer, suggestions, reply). 같은 채널의 새 요청이 오면 이전 결과를 버린다. 질문 답변(answer)은 대기 중인 제안·시뮬레이션 응답을 함께 무효화한다.
- Code: `LLM_CHANNELS`, `Controller._run_llm(channel=...)`, `Controller._invalidate_llm`.
- Avoid: "요청 ID"(채널 구분 없는 단일 번호를 뜻하던 이전 방식).

## 핵심어 슬롯
- Definition: 제안 하나가 담는 짧은 대화 방향(예: "무슨 음식", "다음 계획"). 화면에는 핵심어로 표시하고, 내 발화와는 슬롯의 대조 표현으로 맞춘다.
- Code: `Suggestion.text`, `Suggestion.intent`, `Suggestion.match_terms`.
- Avoid: "제안 문장"(초기 설계의 완성 문장형 제안과 구분).
