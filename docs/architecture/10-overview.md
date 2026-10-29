# Overview

공유 프로젝트의 scripts/setup_mac.sh와 scripts/run_mac.sh는 각 Mac의 로컬 런타임을 사용한다. 인증된 inference/server.py가 Ollama와 Whisper를 호출한다. Model Lab은 MAIN PC의 루프백 웹 서버에서 설정된 서버만 호출한다.

독립 실행 앱은 음성 인식·판단·생성 연결을 각각 가진다. 기본 STT는 앱 내 로컬 Whisper, 판단은 별도 Kev 서버, 생성은 인증된 추론 API다. 모델은 사용자가 준비를 요청할 때만 적재한다. 신호 미터는 추론 파이프라인과 독립적이다([Desktop Workflow](../design/40-desktop-workflow.md)). 기존 공통 서버 선택 메서드는 호환 API로 유지한다.

```mermaid
flowchart LR
 A["Model Lab"] --> B["Authenticated inference API"]
 E["Desktop app"] --> B
 E --> F["Local Whisper or remote STT"]
 E --> G["Authenticated Kev judge"]
 E --> H["Audio signal meter"]
 B --> C["Mac local Ollama"]
 B --> D["Mac local Whisper"]
```

테마 계층 `ui/appearance.py`는 컨트롤 창의 팔레트 및 사용자 테마 저장을 담당한다. 모델 파이프라인 설정과 분리되어 있다. 동일한 패키지 아이콘을 런타임과 EXE 빌드에서 사용한다.

## Example
- Input: 사용자가 Mac과 설치된 모델 선택
- Steps: 모델 목록 조회 후 구성 변경과 추론 요청
- Expected result: 해당 Mac의 응답과 측정값 표시
