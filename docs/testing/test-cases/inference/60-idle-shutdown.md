# Idle Shutdown Test Cases

- [Design](../../../design/inference/60-idle-shutdown.md)

## Stop After Idle Period
- Input: 추론 API를 켠 지 10분 뒤 마지막 요청을 보냈다.
- Steps: 69분과 70분에 점검한다.
- Expected result: 69분에는 유지하고 70분에 종료한다.
- Test: `tests/test_idle_watch.py` → `test_stops_only_after_the_full_idle_period`; 실제 프로세스는 `test_real_server_process_is_stopped_when_idle`(macOS와 Linux 전용)

## Old Record With New Server
- Input: 사용 기록이 10시간 전인 Mac에서 서버를 새로 켰다.
- Steps: 바로 점검하고 61분 뒤 다시 점검한다.
- Expected result: 바로는 유지하고, 쓰지 않은 채 61분이 지나면 종료한다.
- Test: `tests/test_idle_watch.py` → `test_old_use_record_does_not_stop_a_new_server`

## Shared Mac Use
- Input: 같은 Mac에서 Kev만 쓰고 추론 API는 쉬고 있다.
- Steps: Kev의 마지막 요청에서 50분, 60분 뒤 점검한다.
- Expected result: 50분에는 둘 다 유지하고 60분에 둘 다 종료한다.
- Test: `tests/test_idle_watch.py` → `test_judge_use_keeps_every_server_on_the_mac`

## Unknown Judge Use
- Input: 로그 파일 없이 켠 Kev.
- Steps: 5시간 뒤 점검한다.
- Expected result: 종료하지 않고 경고를 한 번 남긴다.
- Test: `tests/test_idle_watch.py` → `test_judge_without_a_log_is_never_stopped`

## Model Load And Download
- Input: 60분보다 오래 걸리는 모델 내려받기 또는 새로 적재된 모델.
- Steps: 추론 요청 없이 점검한다.
- Expected result: 사용 중으로 보고 유지한다.
- Test: `tests/test_idle_watch.py` → `test_model_load_and_download_count_as_use`

## Status Queries
- Input: 상태 조회, 모델 목록 조회, 잘못된 토큰의 요청.
- Steps: 각각 요청한 뒤 사용 기록을 확인한다.
- Expected result: 기록이 생기지 않는다. 인증된 사용 알림과 생성 요청에만 생긴다.
- Test: `tests/test_idle_watch.py` → `test_only_authorized_work_counts_as_use`

## Lesson Without Requests
- Input: 수업에서 한동안 내 발화만 인식되고 서버 하나는 꺼져 있다.
- Steps: 발화를 연달아 처리한다.
- Expected result: 두 서버에 최대 1분에 한 번 사용을 알린다. 꺼진 서버가 있어도 나머지에 알리고 수업은 계속된다.
- Test: `tests/test_controller_flow.py` → `test_lesson_speech_reports_use_to_both_macs_at_most_once_a_minute`

## Unrelated Work
- Input: Neural Desk 세션의 모델 서버만 실행 중인 Mac.
- Steps: 점검한다.
- Expected result: 아무것도 종료하지 않고 감시를 끝낸다.
- Test: `tests/test_idle_watch.py` → `test_unrelated_processes_are_not_watched`

## Restart During Shutdown
- Input: 유휴 종료 직후 사용자가 서버를 다시 켠다.
- Steps: 감시가 다음 점검을 한다.
- Expected result: 감시가 이어서 새 서버를 지켜본다. 서버가 세 번 연속 없을 때만 끝난다.
- Test: `tests/test_idle_watch.py` → `test_run_ends_only_after_servers_stay_away`

## Default Limit
- Input: `KTA_IDLE_MINUTES`를 정하지 않은 Mac.
- Steps: 유휴 시간 설정을 읽는다.
- Expected result: 60분을 쓴다. 0은 자동 종료를 끄고, 음수나 숫자가 아닌 값은 거부한다.
- Test: `tests/test_idle_watch.py` → `test_idle_limit_is_validated`

## Physical Mac Check
- Input: `KTA_IDLE_MINUTES=2`로 켠 두 Mac의 서버.
- Steps: 준비 요청 후 기다리며 `logs/idle-watch.log`와 포트를 확인한다.
- Expected result: 2분 뒤 서버가 내려가고 포트가 닫힌다.
- Status: 미실행. SSH 접속으로 Neural Desk가 최대 60분간 막히므로 비어 있는 시간에 한다.
