"""실행 모델과 외부 서비스의 기본 설정.

AI 서버(`inference.settings.ServerSettings`)와 엔진 기본값이 모두 이 값을
따른다. 현재 기본 대상은 Mac 통합 메모리 16GB다.
"""

from __future__ import annotations

DEFAULT_LLM_MODEL = "qwen2.5:3b-instruct-q4_K_M"
DEFAULT_STT_MODEL = "small"
OLLAMA_HOST = "http://127.0.0.1:11434"
LLM_CONTEXT = 2048
LLM_KEEP_ALIVE = "2m"

# Mac 두 대의 현재 LAN 주소. 주소가 바뀌면 여기만 고친다.
LLM_MAIN_HOST = "192.168.0.217"  # Mac mini 32GB
LLM_NODE_HOST = "192.168.0.194"  # Mac mini 16GB
# 앱이 판단 서버를 켤 때 쓰는 Kev 모델. 앱 화면의 모델 이름(kev-latest)은 서버가 붙인 별칭이다.
JUDGE_RUN = "jaredpalmer/kev-4b@v1.0"
