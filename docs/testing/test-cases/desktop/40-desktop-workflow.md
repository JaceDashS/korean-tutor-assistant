# Desktop Workflow Scenarios

- [Design](../../../design/desktop/40-desktop-workflow.md)

## Signal Without Inference

- Input: 서버 토큰 없이 시작한 앱과 선택한 마이크 또는 출력 소리.
- Steps: 신호 테스트 시작, 소리 입력, 중지.
- Expected result: 미터만 반응한다. STT·판단·LLM 호출과 파일 저장이 없고 중지 시 장치를 해제한다.
- Test: `tests/test_live_listener.py`의 신호 모니터 테스트.

## Server Problem During Lesson
- Input: 수업 중 Mac 서버가 내려간 상태.
- Steps: 상대 발화로 요청을 보내고, 서버를 켠 뒤 다시 보낸다.
- Expected result: 수업 탭에 실패 이유와 서버를 켜는 방법이 나오고, 다음 성공에서 사라진다.
- Test: `tests/test_controller_flow.py` → `test_server_problem_is_explained_until_a_request_succeeds`; `tests/test_desktop_ui.py`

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
- Validation: [Standalone Guide](../../../guides/50-standalone-desktop.md).
- Verification: 2026-10-29 Windows 최종 EXE에서 세 탭, 실제 장치 9개, 포함 공식 자료, 시작 시 STT 미적재를 확인했다. 별도 진단의 공개 한국어 음성 8.94초는 CUDA float16으로 전사됐다. Windows UI Automation으로 실제 입력 테스트 시작과 중지 버튼도 확인했다. 원격 Kev와 Qwen이 함께 응답하는 실제 수업 통합 검증은 포함하지 않는다.

## Native Windows Devices

- Input: Windows 기본 USB 마이크와 기본 출력 루프백, 메모리에서 생성한 1초 테스트음.
- Steps: 각 장치를 따로 3초 확인하고 중지한다. 네트워크 접근은 테스트에서 금지한다.
- Expected result: 각 입력에서 측정 블록이 도착하고 오류 없이 중지한다. 테스트음은 상대 소리 미터에서 감지된다. 오디오 파일은 저장하지 않는다.
- Verification: MAIN-PC에서 마이크 55블록, 루프백 61블록, 양쪽 오류 0건과 스레드 중지를 2026-10-29 확인했다. 사용자 발화 전사의 정확도나 실제 수업 사이트까지 검증한 결과는 아니다.

## Missing Main Model Weights

- Input: 선택한 모델 가중치가 실행 컴퓨터의 캐시에 없는 상태. 실행 파일에는 주요 Whisper, Qwen, Kev 가중치가 없다. 보조 Silero VAD ONNX 약 1.25 MB만 포함되어 있다.
- Steps: 사용자가 모델 준비를 요청한다. 로컬 Whisper는 faster whisper의 다운로드 경로를 사용한다. Qwen 서버는 현재 설치된 모델 목록을 검사하며, Kev는 실행 중인 서버의 모델 목록을 검사한다.
- Expected result: 로컬 Whisper는 인터넷이 가능하면 모델을 다운로드하고 같은 사용자 캐시를 재사용한다. Qwen 미설치는 명시적 오류다. 현재 앱이 Qwen과 Kev의 설치나 서버 시작까지 자동 수행하지 않는다. SSH로 설치를 시작해도 모델 파일은 해당 실행 컴퓨터의 로컬 캐시에 저장한다.
- Verification: 2026-10-29 패키지 목록과 STT 생성자, 서버 configure 및 판단 prepare 코드를 확인했다. 이 사례의 빈 캐시 다운로드를 새로 실행한 검증은 아니다.


## Appearance Persistence

