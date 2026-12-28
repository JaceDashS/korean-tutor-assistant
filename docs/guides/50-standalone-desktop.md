# Standalone Desktop

## Run

Windows x64에서 `KoreanTutorAssistant.exe`를 실행한다. Python 설치는 필요하지 않다. 첫 실행은 포함된 런타임을 임시 폴더에 풀기 때문에 시간이 걸릴 수 있다. EXE는 서명되지 않았다.

1. 시작 준비에서 프리셋을 선택한다. 정확도 우선은 turbo, 빠른 반응은 small, 판단 모델 없이는 기존 규칙을 사용한다. 모두 실험용이다.
2. 음성 입력은 평소에 숨겨져 있다. 쓰려면 개발자 도구에서 음성 입력 기능 보이기를 켠다. 내 마이크와 상대 소리 장치를 고르고 입력 테스트를 시작한다. 말하거나 상대 소리를 재생해 미터를 확인하고 중지한다. 이 단계는 저장과 추론을 하지 않는다.
3. 모델별 컴퓨터와 연결 설정을 펼친다. 각 역할의 컴퓨터, 주소, 모델과 토큰을 입력한다. STT 주소 `local`은 현재 앱 컴퓨터를 뜻한다. 원격 STT는 `http://주소:8765`와 서버 토큰을 사용한다.
4. 기존 서버 목록 JSON을 가져오면 이름이 맞는 생성·STT 서버의 주소와 토큰을 채운다. 판단 서버의 인증 토큰은 별도로 입력한다.
5. Mac 서버 켜고 모델 준비를 누른다. 서버가 이미 켜져 있으면 설정 저장 및 모델 준비만 눌러도 된다. 창 위쪽이 준비 완료로 바뀌면 수업 탭에서 시작한다.

내 마이크는 실제 마이크, 상대 소리는 수업 앱이 사용하는 출력 장치의 루프백을 고른다. 레벨 미터 반응은 음성 인식 성공을 의미하지 않는다. dBFS는 디지털 신호 크기이며 주변 소음이나 음악도 반응한다.

## Try Without Speaking

모델 준비가 끝나면 수업 탭 왼쪽에서 문장을 누른다. 상대가 그 말을 한 것처럼 처리해 오른쪽과 통화 오버레이에 답변이나 제안을 표시한다. 제안은 어느 쪽에서 눌러도 된다. 분류를 고르면 해당 문장만 보인다. 누를 때마다 새 대화로 시작한다.

응답 칸 위쪽에 누른 때부터 답이 나올 때까지의 시간이 크게 나온다. 예: `1.9초`, `판단 0.3초 · 답변 생성 1.6초 · 모델을 다시 불러온 1.0초 포함`. 모델은 2분간 쓰지 않으면 서버 메모리에서 내려가므로, 순수한 응답 시간을 보려면 같은 예시를 이어서 한 번 더 누른다.

## Appearance

창 상단의 테마에서 라이트 또는 다크를 선택한다. 선택은 즉시 저장되며 다음 실행에도 유지된다. 연결 설정 저장 및 모델 준비를 누를 필요가 없다. 최초 실행은 라이트다. 통화 오버레이는 배경 대비를 위해 기존 어두운 색을 유지한다.

예시 입력은 라이트 상태의 앱이다. 다크 선택 후 종료하고 다시 실행하면 다크로 열린다. EXE와 창에는 남색 및 청록의 한 말풍선 아이콘이 표시된다.

## Computers

Mac의 현재 주소는 `src/korean_tutor_assistant/config.py` 한 곳에서 관리한다. 주소가 바뀌면 이 값을 고치고, 이미 저장한 앱 설정은 화면에서 컴퓨터를 다시 선택해 갱신한다.

| Role | Initial computer | Connection | Model |
| --- | --- | --- | --- |
| STT | MAIN-PC | local | large-v3-turbo |
| Judge | LLM-Main 32GB | authenticated Kev at port 18765 | kev-latest alias for Kev 4B |
| Generation | LLM-Node 16GB | authenticated kta ai at port 8765 | qwen3.5:9b |

