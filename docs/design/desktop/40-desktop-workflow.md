# Desktop Workflow

## Independent Engines

- Input: `PipelineSettings`의 역할별 `Endpoint`, 장치 ID, 프리셋.
- Output: 각각의 엔진, 준비 상태, 답변 및 제안 또는 명시적 오류.
- Code: `src/korean_tutor_assistant/workspace.py`의 `Endpoint`, `PipelineSettings.validate`, `save`, `load`, `user_directory`, `apply_preset`, `PRESET_LABELS`는 사용자 경로, 검증, 원자적 저장, 초기값과 세 프리셋을 담당한다. 토큰은 객체 문자열 표현에서 제외한다.
- Code: `src/korean_tutor_assistant/controller.py`의 `Controller.configure_pipeline`, `prepare_pipeline`은 연결 할당과 실제 준비를 분리한다. 생성 서버에는 LLM 모델만, 원격 STT 서버에는 STT 모델만 구성 요청한다. 로컬 STT는 지연 생성한 `FasterWhisperEngine`이다. 준비 실패 시 듣기를 차단하고 역할별 오류를 표시한다.
- Code: `src/korean_tutor_assistant/inference/judge.py`의 `JudgeClient.prepare`, `classify`, `QUESTIONS`는 Kev의 `/v1/models`, `/v1/systemone`을 사용한다. 기존 영어 지시문과 임계값 answer 0.548, suggest 0.455를 유지한다. 오류를 규칙 판정 성공으로 대체하지 않는다. 개발자 시뮬레이션의 기존 목업 정책만 유지한다.
- `src/korean_tutor_assistant/tasks.py`의 `Task`와 `Controller._start_task`가 모든 모델 요청을 워커에서 실행하고 결과를 신호로 돌려준다.
- 판단은 워커에서 실행하고 요청 세대로 오래된 결과를 무효화한다. 둘 다 필요하면 답변과 제안을 별도 생성한다. `ui/overlay.py`의 `show_suggestions(answer_text=...)`가 같은 발화의 답변도 유지한다.

```mermaid
flowchart LR
 A[Audio] --> B[Selected STT]
 B --> C[Selected judge or rules]
 C --> D[Selected generation server]
 D --> E[Answer and suggestions]
```

- 요청 실패는 `controller.py`의 `describe_problem`이 설명으로 바꾸고 `service_problem` 신호로 수업 탭의 `ControlWindow.set_service_problem`에 전달한다. 성공한 요청이나 모델 준비는 빈 문자열을 보내 안내를 지운다.

## Signal Monitor

- Input: 선택한 입력 장치의 48 kHz 오디오 블록.
- Output: RMS dBFS 및 절대 피크, 장치 오류와 실행 상태.
- Code: `src/korean_tutor_assistant/audio/signal_test.py`의 `signal_levels`는 채널별 에너지를 합산해 역상 상쇄를 피한다. `SignalMonitor.start`, `stop`, `is_running`은 한 입력 장치의 스레드 수명만 관리한다. 블록은 측정 후 버린다.
- `src/korean_tutor_assistant/ui/setup.py`의 `SetupPanel`은 프리셋, 역할별 설정, 장치 새로고침, 입력 테스트, 모델 준비를 제공한다. `set_settings`, `read_settings`, `refresh_devices`, `set_busy`, `set_locked`, `show_status`는 UI와 컨트롤러 사이의 공개 계약이다.
- `src/korean_tutor_assistant/ui/control.py`의 `ControlWindow`는 시작 준비, 수업, 개발자 도구 탭을 묶는다. 수업 탭의 구성은 아래 Lesson Screen을 따른다. `set_pipeline_status`, `set_pipeline_busy`가 준비 상태를 창 위쪽과 수업 탭 안내에 반영한다.
- `src/korean_tutor_assistant/app.py`의 `main`은 모델 자동 적재 없이 열고, 사용자 저장 위치와 신호 테스트 상호 배제를 연결한다. `--smoke-test REPORT`는 연결 없이 UI, 장치 열거, 포함 자료, 모델 미적재 상태와 화면을 기록한다.
- Windows 테마에 따른 대비 차이를 피하도록 Fusion 스타일과 선택한 라이트 또는 다크 팔레트를 적용한다. 테마는 아래 Desktop Appearance 계약을 따른다. `--smoke-audio WAV`는 smoke test에만 추가할 수 있고 로컬 STT 진단 결과를 기록한다.

