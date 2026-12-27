# Server Start

## Contract
- Input: `PipelineSettings`의 역할별 주소와 판단 모델 사용 여부.
- Output: 실패한 Mac의 주소와 이유. 비어 있으면 모두 켜졌다.
- Code: `src/korean_tutor_assistant/inference/lifecycle.py`의 `required_services`가 Mac별 서버를 정하고, `start_servers`가 `start_host`를 동시에 호출한다. `START_TOOLS`는 Mac에서 실행되는 코드다. `MacInSession`은 Neural Desk 세션 중임을 뜻한다.
- Code: `src/korean_tutor_assistant/controller.py`의 `prepare_pipeline(start_servers=True)`가 서버를 켠 뒤 역할별로 준비한다. `src/korean_tutor_assistant/ui/setup.py`의 `start_requested`, `show_starting`이 버튼과 안내를 맡는다.
- 켜는 판단 모델은 `src/korean_tutor_assistant/config.py`의 `JUDGE_RUN`이다.

## Steps
1. [Service Shutdown](50-service-shutdown.md)과 같은 SSH 확인을 거쳐 Mac의 로컬 Python에 프로그램을 보낸다.
2. 프로그램은 설치된 패키지에서 공유 소스의 `scripts/run_mac.sh`를 찾는다. 공유 폴더가 없으면 실패를 알린다.
3. 꺼진 서버를 새 세션으로 분리해 띄우고 출력은 런타임의 `logs`에 쓴다. 다른 프로그램이 포트를 쓰면 건드리지 않고 실패로 알린다.
4. 포트가 열릴 때까지 최대 4분 기다린다. 먼저 끝난 서버는 로그의 마지막 줄을 이유로 알린다.
5. 결과를 돌려주고 접속이 끝난다. 서버가 접속의 출력을 물려받지 않으므로 접속을 붙들지 않는다.

```mermaid
flowchart LR
 A["Button"] --> B{"Neural Desk session?"}
 B -- Yes --> C["Show reason"]
 B -- No --> D["Start missing servers"]
 D --> E["Ports open"]
 E --> F["SSH closes"]
 F --> G["Prepare models"]
```

## Example
- Input: Main은 Neural Desk 세션 중이고 Node는 비어 있다.
- Steps: 버튼을 누른다.
- Expected result: Node의 생성 모델은 준비되고, 판단 역할에는 세션이 끝난 뒤 다시 시도하라는 안내가 나온다.

- [Specification](../../specs/inference/70-server-start.md)
- [Architecture](../../architecture/10-overview.md)
- [Test Cases](../../testing/test-cases/inference/70-server-start.md)
