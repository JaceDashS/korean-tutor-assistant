"""Ollama 실측 벤치 — 플래너의 지연 목표를 실제 값으로 검증한다.

측정 대상
  1) refine   : 분류+정제 JSON 1회 호출 (목표 ≤0.4s)
  2) answer   : 즉답 스트리밍 (목표 첫 토큰 ≤0.8s)
  3) detail   : '자세히' 심화 답변 (하드 상한 10s)

의존성 없이 표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import json
import time
import urllib.request

HOST = "http://127.0.0.1:11434"
MODEL = "qwen2.5:3b-instruct-q4_K_M"

REFINE_SYSTEM = (
    "너는 한국어/일본어/영어 대화를 분류하는 도구다. "
    "입력 발화를 보고 아래 JSON만 출력해라. 설명을 덧붙이지 마라.\n"
    '{"kind":"question|chat|noise","lang":"ko|ja|en","refined":"정제 문장","topic":"주제"}\n'
    "kind: 질문/요청이면 question, 일반 대화면 chat, 맞장구면 noise. "
    "refined는 원 발화 언어 그대로 다듬는다(번역 금지)."
)

ANSWER_SYSTEM = (
    "너는 한국어 회화 튜터다. 답변은 반드시 한국어로, 2~3문장 이내로 간결하게 한다."
)


def _post(path: str, payload: dict, stream: bool = False):
    req = urllib.request.Request(
        HOST + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    return urllib.request.urlopen(req, timeout=120)


def run(label: str, system: str, prompt: str, num_predict: int, fmt: str | None = None):
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "system": system,
        "stream": True,
        "options": {"num_predict": num_predict, "temperature": 0.3, "num_ctx": 4096},
    }
    if fmt:
        payload["format"] = fmt

    t0 = time.perf_counter()
    ttft = None
    chunks: list[str] = []
    with _post("/api/generate", payload) as resp:
        for raw in resp:
            if not raw.strip():
                continue
            obj = json.loads(raw)
            piece = obj.get("response", "")
            if piece and ttft is None:
                ttft = time.perf_counter() - t0
            chunks.append(piece)
            if obj.get("done"):
                eval_count = obj.get("eval_count", 0)
                break
    total = time.perf_counter() - t0
    text = "".join(chunks)
    tps = eval_count / total if total else 0
    print(f"\n[{label}]")
    print(f"  첫 토큰   : {ttft:.2f}s" if ttft else "  첫 토큰   : n/a")
    print(f"  총 소요   : {total:.2f}s")
    print(f"  생성 토큰 : {eval_count}  ({tps:.1f} tok/s)")
    print(f"  출력      : {text.strip()[:220]}")
    return total, ttft, tps


if __name__ == "__main__":
    print(f"model={MODEL}")

    # 1) refine — 짧은 JSON 출력
    for utt in ["근데 은는 조사는 왜 이렇게 써요?",
                "週末に釜山へ行きました",
                "I went to Busan last weekend"]:
        run(f"refine · {utt[:16]}", REFINE_SYSTEM, utt, num_predict=80, fmt="json")

    # 2) answer — 즉답
    run("answer · 즉답", ANSWER_SYSTEM, "은/는 조사는 왜 이렇게 써요?", num_predict=160)

    # 3) detail — '자세히' (10초 예산 검증)
    ctx = (
        "[대화 기록]\n상대: 지난 주말에 부산 다녀왔어요\n나: 그때 날씨는 어땠어요?\n"
        "상대: 비가 왔는데 좋았어요\n상대: 근데 은/는 조사는 왜 이렇게 써요?\n\n"
        "위 맥락을 참고해 질문에 자세히 답해라."
    )
    run("detail · 자세히(320토큰)", ANSWER_SYSTEM, ctx, num_predict=320)
