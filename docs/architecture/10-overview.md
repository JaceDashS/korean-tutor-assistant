# Overview

공유 프로젝트의 scripts/setup_mac.sh와 scripts/run_mac.sh는 각 Mac의 로컬 런타임을 사용한다. 인증된 inference/server.py가 Ollama와 Whisper를 호출한다. Model Lab은 MAIN PC의 루프백 웹 서버에서 설정된 서버만 호출한다.

앱도 같은 인증 API를 호출한다. 서버 목록 파일이 있으면 컨트롤 창에서 고른 서버 하나에만 요청을 보낸다([AI Server Selection](../design/30-ai-server-selection.md)).

```mermaid
flowchart LR
 A["Model Lab"] --> B["Authenticated inference API"]
 E["App (selected server)"] --> B
 B --> C["Mac local Ollama"]
 B --> D["Mac local Whisper"]
```

## Example
- Input: 사용자가 Mac과 설치된 모델 선택
- Steps: 모델 목록 조회 후 구성 변경과 추론 요청
- Expected result: 해당 Mac의 응답과 측정값 표시