## Lesson Screen

- Input: `Controller`의 전사, 답변, 제안, 선택, 시간, 준비 상태 신호와 사용자의 클릭.
- Output: 왼쪽의 예시 목록, 오른쪽의 응답과 대화 기록. 제안을 누르면 `ControlWindow.picked`가 오버레이와 같은 `Controller.pick`을 부른다.
- Code: `src/korean_tutor_assistant/ui/lesson.py`의 `ExamplePanel`은 분류와 목록을, `ResponsePanel`은 상대의 말, 답변, 제안 카드 `ChoiceCard`, 걸린 시간을 보인다. `show_counterpart`, `show_answer`, `set_suggestions`, `mark_chosen`, `set_timing`, `clear`가 공개 계약이다. 답이 없으면 처리 중, 실패, 필요 없는 말 중 어느 것인지 알린다.
- Code: `src/korean_tutor_assistant/ui/widgets.py`의 `card`, `label`, `set_mark`는 여러 화면이 함께 쓰는 상자, 글, 상태 표시다.
- 음성 조작은 `ControlWindow._show_voice_input`과 `SetupPanel.set_voice_visible`이 함께 숨긴다. 기능과 저장된 장치 설정은 그대로다.
- Scenario input: 준비가 끝난 앱의 수업 탭에서 문법 질문 예시를 누른다.
- Scenario steps: 시간이 흐르는 것을 보며 기다리고, 답변과 제안이 나오면 2번 제안을 누른다.
- Scenario expected result: 탭이나 창을 옮기지 않고 답변, 총 시간, 고른 제안을 모두 볼 수 있다.

```mermaid
flowchart LR
 A["Example list"] --> B["Controller"]
 B --> C["Response and time"]
 B --> D["Call overlay"]
 C --> E["Pick a choice"]
 E --> B
```

## Example Input

- Input: 수업 탭의 예시 목록에서 누른 문장.
- Output: 상대 발화로 처리한 답변과 제안. 실시간 듣기와 같은 `Controller.submit` 경로를 쓴다.
- Code: `src/korean_tutor_assistant/examples.py`의 `EXAMPLES`, `CATEGORIES`, `Example`은 문법, 발음, 존댓말, 일상 대화, 틀린 문장, 긴 말, 답이 필요 없는 말 등 14개 분류의 문장을 담는다. 문장을 더하려면 이 파일의 분류에 추가한다.
- Code: `src/korean_tutor_assistant/ui/control.py`의 `ControlWindow._send_example`은 `reset_requested`로 앞 대화를 비운 뒤 `submitted`를 보낸다. 앞 예시의 맥락이 다음 답에 섞이지 않는다.
- 개발자 시뮬레이션을 켜면 예시가 대화의 첫 발화가 되어 이어서 내 발화를 입력할 수 있다. 끄면 가짜 응답으로 대체하지 않는다.
- Scenario input: 문법 질문 분류에서 "'은/는'이랑 '이/가'는 뭐가 달라요?"를 누른다.
- Scenario steps: 대화를 비우고 판단 서버에 보낸 뒤, 질문이면 생성 서버에 답변을 요청한다.
- Scenario expected result: 오버레이에 답변이 나온다. 같은 문장을 다시 눌러도 처음부터 처리한다.

## Response Timing

