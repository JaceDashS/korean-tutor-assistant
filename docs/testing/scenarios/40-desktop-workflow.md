# Desktop Workflow Scenarios

- [Design](../../design/40-desktop-workflow.md)

## Signal Without Inference

- Input: 서버 토큰 없이 시작한 앱과 선택한 마이크 또는 출력 소리.
- Steps: 신호 테스트 시작, 소리 입력, 중지.
- Expected result: 미터만 반응한다. STT·판단·LLM 호출과 파일 저장이 없고 중지 시 장치를 해제한다.
- Test: `tests/test_live_listener.py`의 신호 모니터 테스트.

## Independent Routing

- Input: 세 역할을 각각 다른 컴퓨터로 설정한 상태와 상대의 한국어 질문.
- Steps: 준비 후 전사, 판단, 생성 요청을 보낸다.
- Expected result: 요청이 역할별 대상에 도착한다. 판단의 답변만, 제안만, 둘 다, 없음 네 가지를 지원한다. 늦게 도착한 이전 판정은 폐기한다.
- Test: `tests/test_controller_flow.py`의 판단 라우팅 테스트, `tests/test_inference_client.py`의 판단 응답 검증.

## Preset Preserves Connections

- Input: 직접 수정한 주소와 토큰, 정확도 우선 프리셋.
- Steps: 빠른 반응 선택, 저장 후 재시작.
- Expected result: STT는 small이 되고 주소와 토큰은 유지된다. 저장한 설정이 다시 표시된다.
- Test: `tests/test_presets.py`의 연결 보존 및 저장 테스트.

## Busy Capture

- Input: 신호 테스트, 듣기, 녹음 또는 모델 준비가 실행 중인 앱.
- Steps: 충돌하는 입력 작업 또는 설정 변경을 시도한다.
- Expected result: 기존 작업은 유지되고 충돌 작업은 명시적으로 거부된다.
- Test: `tests/test_live_listener.py`의 `test_cannot_restart_while_previous_transcription_is_finishing`은 이전 전사 스레드가 종료되기 전 재시작을 거부하는지 확인한다.

## Frozen Launch

- Input: Python 경로를 제거한 환경, 다른 작업 폴더에서 실행하는 Windows EXE.
- Steps: `--smoke-test REPORT`로 실행하고 보고서와 화면을 확인한다.
- Expected result: frozen true, 세 탭 표시, 공식 자료 포함, 모델 미적재. GUI가 오류 없이 종료한다.
- Validation: [Standalone Guide](../../guides/50-standalone-desktop.md).
- Verification: 2026-10-29 Windows 최종 EXE에서 세 탭, 실제 장치 9개, 포함 공식 자료, 시작 시 STT 미적재를 확인했다. 별도 진단의 공개 한국어 음성 8.94초는 CUDA float16으로 전사됐다. Windows UI Automation으로 실제 입력 테스트 시작과 중지 버튼도 확인했다. 원격 Kev와 Qwen이 함께 응답하는 실제 수업 통합 검증은 포함하지 않는다.

## Native Windows Devices

- Input: Windows 기본 USB 마이크와 기본 출력 루프백, 메모리에서 생성한 1초 테스트음.
- Steps: 각 장치를 따로 3초 확인하고 중지한다. 네트워크 접근은 테스트에서 금지한다.
- Expected result: 각 입력에서 측정 블록이 도착하고 오류 없이 중지한다. 테스트음은 상대 소리 미터에서 감지된다. 오디오 파일은 저장하지 않는다.
- Verification: MAIN-PC에서 마이크 55블록, 루프백 61블록, 양쪽 오류 0건과 스레드 중지를 2026-10-29 확인했다. 사용자 발화 전사의 정확도나 실제 수업 사이트까지 검증한 결과는 아니다.
