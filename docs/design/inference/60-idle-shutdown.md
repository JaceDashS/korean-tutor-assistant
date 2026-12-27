# Idle Shutdown

## Contract
- Input: 이 Mac의 프로세스 목록, `last-use` 파일의 수정 시각, Kev 요청 로그의 수정 시각, `KTA_IDLE_MINUTES`.
- Output: 유휴 시간이 지나면 프로젝트 서버 종료, `logs/idle-watch.log`의 기록.
- Code: `src/korean_tutor_assistant/inference/idle_watch.py`의 `IdleWatch.check`가 한 번 점검하고 `run`이 1분마다 반복한다. `main`은 파일 잠금으로 Mac마다 하나만 실행한다. `mark_use`, `idle_minutes`, `request_log_time`, `log_paths`는 사용 기록과 설정, 로그 확인을 맡는다.
- Code: `src/korean_tutor_assistant/inference/lifecycle.py`의 `PROCESS_TOOLS`는 앱 종료와 유휴 종료가 함께 쓰는 프로세스 선별 및 종료 코드다.
- Code: `scripts/run_mac.sh`는 `ollama`, `judge`, `api`를 띄울 때마다 감시를 함께 시작한다. 서버의 자식이 아니므로 서버와 함께 종료되지 않는다.

## Use Signals

| 대상 | 사용으로 보는 기준 |
| --- | --- |
| 추론 API | 인증된 POST 요청의 시작과 끝. `inference/server.py`가 `last-use`를 갱신한다 |
| Kev | 요청마다 한 줄씩 쌓이는 로그 파일의 수정 시각 |
| Ollama | 새로 뜬 모델 프로세스와 진행 중인 `pull` |
| 수업 중인 앱 | `Controller._report_use`가 발화 인식 시 최대 1분에 한 번 생성 서버의 `/v1/activity`와 Kev의 모델 목록을 호출한다 |

새로 나타난 서버는 그 시점을 사용으로 본다. 따라서 어제의 기록 때문에 막 켠 서버가 내려가지 않는다. Kev의 로그 파일을 찾지 못하면 사용 여부를 알 수 없으므로 내리지 않고 경고를 남긴다. `scripts/run_mac.sh judge`로 켜면 로그가 항상 있다.

```mermaid
flowchart TD
 A["Server start"] --> B["One watcher per Mac"]
 B --> C{"Project servers running?"}
 C -- "No, 3 checks in a row" --> D["Watcher exits"]
 C -- Yes --> E{"Unused for 60 minutes?"}
 E -- No --> F["Wait 1 minute"]
 F --> C
 E -- Yes --> G["Stop all project servers"]
 G --> F
```

## Sharing With Neural Desk

기본 시간은 Neural Desk와 같은 60분이다. Neural Desk는 입력이 60분 없으면 유휴로 보고, 운영자의 사용 기록도 60분 유지한다. 그래서 두 앱 모두 1시간 쓰지 않으면 비운다는 규칙으로 설명할 수 있다.

Neural Desk는 세션을 시작할 때 이 프로젝트의 서버와 감시를 포함한 운영자 프로세스를 끝낸다. 감시는 launchd에 등록하지 않으므로 그때 되살아나지 않는다. Neural Desk는 운영자의 SSH 접속이나 CPU 사용을 마지막으로 본 뒤 60분 동안 Mac을 운영자 사용 중으로 표시한다. 그래서 유휴 종료 직후에도 표시가 한동안 남을 수 있다. 감시를 PC의 SSH가 아니라 Mac에서 실행하는 이유도 접속 자체가 사용으로 잡히기 때문이다.

## Example
- Input: 추론 API를 14:00까지 쓰고, 같은 Mac의 Kev를 14:10까지 썼다.
- Steps: 15:00 점검에서 Kev 기준 50분이므로 유지한다. 15:10 점검에서 모두 60분 이상이므로 종료한다.
- Expected result: 두 서버와 Ollama가 함께 내려가고, 감시는 3분 뒤 끝난다.

- [Specification](../../specs/inference/60-idle-shutdown.md)
- [Service Shutdown](50-service-shutdown.md)
- [Architecture](../../architecture/10-overview.md)
- [Test Cases](../../testing/test-cases/inference/60-idle-shutdown.md)