- Input: 상대 발화 하나와 그 때문에 보낸 판단, 답변, 제안 요청.
- Output: `timing_changed` 신호로 보내는 `ResponseTiming`과 앱 로그의 시간 기록. 로그에 발화 내용은 넣지 않는다.
- Code: `src/korean_tutor_assistant/timing.py`의 `ResponseTiming`은 `begin`, `finish`로 단계를 기록하고 `seconds`, `caption`, `details`로 총 시간과 설명을 만든다. `Controller._run_llm`이 워커에서 각 요청 시간을 재고 `_report_timing`이 알린다. `ResponsePanel.set_timing`이 응답 칸에 표시하고, 처리 중에는 0.1초마다 갱신한다.
- 시작은 `Controller.submit`에 상대 발화가 들어온 때다. 끝은 결과를 화면에 넘긴 때다. 단계 합보다 긴 나머지는 앞 요청을 기다린 시간 등으로 표시한다.
- 새 입력이나 초기화 뒤에 도착한 이전 결과는 시간을 바꾸지 않는다.
- Ollama는 모델을 2분간 쓰지 않으면 내린다. `/v1/llm` 응답의 `load_seconds`가 0.5초 이상이면 다시 불러온 시간으로 표시한다. 이 값이 없는 이전 서버도 쓸 수 있다.
- Scenario input: 모델이 내려간 뒤 문법 질문 예시를 누른다.
- Scenario steps: 판단 0.3초, 답변 생성 1.6초가 걸리고 그중 1.0초는 모델을 다시 불러오는 데 쓴다.
- Scenario expected result: "1.9초"와 "판단 0.3초 · 답변 생성 1.6초 · 모델을 다시 불러온 1.0초 포함"을 표시한다.

## Standalone Build