판단 서버는 기존 Kev의 `/v1/models`와 `/v1/systemone`을 제공해야 한다. 모델 별칭은 서버의 모델 목록과 일치시킨다. 기존 Mac 추론 서버는 [LAN Deployment](20-lan-deployment.md)를 따른다. 앱은 버튼을 누를 때만 두 Mac에 설치된 서버를 켠다. 컴퓨터를 부팅하거나 서버를 설치하지는 않는다. 판단 서버가 꺼져 있으면 준비 오류를 표시한다. 판단 모델 없이 프리셋은 서버 한 대를 줄이지만 질문 누락이 더 많았다.

로컬 Whisper는 NVIDIA CUDA가 있으면 float16, 없으면 CPU int8로 실행한다. CUDA 런타임은 EXE에 포함하지만 NVIDIA 드라이버와 모델 가중치는 포함하지 않는다. 캐시가 없는 모델은 준비 시 인터넷 다운로드가 필요하다. 메모리 부족 시 빠른 반응 프리셋을 선택하고 다시 준비한다.

## Settings

설정과 토큰은 `%LOCALAPPDATA%/KoreanTutorAssistant/settings.private.json`, 로그는 같은 폴더의 `logs`, 명시적으로 시작한 녹음은 `recordings`에 저장한다. `KTA_USER_DIR`로 위치를 바꿀 수 있다. 인증 정보가 들어 있으므로 사용자 설정 파일을 배포하거나 공유하지 않는다. 배포 EXE에는 이 파일이 포함되지 않는다.

기존 `KTA_AI_SERVERS` 또는 `KTA_AI_URL`은 저장 설정이 없는 첫 실행의 생성 서버 초기값으로 읽는다. 이후에는 사용자 설정을 사용한다. 기존 공통 서버 선택 UI 대신 각 역할별 설정을 사용한다.

## Build

Windows에서 프로젝트 가상 환경으로 실행한다.

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-app.txt -r requirements-ai-windows-gpu.txt -r requirements-build.txt
.venv/Scripts/python.exe scripts/build_desktop.py
```

아이콘을 수정할 때는 먼저 `.venv/Scripts/python.exe scripts/generate_app_icon.py`로 SVG와 PNG 및 ICO를 다시 만든다.

산출물은 `dist/windows/KoreanTutorAssistant.exe`, `START-HERE.md`, `licenses/`, `build-manifest.json`이다. 라이선스 파일도 함께 배포한다. 빌드 스크립트는 PyInstaller 6.22.0을 사용한다. 다른 OS의 독립 실행 바이너리는 해당 OS에서 별도로 빌드해야 한다.

## Example

- Input: Python이 PATH에 없는 Windows PC와 배포 EXE.
- Steps: EXE를 실행하고 입력 테스트만 시작한다.
- Expected result: 모델 서버 연결 없이 UI와 신호 확인을 사용할 수 있다. 모델 준비를 누르기 전에는 모델을 적재하지 않는다.

- [Requirements](../specs/desktop/40-desktop-workflow.md)
- [Design](../design/desktop/40-desktop-workflow.md)

## Closing The App
제어 창을 닫으면 로컬 모델과 구성된 두 Mac의 프로젝트 Ollama, 추론 API, Kev 서버를 종료한다. 기존 사용자 OpenSSH, SSH 키 llm_main 및 llm_node, 검증된 known hosts와 Mac 로컬 Python 런타임이 필요하다. 실패하면 경고가 표시된다. 실행 전부터 켜져 있던 서버도 종료한다. 모델 파일은 보존하며 다음 사용 전 시작 준비의 버튼으로 다시 켠다. Neural Desk 세션 중에는 이미 서버가 정리된 상태이므로 경고 없이 종료한다. 강제 종료나 네트워크 단절에서는 원격 종료가 보장되지 않는다. [Service Shutdown](../design/inference/50-service-shutdown.md)

앱을 열어 둔 채 1시간 이상 쓰지 않아도 두 Mac의 서버는 자동으로 내려간다. 이때 수업을 다시 시작하면 수업 탭에 서버 문제와 해결 방법이 나온다. 시작 준비에서 Mac 서버 켜고 모델 준비를 누른다. Neural Desk 세션 중이면 켤 수 없다고 표시한다. [Idle Shutdown](../design/inference/60-idle-shutdown.md)

예: 서버와 모델이 준비된 앱에서 제어 창을 닫는다. 원격 종료와 검증을 수행하고 앱이 종료된다. 다음에는 [Mac Commands](10-mac-model-lab.md#commands)로 서버를 시작한다.
