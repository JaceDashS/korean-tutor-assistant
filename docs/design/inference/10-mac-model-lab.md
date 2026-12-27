# Mac Model Lab

## Runtime
- Input: 공유 프로젝트 경로와 Mac 사용자 홈
- Output: 사용자 로컬 Python 3.12 가상환경, Ollama와 AI 의존성
- Code: scripts/setup_mac.sh; scripts/run_mac.sh
- Python 환경은 SMB의 Windows .venv를 사용하지 않는다. Ollama는 루프백에 한정하며 프로젝트 API는 토큰 인증을 사용한다.

## Interfaces
- Existing modules: inference/server.py의 InferenceService와 create_server, inference/client.py의 InferenceClient, llm/ollama_engine.py의 OllamaEngine.
- Model Lab과 benchmark의 추가 경로는 구현과 함께 갱신한다.

## Example
- Input: Mac에서 bash scripts/setup_mac.sh
- Steps: 고정 버전 uv와 Ollama 다운로드, Ollama 체크섬 확인, Python과 AI 의존성 설치
- Expected result: Runtime ready; 권한이 필요한 시스템 설치 없음

- [Specification](../../specs/inference/10-mac-model-lab.md)
- [Architecture](../../architecture/10-overview.md)
- [Scenarios](../../testing/test-cases/inference/10-mac-model-lab.md)

## Measurement
- Input: 서버 설정과 한국어 발화
- Output: 실제 제안, 원본 JSON, 첫 출력 지연, 전체 지연, 토큰 처리량, resident model digest와 size 및 size_vram, 250ms 호스트 메모리 샘플과 swap
- Code: inference/benchmark.py의 MeasuredEngine, MemorySampler, measure, summarize; scripts/model_lab.py의 Lab.call, main; scripts/start_mac.py의 main
- API: server.py의 Handler는 POST /v1/benchmark를 인증 후 measure로 전달한다.
- Lock: 기존 llm_lock과 stt_lock으로 구성 변경 및 추론을 직렬화한다. 다른 프로세스의 Ollama 직접 사용은 통제하지 않는다.
- 첫 출력은 stream의 첫 비어 있지 않은 response 조각이다. 전체 지연은 생성과 앱 후처리 및 메모리 샘플 종료까지 포함한다. GPU 메모리는 Ollama resident size_vram이고 호스트 메모리는 전체 앱을 포함한 샘플 최대값이며 정확한 allocator peak가 아니다.
- 워밍업은 별도 기록하며 STT small을 먼저 적재한다. 한국어 품질은 unreviewed로 저장하고 자동 JSON 형식 검사를 정확도로 해석하지 않는다.

## Model Structure Experiment
- Input: 같은 32GB Mac에 설치된 `qwen3.5:9b`와 `qwen3.6:35b`, 약 100개와 1000개의 입력 토큰을 갖는 합성 프롬프트
- Output: `/api/show`의 아키텍처·가중치 형식·양자화·runner 메타데이터, `/api/generate`의 `eval_count`, `eval_duration`, `prompt_eval_count`, `prompt_eval_duration`, 호스트 메모리와 swap
- Related code: `src/korean_tutor_assistant/inference/benchmark.py`의 `MemorySampler`; `src/korean_tutor_assistant/llm/ollama_engine.py`의 `OllamaEngine._generate`; Ollama `/api/show`, `/api/generate`, `/api/ps`
- Steps: 모델을 하나씩 워밍업하고 256개 출력 토큰을 세 번 측정한다. 이어서 101개와 1001개 입력 토큰을 각각 세 번 측정하며 매 요청의 첫 토큰을 바꿔 동일 프롬프트 캐시 재사용을 피한다. `eval_count / eval_duration`은 출력 생성량, `prompt_eval_count / prompt_eval_duration`은 입력 처리량으로 계산한다.
- Interpretation: 동일 호스트와 runner에서 얻은 배포 조합 비교다. 활성 가중치의 실제 메모리 전송량은 측정하지 않으므로 토큰 처리량만으로 메모리 대역폭을 확정하지 않는다.
- Scenario: 입력: 32GB Mac, 두 설치 모델, 101개와 1001개 입력 토큰. 단계: 모델 메타데이터 확인 → 모델마다 256개 출력 토큰을 세 번 생성 → 입력 길이별 처리 시간을 세 번 측정. 결과: 출력·입력 토큰 수와 시간이 따로 기록되고, 반복 프롬프트 캐시가 섞이지 않는다. [Model Structure Experiment Scenario](../../testing/test-cases/inference/10-mac-model-lab.md#model-structure-experiment)

## Review Storage
Model Lab의 GET /api/results는 저장된 완료 결과를 반환한다. POST /api/test의 action review는 숫자 결과 ID, index, rating을 받아 correct, partial, incorrect, unreviewed 중 하나를 저장한다. 비공개 서버 토큰은 브라우저에 보내지 않는다. JSON 저장은 동일 디렉터리의 partial 파일을 원자적으로 교체한다. 예상 모델이 다른 요청은 실패 처리하여 다른 사용자의 모델 전환을 잘못된 모델명으로 기록하지 않는다.

## Candidate Catalog
settings.py의 LLM_OPTIONS에 qwen3.5:4b, qwen3.5:9b, qwen3.6:35b를 추가한다. 메모리 가이드는 각각 5.5, 9, 25GB이고 기존 OS 4GB 및 안전 여유 1GB 검증을 유지한다. 이는 실측 피크가 아닌 구성 검사다. ollama_engine.py의 _generate는 qwen3.6에도 think=false를 전달한다.

## Packaging
scripts/build_distribution.py는 기존 wheel 및 역할별 ZIP을 만들며 이동한 guides 문서의 경로를 번들에도 유지한다. 새 공개 런타임 모듈 benchmark.py는 setuptools 패키지 검색으로 wheel에 포함된다. setup과 Model Lab 스크립트는 공유 프로젝트에서 실행한다.

## Local HTTP Interface
scripts/model_lab.py의 Handler는 GET /를 UI, GET /api/servers를 표시 이름 목록, GET /api/results를 완료 결과 목록으로 제공한다. POST /api/test는 Lab.call로 전달한다. send는 UTF8 JSON 또는 HTML을 반환하며 valid_host는 루프백 Host를 확인한다. 쓰기는 JSON Content Type, 같은 Origin, 최대 64000바이트를 요구한다. 토큰은 서버 측 설정에서만 읽는다.

측정 파서 실패는 원본 출력과 error를 함께 보존하며 summarize는 이를 성공 지연에서 제외하고 실패 수에 포함한다. Windows CLI stdout은 UTF8로 설정한다. 셸 스크립트는 .gitattributes로 LF를 고정한다.
