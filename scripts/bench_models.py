"""모델 비교 — 3B vs 7B를 작업별로 재본다.

refine(분류·정제)과 답변 생성은 요구 능력이 다르다. 하나의 수치로 뭉뚱그리지 않고
작업별로 나눠 측정한다.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

sys.path.insert(0, "src")
sys.path.insert(0, "scripts")

from bench_refine import CASES, FEWSHOT  # noqa: E402

from korean_tutor_assistant.triage import triage  # noqa: E402

HOST = "http://127.0.0.1:11434"
MODELS = ["qwen2.5:3b-instruct-q4_K_M", "qwen2.5:7b-instruct-q4_K_M"]

ANSWER_SYSTEM = "너는 한국어 회화 튜터다. 답변은 반드시 한국어로, 2~3문장 이내로 간결하게 한다."
SUGGEST_SYSTEM = (
    "너는 대화 보조 도구다. 상대의 마지막 발화를 보고, 사용자가 다음에 할 수 있는 "
    "말 3개를 상대와 같은 언어로 제안해라. 확장/심화/전환 서로 다른 방향으로. "
    'JSON만 출력: {"suggestions":[{"text":"...","intent":"...","gloss":"한국어 뜻"}]}'
)


def gen(model: str, system: str, prompt: str, num_predict: int, fmt: str | None = None):
    payload = {
        "model": model, "prompt": prompt, "system": system, "stream": False,
        "options": {"num_predict": num_predict, "temperature": 0.0, "num_ctx": 4096},
        "keep_alive": "5m",
    }
    if fmt:
        payload["format"] = fmt
    req = urllib.request.Request(HOST + "/api/generate",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=180) as r:
        obj = json.loads(r.read())
    return obj["response"], time.perf_counter() - t0, obj.get("eval_count", 0)


def bench(model: str) -> None:
    print(f"\n{'='*66}\n{model}\n{'='*66}")
    gen(model, "인사해라", "안녕", 8)  # 워밍업

    # 1) refine — 휴리스틱이 noise를 거른 뒤 남은 것만
    ok, times, toks, secs = 0, [], 0, 0.0
    for text, want_kind, want_lang in CASES:
        kind, lang = triage(text)
        if kind == "noise":
            ok += (want_kind == "noise")
            continue
        raw, dt, n = gen(model, FEWSHOT, text, 80, fmt="json")
        times.append(dt); toks += n; secs += dt
        try:
            got = json.loads(raw)
        except json.JSONDecodeError:
            got = {}
        ok += (got.get("kind") == want_kind and got.get("lang") == want_lang)
    times.sort()
    print(f"[refine]  정확도 {ok}/{len(CASES)}   중앙값 {times[len(times)//2]:.2f}s   "
          f"최대 {times[-1]:.2f}s   ({toks/secs:.1f} tok/s)")

    # 2) 답변 품질 — 한국어 문법 설명
    ans, dt, n = gen(model, ANSWER_SYSTEM, "은/는과 이/가는 뭐가 달라요?", 200)
    print(f"\n[답변]    {dt:.2f}s / {n}토큰 ({n/dt:.1f} tok/s)")
    print(f"          {ans.strip()[:300]}")

    # 3) 제안 품질 — 일본어(상대 언어) + 한국어 병기
    raw, dt, n = gen(model, SUGGEST_SYSTEM, "상대: 週末に釜山へ行きました", 260, fmt="json")
    print(f"\n[제안]    {dt:.2f}s / {n}토큰 ({n/dt:.1f} tok/s)")
    try:
        for s in json.loads(raw).get("suggestions", [])[:3]:
            print(f"          · {s.get('text','?')}")
            print(f"            {s.get('gloss','(병기 없음)')}  / {s.get('intent','?')}")
    except json.JSONDecodeError:
        print(f"          JSON 파싱 실패: {raw[:160]}")


if __name__ == "__main__":
    for m in MODELS:
        bench(m)
