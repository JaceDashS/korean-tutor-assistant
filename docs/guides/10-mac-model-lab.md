# Mac Model Lab

## Setup
공유 프로젝트의 실제 SMB 마운트를 확인하고 프로젝트 루트에서 bash scripts/setup_mac.sh를 실행한다. Python과 모델 파일은 Mac 로컬에 보관한다. Ollama 0.40.11과 uv 0.13.5를 사용한다. API 토큰은 런타임의 api-token 파일에서 읽으며 출력하지 않는다.

## Commands
```sh
bash scripts/setup_mac.sh
bash scripts/run_mac.sh ollama
bash scripts/run_mac.sh pull qwen3.5:9b
bash scripts/run_mac.sh judge jaredpalmer/kev-4b
bash scripts/run_mac.sh api
```

평소에는 앱의 시작 준비에서 Mac 서버 켜고 모델 준비를 누른다. 필요한 서버만 켜고 SSH 접속을 바로 끊는다.

직접 켤 때는 서버를 접속과 분리하고 SSH를 닫는다. 접속이 남아 있으면 서버가 꺼진 뒤에도 Neural Desk가 그 Mac을 계속 사용 중으로 본다.

```sh
LOGS="$HOME/Library/Application Support/korean-tutor-assistant/logs"
nohup bash scripts/run_mac.sh ollama >>"$LOGS/ollama.log" 2>&1 </dev/null &
exit
```

`judge`는 Kev가 설치된 Mac에서만 실행하며 출력은 런타임의 `logs/judge.log`에 쌓인다. scripts/start_mac.py는 API만 켜므로 Ollama와 Kev는 위 명령으로 따로 켠다.

## Idle Shutdown
서버를 켜면 감시가 함께 시작되어 30분 이상 쓰지 않은 Mac의 서버를 모두 내린다. 기록은 런타임의 `logs/idle-watch.log`에 있다. 시간을 바꾸려면 그 Mac에서 처음 켜는 서버 명령 앞에 `KTA_IDLE_MINUTES=60`을 붙인다. 0이면 자동 종료를 끈다. 내려간 뒤에는 위 명령으로 다시 켠다. Neural Desk 세션 중에는 운영자 SSH가 막히므로 세션이 끝난 뒤 켠다. [Idle Shutdown](../design/inference/60-idle-shutdown.md)

## Example
- Input: Python이 없는 Mac
- Steps: setup 스크립트 실행 후 Ollama 시작과 모델 다운로드, API 시작
- Expected result: 인증된 health 응답

- [Design](../design/inference/10-mac-model-lab.md)

## Model Testing
인증 설정 JSON의 servers 객체는 표시 이름별 url과 token을 갖는다. 토큰은 로그나 화면에 표시하지 않는다. scripts/start_mac.py는 첫 인자로 설정 파일 경로를 받아 해당 Mac의 토큰을 저장하고 API를 시작한다.

```text
python scripts/model_lab.py --config CONFIG --output RESULTS --port 8770
python scripts/model_lab.py --config CONFIG --output RESULTS --server SERVER --model qwen3.5:9b
```

브라우저에서 http://127.0.0.1:8770/ 를 열어 서버와 설치된 모델을 선택한다. 입력 테스트 또는 20개 입력 비교를 실행하면 JSON 결과가 RESULTS에 저장된다. 결과에는 실제 출력이 있으므로 개인정보가 없는 테스트 문장을 사용한다. 프로세스는 수동 시작이며 재부팅 복원은 검증 범위가 아니다.

## Reviewing Results
결과는 페이지를 다시 열어도 표시된다. 각 입력을 펼쳐 실제 제안을 확인하고 품질을 맞음, 부분, 틀림으로 선택하면 저장된다. 기본은 미검토이며 자동 JSON 형식 성공률은 한국어 정확도를 뜻하지 않는다. 4B는 9B와 8B가 2초 목표를 넘은 후 추가한 속도 비교 후보다.
