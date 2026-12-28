# LAN Deployment

macOS/Windows 공용 배포와 모델 선택은 [플랫폼·모델 안내](30-models-and-platforms.md)를 참고한다.

## Roles and Data Flow

앱 컴퓨터는 GUI·오디오 캡처·녹음·대화 상태·선택 판정을 담당한다.
AI 컴퓨터는 Qwen(Ollama)·공식 지식 검색과 선택적인 원격 Whisper를 담당한다. 독립 실행 앱은 로컬 Whisper와 별도 Kev 판단 연결을 지원한다. 전체 원격 STT 선택 시 로컬 Whisper는 실행하지 않는다.

    앱 PC: 마이크/루프백 → 캡처 → 원격 STT → 전사/대화 상태
                                 ↓ LAN HTTP
    AI PC: 추론 API → Whisper 또는 Qwen + knowledge_base
                                 ↓ 결과
    앱 PC: 답변/제안 → 오버레이 → 내 발화/클릭 선택

원본 녹음은 앱 PC의 recordings/에 남는다. 서버는 요청 음성을 메모리에서 처리하고 저장하지 않는다.
최근 최대 6개 발화와 회피할 제안 의도를 요청마다 보내므로 서버에 대화 세션을 공유할 필요가 없다.
현재 마이크 테스트는 기존의 부분/최종 전사 경로를 원격 STT로 연결한다.
실시간 듣기는 마이크와 통화 루프백을 발화 단위로 선택한 STT에 보낸다. 시작 준비의 신호 테스트는 전사하지 않는다.

## AI Server Setup

두 컴퓨터에 저장소를 복사하고 프로젝트 루트에서 실행한다.
AI PC에는 knowledge_base/도 함께 있어야 한다. 저장소 실행은 editable 설치하고 배포 ZIP은 공식 자료가 포함된 wheel로 설치한다.

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-ai-windows-gpu.txt
ollama pull qwen2.5:3b-instruct-q4_K_M
$env:KTA_AI_TOKEN = '두-컴퓨터에-동일하게-설정할-충분히-긴-임의값'
.venv\Scripts\kta-ai.exe --host 0.0.0.0 --port 8765
~~~

Ollama는 AI PC에서 먼저 실행한다. 기본 주소는 http://127.0.0.1:11434 이다.
Whisper는 첫 준비 요청에 기본 small(또는 선택한 모델)을 적재하며 캐시에 없으면 모델을 내려받는다.
Windows 방화벽에서 사설 LAN의 앱 PC 주소에 대해 TCP 8765 접근을 허용한다.
Ollama 포트 11434는 LAN에 공개할 필요가 없다.
AI PC의 IPv4 주소는 ipconfig로 확인하고 DHCP 예약으로 고정하는 편이 좋다.

## App Setup

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-app.txt
$env:KTA_AI_URL = 'http://192.168.0.10:8765'
$env:KTA_AI_TOKEN = '두-컴퓨터에-동일하게-설정할-충분히-긴-임의값'
.venv\Scripts\python.exe scripts\check_env.py --role app
.venv\Scripts\kta.exe
~~~

192.168.0.10은 실제 AI PC 주소로 바꾼다. kta --ai-url로 주소를 지정할 수도 있다.
서버 목록 JSON은 servers 객체의 컴퓨터별 url, token과 선택적인 default 이름을 갖는다. KTA_AI_SERVERS는 사용자 저장 설정이 없는 첫 실행의 생성 서버 초기값이다. 현재 앱에서는 [역할별 연결 설정](50-standalone-desktop.md)으로 컴퓨터와 모델을 고르고 저장한다.
토큰을 버전 관리 파일에 넣지 않는다. 환경 변수는 해당 PowerShell 세션에만 유지된다.
로컬 STT는 앱 안에서 실행한다. 생성과 판단을 같은 PC에서 개발할 때는 각 서버를 별도로 실행한다.

## Configuration

