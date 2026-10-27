# Glossary

## Model Lab
Mac 서버와 모델을 선택하고 동일 입력의 응답과 측정 결과를 비교하는 브라우저 도구.

## First Output Latency
요청 전송부터 첫 비어 있지 않은 응답 조각까지의 클라이언트 실측 시간. 전체 생성 지연과 구분한다.

## Server Profile
- Definition: 앱이 고를 수 있는 AI 서버 하나의 표시 이름, URL, 토큰. 서버 목록 JSON의 `servers` 항목 하나에 해당한다.
- Code: `ServerProfile`, `load_server_profiles()`, `KTA_AI_SERVERS`
- Avoid: "호스트"와 섞어 쓰지 않는다. 앱 화면에서는 "서버"라고 부른다.
- Related: [AI Server Selection](specs/30-ai-server-selection.md)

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
