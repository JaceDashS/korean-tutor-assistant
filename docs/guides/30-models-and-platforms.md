# Models and Platforms

현재 앱의 화면과 기본 프리셋은 [Standalone Desktop](50-standalone-desktop.md)을 따른다. 아래 16GB 기본값과 메모리 가이드는 추론 서버 단독 실행 기준이다.

## Supported Platforms

앱과 AI 서버는 서로 다른 OS에서도 LAN으로 연결할 수 있다.
Windows x64와 macOS의 Apple Silicon/Intel에서 Python 3.12 이상의 가상 환경을 사용한다.
Mac AI의 Ollama는 macOS Sonoma 14 이상을 요구한다. [Ollama Mac 요구 사항](https://docs.ollama.com/macos)을 참고한다.
Windows AI는 NVIDIA CUDA 또는 CPU, Mac AI의 Whisper는 CPU int8 경로를 사용한다.
Mac LLM의 실행은 Ollama에 맡긴다. Mac Whisper의 Metal/MLX 가속은 이번 구현에 포함하지 않는다.
CTranslate2의 지원 OS와 GPU 경로는 [공식 설치 안내](https://opennmt.net/CTranslate2/installation.html)를 따른다.

## Default Memory Budget

현재 대상 AI 컴퓨터는 Mac 통합 메모리 16GB다. OS·LLM·Whisper가 같은 메모리를 공유한다.
일반 설정의 16GB도 시스템 또는 Mac 통합 메모리 용량으로 해석한다. GPU VRAM 16GB를 뜻한다면
KTA_MEMORY_GB에는 실제 시스템 RAM 용량을 설정하고 VRAM은 별도로 확인한다.
기본 조합은 Qwen 2.5 3B + Whisper small, LLM 맥락 2048 토큰, 모델 유지 시간 2분이다.
OS·기타 작업에 4GB를 예약하고 모델별 보수적 추정량을 합산한다.
추가 안전 여유 1GB를 남기므로 16GB 컴퓨터에서 가이드 합계 15GB를 넘는 조합은 적용하지 않는다.
표의 값은 다운로드 용량이나 실측 최대 메모리가 아니다. 모델 양자화·맥락·장치·다른 앱에 따라 달라진다.

| LLM | 모델 메모리 가이드 | 용도 |
| --- | --- | --- |
| qwen2.5:1.5b-instruct-q4_K_M | 2.5GB | 가벼운 실행 |
| qwen2.5:3b-instruct-q4_K_M | 4GB | 기본 |
| qwen3:4b | 5GB | 균형 |
| gemma3:4b | 5.5GB | 모델 비교 |
| qwen2.5:7b-instruct-q4_K_M | 7GB | 품질 비교 |
| qwen3:8b | 8GB | 작은 STT와 조합 |
| qwen3.5:4b | 5.5GB | 속도 비교 후보 |
| qwen3.5:9b | 9GB | 16GB 비교 후보 |
| qwen3.6:35b | 25GB | 32GB 비교 후보 |

STT 가이드는 tiny 0.5GB, base 0.7GB, small 1.5GB, medium 3GB,
large-v3-turbo 4GB다. 예를 들어 Qwen 3B + small은 OS 포함 9.5GB 가이드다.
8B + large-v3-turbo는 기본 맥락에서 합계 16GB이므로 안전 여유 기준을 초과해 차단한다.
8B를 선택하려면 small 또는 더 작은 STT와 조합한다. 다른 앱을 함께 쓰면 더 작은 LLM도 고려한다.
이 값으로 한국어 품질이나 응답 속도를 보장하지 않는다. [모델 비교 안내](10-mac-model-lab.md)와 [실측 결과](../benchmarks/10-mac-model-lab.md)를 참고한다.

## Model Installation and Switching

AI PC에서 원하는 모델을 먼저 설치한다. 자동 다운로드 버튼은 제공하지 않는다.

~~~text
ollama pull qwen2.5:3b-instruct-q4_K_M
ollama pull qwen3:4b
ollama pull qwen3:8b
ollama pull gemma3:4b
~~~

모델 출처: [Qwen 3 4B](https://ollama.com/library/qwen3:4b),
[Qwen 3 8B](https://ollama.com/library/qwen3:8b), [Gemma 3 4B](https://ollama.com/library/gemma3:4b).
시작 준비의 모델별 컴퓨터와 연결 설정에서 각 역할의 컴퓨터, 모델, 주소와 토큰을 입력하고 설정 저장 및 모델 준비를 누른다. 미설치 모델과 메모리 가이드 초과는 서버 준비 오류로 표시한다.
설치된 다른 Ollama 모델 이름도 직접 입력할 수 있으며 서버는 설치 용량 기반 추정치를 사용한다.
모델 전환은 대화의 대기 제안을 초기화하며, 마이크 테스트 중에는 허용하지 않는다.
LLM 변경 시 이전 모델에 keep_alive=0을 보내고 STT 변경 시 이전 인스턴스를 해제한다.
Qwen 3 및 3.5, 3.6 계열은 think=false로 불필요한 생각 출력과 지연을 줄인다.
관련 API는 [모델 목록](https://docs.ollama.com/api/tags)과
[응답 생성](https://docs.ollama.com/api/generate)에 따른다.

서버에 적용된 모델은 서버 프로세스 동안 유지된다. 앱의 역할별 선택은 사용자 설정으로 저장되며 다음 실행의 준비 버튼으로 다시 적용한다. 서버 자체의 시작 기본값은 시작 옵션/환경 변수로 지정한다.

~~~text
kta-ai --host 0.0.0.0 --memory-gb 16 --llm-model qwen3:4b --stt-model small
kta-ai --list-models
~~~

KTA_LLM_MODEL, KTA_STT_MODEL, KTA_MEMORY_GB, KTA_LLM_CONTEXT, KTA_LLM_KEEP_ALIVE로도 설정한다.
Whisper 모델은 첫 준비 시 캐시에 없으면 다운로드하므로 첫 실행은 오래 걸릴 수 있다.
Ollama를 다른 프로그램에서도 쓰는 경우 다른 상주 모델은 별도로 관리한다.
여러 모델이 상주하지 않게 하려면 Ollama 실행 환경에 OLLAMA_MAX_LOADED_MODELS=1을 설정하고 재시작한다.
[Ollama 메모리·동시 실행 설정](https://docs.ollama.com/faq)을 참고한다.

## macOS Setup

프로젝트 루트에서 실행한다. Python 3.12 이상이 설치되어 있어야 한다.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-app.txt
# AI 컴퓨터에서는 requirements-ai.txt를 설치한다.
export KTA_AI_TOKEN='두-컴퓨터에-동일한-충분히-긴-임의값'
# AI 컴퓨터:
.venv/bin/kta-ai --host 0.0.0.0 --memory-gb 16
# 앱 컴퓨터:
export KTA_AI_URL='http://192.168.0.10:8765'
.venv/bin/kta
~~~

AI PC에는 Ollama를 설치하고 실행한다. 앱 PC의 Terminal 또는 실행 앱에 마이크 권한을 허용한다.
Mac의 통화 소리는 가상 오디오 입력 장치를 통해 전달한다.
예를 들어 [BlackHole 공식 안내](https://github.com/ExistentialAudio/BlackHole)를 따라 별도 설치 후,
Audio MIDI 설정에서 통화 소리가 가상 입력과 스피커로 함께 나가도록 출력 경로를 구성한다.
본 프로그램은 드라이버를 자동 설치하거나 시스템 오디오 설정을 변경하지 않는다.

~~~sh
.venv/bin/kta --list-audio-devices
export KTA_LOOPBACK_DEVICE='BlackHole 2ch'
# 실제 장치 이름/ID로 바꾼다. 내 마이크는 별도 입력을 선택한다.
export KTA_MIC_DEVICE='실제 마이크 장치 이름'
.venv/bin/kta
~~~

--mic-device 및 --loopback-device로도 지정할 수 있다. 두 입력이 같으면 녹음을 거부한다.
권한과 채널 관련 동작은 [SoundCard 공식 안내](https://github.com/bastibe/SoundCard)를 참고한다.

## Windows Setup

기존 LAN 배포 절차를 따른다. AI CPU 실행은 requirements-ai.txt를 사용한다.
NVIDIA GPU 실행은 requirements-ai-windows-gpu.txt로 CUDA 런타임도 설치한다.
KTA_STT_DEVICE 기본값 auto는 CUDA 장치가 있으면 GPU, 없으면 CPU를 선택한다.
KTA_STT_COMPUTE_TYPE 기본값 auto는 GPU float16, CPU int8을 선택한다.
드라이버/DLL 오류를 CPU 성공으로 숨기지 않으며 GPU 준비 실패는 오류로 표시한다.
CPU를 명시하려면 KTA_STT_DEVICE=cpu, KTA_STT_COMPUTE_TYPE=int8로 설정한다.

## Distribution Build

~~~text
python scripts/build_distribution.py
~~~

출력은 dist/kta-app-0.0.1.zip, dist/kta-ai-0.0.1.zip이며 두 ZIP 모두 Windows와 Mac에서 설치 가능하다.
공용 wheel에 코드·공식 지식 자료를 넣고 모델 가중치·CUDA DLL·Python은 넣지 않는다.
설치할 PC에서 Python 3.12 이상과 인터넷 연결이 필요하며 OS에 맞는 의존성을 설치한다.
Windows는 powershell -File install.ps1, Mac은 sh install.sh로 가상 환경을 만든다.
Windows AI GPU용은 powershell -File install.ps1 -Cuda를 사용한다.
설치 후 .venv/Scripts/kta.exe 또는 .venv/bin/kta, AI는 kta-ai로 실행한다.
이 배포는 Python 기반 설치 묶음이며 독립 EXE/.app·서명·공증은 포함하지 않는다.

## Validation Limits

현재 작업 환경은 Windows다. Mac 플랫폼 분기와 오디오 선택은 모의 검사로 확인하며,
Mac 실기기의 권한·가상 입력·GUI·모델 속도는 해당 기기에서 확인해야 한다.
실제 모델 다운로드·새 모델 품질/지연시간 비교는 자동 검사에서 수행하지 않는다.