- Input: 새 사용자 설정 위치, 라이트 창, 편집 중인 모델 주소와 토큰.
- Steps: 다크 선택, 세 탭과 연결 펼침 확인, 창 종료 후 재생성, 라이트 전환 후 재생성.
- Expected result: 각 선택이 복원된다. 연결 편집 값과 모델 준비 상태가 전환으로 바뀌지 않는다. 설정 파일이 없거나 잘못된 경우 라이트로 열린다.
- Test: `tests/test_desktop_ui.py`의 `test_theme_persistence_and_save_failure`.
- [Design](../../../design/desktop/40-desktop-workflow.md#desktop-appearance)

## Appearance Save Failure

- Input: 라이트 창, 테마 저장 시 파일 쓰기 오류.
- Steps: 다크 선택 시도.
- Expected result: 오류 대화상자를 표시하고 선택기와 화면은 기존 라이트로 유지된다.
- Test: `tests/test_desktop_ui.py`의 `test_theme_persistence_and_save_failure`.

## Application Icon

- Input: 패키지의 7종 해상도 ICO와 새 EXE.
- Steps: 런타임 아이콘을 로드하고 EXE 아이콘 리소스를 검사한다. 라이트와 다크 화면에서 창 아이콘을 확인한다.
- Expected result: 남색 바탕과 청록 말풍선 및 한 글자가 표시되고 EXE에 아이콘 리소스가 포함된다.
- Validation: [Standalone Guide](../../../guides/50-standalone-desktop.md).

## Appearance Verification

- Verification date: 2026-10-29.
- Source validation: 전체 unittest 91개 통과. Qt 창 재생성으로 라이트와 다크 복원, 저장 실패 복구, 연결 편집 보존, 잘못된 설정의 라이트 복구를 확인했다.
- Visual validation: 두 테마의 시작 준비 및 다크 수업과 개발자 도구, 연결 펼침, 600 x 720 논리 픽셀 창을 렌더링하여 확인했다.
- Input: 두 테마와 남색 및 청록 아이콘.
- Steps: 전환 후 화면을 캡처하고 탭 및 좁은 창의 글자와 배경 대비를 확인한다.
- Expected result: 주요 조작과 문구를 읽을 수 있고 테마 선택기가 창 상단에 유지된다.

- Frozen validation: 새 Windows EXE를 Python 경로 없이 다른 작업 폴더에서 두 번 실행했다. 각각 light와 dark 저장값 복원, 세 탭, 런타임 아이콘, 포함 지식 자료, STT 미적재를 확인하고 두 화면을 검토했다. EXE의 RT ICON 7개가 소스 ICO의 PNG 데이터와 바이트 단위로 일치했다. 실제 작업 표시줄 아이콘의 육안 검사는 포함하지 않는다.

## Lesson On One Screen

- Input: 준비가 끝난 앱과 답변, 제안을 모두 내는 판단 및 생성 엔진.
- Steps: 수업 탭에서 예시를 누르고 답이 나온 뒤 2번 제안을 누른다. 이어서 답이 필요 없는 말, 판단 서버 오류, 새 대화를 차례로 확인한다.
- Expected result: 처리 중에는 시간이 흐르고, 끝나면 답변, 총 시간, 네 카드가 같은 화면에 나온다. 고른 카드만 표시된다. 답이 없으면 이유가 나오고, 서버 오류는 창 위쪽 상태에도 나온다. 새 대화는 모두 지운다.
- Test: `tests/test_desktop_ui.py`의 `test_lesson_shows_answer_time_and_choices_on_one_screen`.

## Hidden Voice Input

- Input: 새로 연 앱.
- Steps: 음성 관련 조작이 숨겨졌는지 보고, 개발자 도구에서 보이게 한 뒤 듣는 중에 다시 숨기려 한다.
- Expected result: 처음에는 듣기, 녹음, 입력 테스트가 보이지 않는다. 듣는 중에는 멈출 수 있도록 계속 보인다.
- Test: `tests/test_desktop_ui.py`의 `test_lesson_shows_answer_time_and_choices_on_one_screen`.

## Clicked Example Input

- Input: 예시 목록의 같은 문장을 두 번 누르고, 일본어 분류로 바꿔 다른 문장을 누른다.
- Steps: 각 클릭에서 보낸 신호와 입력칸 상태를 확인한다.
- Expected result: 클릭마다 대화를 비우고 상대 발화로 한 번만 보낸다. 분류를 바꾸면 해당 문장만 보인다. 개발자 시뮬레이션을 켠 때만 내 발화 입력칸이 열린다. 모델 준비 중에는 눌러도 보내지 않는다.
- Test: `tests/test_desktop_ui.py`의 `test_clicked_example_starts_a_new_conversation_every_time`.

## Example Coverage

- Input: `EXAMPLES`의 모든 문장.
- Steps: 개수, 중복, 분류별 개수와 언어를 확인한다.
- Expected result: 100개 이상이고 중복이 없다. 분류마다 3개 이상이며 한국어, 일본어, 영어 질문이 모두 있다.
- Test: `tests/test_presets.py`의 `test_examples_are_plentiful_and_unique`, `test_education_questions_exist_for_each_supported_language`.

## Response Time Breakdown

- Input: 판단이 답변과 제안을 모두 요구하고, 서버가 모델을 다시 불러온 발화.
- Steps: 판단, 답변, 제안이 차례로 끝날 때마다 표시를 확인한다.
- Expected result: 진행 중에는 현재 단계를, 끝나면 총 시간과 단계별 시간, 답변과 제안이 각각 표시된 시간, 모델을 다시 불러온 시간을 보인다. 초기화하면 지운다.
- Test: `tests/test_controller_flow.py`의 `test_response_time_covers_judge_answer_and_model_load`; 서버 값은 `scripts/test_lan_inference.py`의 `test_model_load_time_reaches_the_app`.

## Response Time Without Answer

- Input: 답이 필요 없는 말, 판단 서버 오류, 개발자 모드의 생성 오류, 요청을 보내지 않는 말.
- Steps: 각각 처리한 뒤 표시를 확인한다.
- Expected result: 필요 없는 말로 판단했음, 실패까지 걸린 시간, 가짜 응답임, 보낸 요청이 없음을 구분해 표시한다.
- Test: `tests/test_controller_flow.py`의 `test_response_time_names_silence_failure_and_mock`.

## Response Time After Newer Input

- Input: 처리 중인 발화가 있을 때 들어온 새 발화.
- Steps: 이전 결과가 늦게 도착한 뒤 새 결과가 나온다.
- Expected result: 이전 결과는 표시를 바꾸지 않는다. 새 발화의 시간에는 기다린 시간이 따로 보인다.
- Test: `tests/test_controller_flow.py`의 `test_late_result_does_not_change_the_time_of_a_newer_input`.
