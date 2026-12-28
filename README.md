# Korean Tutor Assistant

화상통화의 상대 음성과 내 마이크를 분리해 처리하고, 답변과 대화 제안을 화면에 표시하는
한국어 튜터 오버레이입니다.

## Standalone Desktop

Windows 독립 실행 앱은 `scripts/build_desktop.py`로 빌드합니다. Python 없이 EXE를 실행하고,
시작 준비에서 세 프리셋, 모델별 컴퓨터·주소·인증 정보, 음성 입력 장치를 설정합니다.
신호 테스트는 저장이나 추론 없이 소리 입력만 확인합니다. 모델 준비는 버튼으로 명시적으로 시작합니다.
[독립 실행 앱 안내](docs/guides/50-standalone-desktop.md)를 참고하세요.

## LAN Deployment

앱 PC는 화면·캡처·녹음을 담당하고 AI PC는 Qwen·Whisper·지식 검색을 담당합니다.
앱 PC에는 requirements-app.txt, AI PC에는 requirements-ai.txt를 설치합니다.
[설치·실행·통신 구조](docs/guides/20-lan-deployment.md)를 따라 AI 서버를 먼저 시작하고
앱에 KTA_AI_URL과 양쪽에 같은 KTA_AI_TOKEN을 설정하세요.

## Platforms and Models

소스 앱과 AI 서버는 macOS/Windows 실행 경로를 지원합니다. 독립 EXE는 Windows용입니다.
앱 기본 프리셋은 로컬 Whisper turbo, Main의 Kev 4B, Node의 Qwen 3.5 9B이며 실험용입니다.
서버 단독 기본값은 16GB 메모리 가이드의 Qwen 3B + Whisper small입니다.
[플랫폼·모델 선택·배포 ZIP 안내](docs/guides/30-models-and-platforms.md)를 참고하세요.
Mac 통화 녹음은 가상 오디오 입력과 마이크 권한 설정이 필요합니다.

## Environment Checks

```powershell
.venv\Scripts\python.exe scripts\check_env.py --role app
```

AI 컴퓨터에서는 `--role ai --full`로 GPU와 실제 STT 모델을 확인합니다.

## Recording

음성 입력은 평소에 숨겨져 있습니다. 개발자 도구에서 `음성 입력 기능 보이기`를 켜면 나오는 수업 탭의 `대화 녹음 시작` 버튼으로 녹음을 명시적으로 시작합니다. 녹음 중지 시
사용자 앱 데이터의 `recordings/session-*/` 아래에 상대 루프백 `them.wav`, 내 마이크 `me.wav`, 세션 정보
`manifest.json`이 저장됩니다. 기본값은 녹음하지 않는 상태입니다.

## Developer Simulation

수업 탭 왼쪽에서 예시 문장을 누르면 상대가 그 말을 한 것으로 처리하고, 오른쪽에 답변과 제안, 걸린 시간을 표시합니다.
개발자 시뮬레이션을 켜면 예시로 대화를 시작한 뒤
`내 발화` 입력창에 직접 문장을 입력합니다. 입력 문장은 오버레이의 1~3번 제안과
대조되며, 일치하지 않으면 4번 `그 외`로 선택되는 애니메이션이 표시됩니다.

`개발자 시뮬레이션 켜기`를 선택한 동안에만 상대 응답을 Qwen으로 자동 생성합니다. 자동 생성된 상대 문장은 컨트롤 창 전사에만 추가하고,
반투명 오버레이에는 그 응답을 숨긴 채 다음 선택지만 표시합니다. 옵션은 기본으로
꺼져 있습니다.

상대가 “두음법칙이 뭐예요?”처럼 규칙명을 직접 말하지 않아도, “왜 같이를 가치처럼
발음해요?”, “왜 국물이 궁물처럼 들려요?” 같은 질문에서 대상 단어와 발음 변화를
찾습니다. knowledge_base/pronunciation_rules.json의 변화 인덱스가 구개음화·비음화·
연음·유음화·경음화·두음 법칙 등을 먼저 찾고, Qwen은 공식 근거를 쉬운 설명으로
바꿉니다. 관련 규칙을 찾지 못한 경우에는 공식 Markdown 자료를 키워드로 검색합니다.
추론 서버 단독 기본값은 LLM `qwen2.5:3b-instruct-q4_K_M`과 STT `small`이며, 앱은 역할별 프리셋을 사용합니다.
앱의 설정 저장 및 모델 준비 버튼으로 역할별 모델을 준비합니다.
로컬 STT를 선택하면 앱 프로세스에 Whisper만 적재합니다. 텍스트 시뮬레이션은
STT를 건너뛰어 선택한 생성 모델을 호출합니다. LAN 연결이나 추론에 실패하면 오류를 표시합니다. 개발자 시뮬레이션을 켠 경우에만
화면 검증을 위해 `mock_engine`으로 대체합니다. 개발자 마이크 테스트의 부분·최종 전사는 선택한 STT를 사용합니다.
실시간 듣기는 상대와 마이크 음성을 발화 단위로 전사합니다. 실제 통화 장치별 임계값 조정은 별도 검증이 필요합니다.

## Mac Servers

앱을 닫거나 서버를 1시간 이상 쓰지 않으면 Mac의 모델 서버가 내려갑니다. 다시 쓰려면 직접 켭니다.
[Mac 서버 실행과 유휴 종료](docs/guides/10-mac-model-lab.md#idle-shutdown)를 참고하세요.

## Model Lab

Mac 모델 서버와 비교 UI는 [Model Lab 안내](docs/guides/10-mac-model-lab.md)를 참고하세요.
모델별 실제 측정 결과와 한계는 [벤치마크](docs/benchmarks/10-mac-model-lab.md)에 기록합니다.
