# Server Start Test Cases

- [Design](../../../design/inference/70-server-start.md)

## Start And Release Connection
- Input: 서버가 꺼진 Mac.
- Steps: 서버를 켜고, 한 번 더 켠 뒤 종료한다.
- Expected result: 켜기 명령이 끝나 접속이 닫혀도 서버는 응답한다. 두 번째에는 새로 띄우지 않는다.
- Test: `tests/test_mac_servers.py` → `test_start_is_repeatable_and_stop_ends_it`(macOS와 Linux 전용)

## Neural Desk Session
- Input: 다른 사람이 Neural Desk 세션을 쓰는 Mac.
- Steps: 서버를 켠다. 앱을 종료한다.
- Expected result: 켜기는 세션 안내와 함께 실패한다. 종료는 경고 없이 끝난다.
- Test: `tests/test_mac_servers.py` → `test_neural_desk_session_blocks_start_but_not_exit`

## Partial Failure
- Input: 한 Mac만 켤 수 없다.
- Steps: 버튼을 누른다.
- Expected result: 그 Mac의 역할에만 이유가 나오고 나머지는 준비 완료다.
- Test: `tests/test_controller_flow.py` → `test_start_failure_is_shown_only_for_roles_on_that_mac`

## Server Stops During Startup
- Input: 토큰 파일이 없어 바로 끝나는 추론 API.
- Steps: 서버를 켠다.
- Expected result: 기다리지 않고 로그의 마지막 줄을 이유로 알린다.
- Test: `tests/test_mac_servers.py` → `test_early_exit_reports_the_last_log_line`(macOS와 Linux 전용)

## Port In Use
- Input: 다른 프로그램이 추론 API 포트를 쓰는 Mac.
- Steps: 서버를 켠다.
- Expected result: 아무것도 띄우거나 종료하지 않고 실패로 알린다.
- Test: `tests/test_mac_servers.py` → `test_another_program_on_the_port_is_left_alone`(macOS와 Linux 전용)

## Missing Shared Folder
- Input: 공유 폴더가 연결되지 않은 Mac.
- Steps: 서버를 켠다.
- Expected result: 공유 폴더를 확인하라는 이유를 표시한다.
- Test: `tests/test_mac_servers.py` → `test_missing_shared_source_is_reported`(macOS와 Linux 전용)
