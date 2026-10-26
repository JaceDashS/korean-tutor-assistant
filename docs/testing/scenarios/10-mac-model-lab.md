# Mac Model Lab

- [Design](../../design/10-mac-model-lab.md)

## Shared Runtime
- Input: 공유 소스와 Python이 없는 Mac 두 대
- Steps: 마운트 확인 후 설치 스크립트 실행
- Expected result: 각 호스트 로컬 런타임 생성, 공유 Windows 가상환경 보존

## Model Comparison
- Input: 체크인은 몇 시에 하나요 및 동일 한국어 20개 입력
- Steps: UI에서 서버와 모델 선택 후 반복 측정
- Expected result: 모델별 출력, 첫 출력 지연, 전체 지연, 처리량 기록; 오류와 미검토 품질은 명시

## Authentication
- Input: 토큰 없는 API 요청
- Steps: health 호출
- Expected result: HTTP 401

## Streaming Measurements
- Input: 두 조각의 정상 stream 및 done이 없는 잘린 stream
- Steps: MeasuredEngine이 stream을 읽고 타이밍 수집
- Expected result: 정상 응답은 첫 출력과 처리량 기록; 잘린 응답은 오류
- Test: tests/test_ollama_engine.py test_measured_engine_stream_and_incomplete_response

## Candidate Memory Guard
- Input: 16GB와 32GB 서버에서 35B 선택
- Steps: ServerSettings.validate 호출
- Expected result: 16GB는 차단, 32GB는 가이드 내 허용
- Test: scripts/test_platform_models.py test_new_candidates_respect_host_memory

## Browser Controls
- Input: 데스크톱 1100px 및 모바일 390px 화면
- Steps: UI 로드와 서버 전환
- Expected result: JS 오류 없음, 가로 넘침 없음, 미설치 상태는 안내 및 테스트 비활성화

## Saved Quality Review
- Input: 저장된 결과의 품질 선택을 부분으로 변경
- Steps: 저장 후 페이지 새로고침, 이어 미검토로 복원
- Expected result: 선택한 값이 유지되고 복원 저장도 정상, 브라우저 오류 없음

## Model Change During Measurement
- Input: 요청의 expected_model이 현재 모델과 다름
- Steps: 잠금 획득 후 모델 일치 검사
- Expected result: 추론을 시작하지 않고 오류, 잘못된 모델명으로 성공 기록하지 않음

## Invalid Model JSON
- Input: 제안 JSON이 아닌 모델 출력
- Steps: MeasuredEngine과 기존 파서 실행
- Expected result: 원문 및 오류가 보존되며 성공 지연 통계에서 제외
- Test: tests/test_ollama_engine.py test_benchmark_preserves_invalid_model_output_as_failure

## Review Path Validation
- Input: 잘못된 결과 ID와 음수 index 또는 진행 중 결과
- Steps: Lab.call에 품질 판정 요청
- Expected result: 저장을 거부하고 완료된 정상 결과만 수정
- Test: scripts/test_lan_inference.py ModelLabReviewTests
