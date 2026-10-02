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