- `scripts/desktop_entry.py`의 `main`은 창 모드 시작 실패를 대화상자로 알린다.
- `scripts/build_desktop.py`의 `main`은 PyInstaller onefile windowed 빌드, 명시한 공식 지식 자료, Whisper 런타임과 CUDA DLL, 라이선스, 해시 명세를 만든다. 개인 설정과 음성 폴더는 수집하지 않는다.
- `src/korean_tutor_assistant/cuda_dll.py`의 `nvidia_dll_dirs`는 frozen 추출 폴더도 검색한다. `ensure_cuda_dlls`는 기존 import 전 PATH 처리를 재사용한다.
- Python·Qt·추론 런타임은 포함하지만 모델 가중치는 첫 준비 시 사용자 캐시에서 찾거나 다운로드한다. 원격 모델 서버와 NVIDIA 드라이버는 외부 실행 조건이다.
- Build reference: [PyInstaller usage](https://www.pyinstaller.org/en/stable/usage.html).

## Representative Scenario

- Input: 정확도 우선 프리셋, 로컬 turbo, Main의 Kev, Node의 Qwen.
- Steps: 입력 테스트로 장치를 확인하고 중지한다. 토큰을 입력하고 저장 및 모델 준비를 누른다. 준비 완료 후 수업 탭에서 듣기를 시작한다.
- Expected result: 전사는 로컬, 판단은 Main, 생성은 Node에서 실행된다. 판단이 둘 다 필요라고 하면 답변과 제안을 함께 표시한다.
- [All Scenarios](../../testing/test-cases/desktop/40-desktop-workflow.md)
- [Specification](../../specs/desktop/40-desktop-workflow.md)
- [Architecture](../../architecture/10-overview.md)

## Windows Audio Capture

- Code: `src/korean_tutor_assistant/audio/devices.py`의 `audio_thread`는 각 오디오 스레드에서 COM을 초기화하고 성공한 참조만 해제한다. [Microsoft COM contract](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-coinitializeex)를 따른다.
- Windows 마이크는 SoundCard의 장치 ID를 유지하면서 이름이 정확히 하나 일치하는 WASAPI 입력을 PortAudio로 연다. 기존 USB 마이크가 사용하는 PCM 형식도 지원한다. 모호한 이름은 다른 장치로 추정하지 않고 오류로 표시한다. 출력 루프백은 기존 SoundCard를 사용한다.
- `audio/live.py`, `audio/recorder.py`, `audio/mic_test.py`는 동일한 오디오 스레드 컨텍스트를 재사용한다. 모니터도 같은 초기화 규칙을 사용한다. Windows 앱 의존성에 sounddevice를 추가하고 배포 파일에 PortAudio를 포함한다.
- `LiveListener.is_stopping`은 중지 후 남은 캡처·전사 스레드를 확인한다. 정리 중인 엔진을 다른 설정으로 바꾸거나 같은 리스너를 재시작하지 않는다.
- PortAudio reference: [sounddevice usage](https://github.com/spatialaudio/python-sounddevice/blob/master/doc/usage.rst).


## Desktop Appearance

- Input: 창 상단 테마 선택의 light 또는 dark 값과 사용자별 저장된 테마.
- Output: 즉시 바뀌는 컨트롤 창의 팔레트와 다음 실행에서 복원되는 선택. 최초 실행은 라이트다.
- Code: `src/korean_tutor_assistant/ui/appearance.py`의 `load_theme`, `save_theme`, `apply_theme`, `app_icon`은 잘못된 저장 값의 라이트 복구, 원자적 저장, Fusion 색상 및 공통 아이콘을 담당한다. `THEMES`는 선택 레이블, `COLORS`는 테마별 색, `ASSETS`는 패키지 내 아이콘 위치다.
- Code: `ui/control.py`의 `ControlWindow`는 상단 선택기를 제공한다. 저장 실패 시 기존 선택으로 복구하고 오류를 표시한다. 모델 준비나 연결 설정 저장을 호출하지 않는다.
- 저장은 기존 사용자 디렉터리의 별도 appearance JSON을 사용한다. 오버레이는 임의의 통화 배경에서 읽기 위한 기존 어두운 scrim을 유지한다.
- Code: `scripts/generate_app_icon.py`의 `main`은 남색 바탕, 청록 말풍선, 한 글자를 경로로 변환한 SVG와 PNG 및 16부터 256픽셀까지 7종 ICO를 생성하고, `write_control_images`는 콤보 화살표와 체크 표시 PNG를 만든다. `scripts/build_desktop.py`는 같은 ICO를 EXE 리소스와 패키지 자료로 포함한다. `app.py`는 창 아이콘과 Windows 작업 표시줄 식별자를 설정한다. `pyproject.toml`은 패키지 자료를 포함한다.
- Scenario input: 라이트 앱에서 모델 연결 편집 중 다크 선택.
- Scenario steps: 선택을 저장하고 즉시 팔레트를 적용한 뒤 앱을 다시 실행한다.
- Scenario expected result: 다크가 복원되고 모델 연결 편집이나 준비 상태를 테마 전환이 바꾸지 않는다.
- [Requirements](../../specs/desktop/40-desktop-workflow.md#desktop-appearance)
- [Scenarios](../../testing/test-cases/desktop/40-desktop-workflow.md#appearance-persistence)
- [Architecture](../../architecture/10-overview.md)

```mermaid
flowchart LR
 A["Theme selection"] --> B["Save appearance"]
 B --> C["Apply control palette"]
 B --> D["Restore on next launch"]
```

## Service Shutdown
`Controller.configure_pipeline`은 종료 대상 컴퓨터를 누적하고, `Controller.shutdown`은 정상 종료 시 해당 Mac의 프로젝트 모델과 서버를 종료한다. `ControlWindow.closeEvent`는 오버레이를 포함한 앱 종료를 요청한다. `app.main`은 실패 경고를 표시하며 UI smoke test에서는 원격 종료를 생략한다. [Service Shutdown](../inference/50-service-shutdown.md)