| 변수 | 실행 위치 | 기본값 |
| --- | --- | --- |
| KTA_AI_URL | 앱 | http://127.0.0.1:8765 |
| KTA_AI_SERVERS | 앱 | 없음 (서버 목록 JSON, 지정 시 KTA_AI_URL·KTA_AI_TOKEN보다 우선) |
| KTA_AI_TOKEN | 양쪽 | 필수, 서버는 16자 이상 |
| KTA_AI_TIMEOUT | 앱 | 120초. 역할별 연결 설정을 쓰는 앱은 30초로 고정 |
| KTA_OLLAMA_URL | AI | http://127.0.0.1:11434 |
| KTA_IDLE_MINUTES | AI (Mac) | 60, 0이면 유휴 자동 종료 안 함 |
| KTA_STT_DEVICE | AI | auto (Mac CPU, Windows 장치 탐지) |
| KTA_STT_COMPUTE_TYPE | AI | auto (GPU float16, CPU int8) |

CPU 개발 환경은 AI PC에서 KTA_STT_DEVICE=cpu, KTA_STT_COMPUTE_TYPE=int8로 설정한다.
서버 기본 바인딩은 localhost이며 LAN 사용은 --host로 명시한다.
토큰 인증은 접근을 제한하지만 HTTP는 암호화하지 않는다. 이 구성은 신뢰할 수 있는 사설 LAN용이다.

## API and Errors

모든 엔드포인트에 Authorization: Bearer <token>이 필요하다.
응답은 api_version=1을 포함한다.

| 경로 | 메서드 | 기능 |
| --- | --- | --- |
| /health | GET | 서비스 응답과 모델 준비 여부 |
| /v1/prepare | POST | llm 또는 stt 모델 준비 |
| /v1/llm | POST | answer, suggestions, reply. 응답의 load_seconds는 모델을 다시 불러온 시간(초) |
| /v1/models | GET | 설치 모델·추천 목록·서버 설정 |
| /v1/config | POST | LLM/STT 모델 전환 |
| /v1/activity | POST | 추론 없이 사용 중임을 알림 |
| /v1/benchmark | POST | [측정 요청](../api/10-model-benchmark.md) |
| /v1/stt | POST | base64로 인코딩한 little-endian float32 mono 16kHz 음성 전사 |

최대 요청 크기는 3MB, 음성은 최대 30초다. 모델별 잠금으로 중복 적재와 동시 추론을 막고,
서버는 최대 8개 연결만 처리한다. 초과 연결은 503을 반환한다.
LLM 준비 요청은 매번 모델 적재를 확인한다. Ollama가 2분 뒤 모델을 내려도 다시 준비하면 첫 응답 전에 적재된다.
서버 준비 상태는 마지막 성공을 나타내며 /health 자체가 실제 모델 추론을 검사하지는 않는다.
연결 실패·타임아웃은 화면에 오류를 표시하고 다음 입력에서 다시 연결한다.
개발자 시뮬레이션을 켠 경우에만 기존 목업 응답을 허용한다.
부분 전사는 누적 음성을 다시 전송하는 방식으로, 증분 스트리밍이나 자동 재전송은 사용하지 않는다.

## Validation and Follow Up

앱 PC: scripts/check_env.py --role app으로 오디오 장치와 LAN API를 검사한다.
AI PC: scripts/check_env.py --role ai --full로 GPU·Whisper·Ollama를 검사한다.
마이크 테스트는 개발자 도구에서 음성 입력 기능 보이기와 개발자 시뮬레이션을 켠 뒤 발화하여 부분·최종 전사와 선택 표시를 확인한다.
실제 두 PC의 지연시간과 모델 동시 상주 VRAM은 해당 하드웨어에서 측정해야 한다.
실시간 듣기는 구현되어 있으며 실제 통화 장치 검증, 증분 스트리밍, 요청 취소는 후속 과제다. Mac 모델별 지연 비교는 [Model Lab](10-mac-model-lab.md)에서 실행한다.
