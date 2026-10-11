"""refine 프롬프트 비교 — few-shot 유무가 3언어 분류 정확도에 미치는 영향.

첫 벤치에서 '週末に釜山へ行きました'(일반 대화)가 noise로 잘못 분류됐다.
플래너 §2.3의 "세 언어 few-shot을 함께 넣는다"를 실제로 검증한다.
"""

from __future__ import annotations

import json
import time
import urllib.request

HOST = "http://127.0.0.1:11434"
MODEL = "qwen2.5:3b-instruct-q4_K_M"

BASE = (
    "너는 한국어/일본어/영어 대화를 분류하는 도구다. "
    "입력 발화를 보고 아래 JSON만 출력해라.\n"
    '{"kind":"question|chat|noise","lang":"ko|ja|en","refined":"정제 문장","topic":"주제"}\n'
    "kind: 질문/요청이면 question, 내용이 있는 일반 대화면 chat, "
    "짧은 맞장구·감탄사면 noise. refined는 원 발화 언어 그대로 다듬는다(번역 금지). "
    "topic은 한국어로 쓴다."
)

FEWSHOT = BASE + (
    "\n\n[예시]\n"
    '입력: 지난 주말에 부산 다녀왔어요 → {"kind":"chat","lang":"ko","refined":"지난 주말에 부산 다녀왔어요","topic":"여행"}\n'
    '입력: 이거 왜 이렇게 써요? → {"kind":"question","lang":"ko","refined":"이건 왜 이렇게 쓰나요?","topic":"문법"}\n'
    '입력: 네 → {"kind":"noise","lang":"ko","refined":"네","topic":"맞장구"}\n'
    '입력: 週末に釜山へ行きました → {"kind":"chat","lang":"ja","refined":"週末に釜山へ行きました","topic":"여행"}\n'
    '입력: これはどうしてこう言うんですか → {"kind":"question","lang":"ja","refined":"これはどうしてこう言うんですか","topic":"문법"}\n'
    '入力: はい → {"kind":"noise","lang":"ja","refined":"はい","topic":"맞장구"}\n'
    '입력: I went to Busan last weekend → {"kind":"chat","lang":"en","refined":"I went to Busan last weekend","topic":"여행"}\n'
    '입력: Could you explain this → {"kind":"question","lang":"en","refined":"Could you explain this?","topic":"설명 요청"}\n'
    '입력: yeah → {"kind":"noise","lang":"en","refined":"yeah","topic":"맞장구"}\n'
)

# (발화, 기대 kind, 기대 lang)
CASES = [
    ("근데 은/는 조사는 왜 이렇게 써요?", "question", "ko"),
    ("지난 주말에 부산 다녀왔어요", "chat", "ko"),
    ("설명 좀 해주세요", "question", "ko"),
    ("그렇군요", "noise", "ko"),
    ("週末に釜山へ行きました", "chat", "ja"),
    ("この表現はどう使いますか", "question", "ja"),
    ("なるほど", "noise", "ja"),
    ("I went to Busan last weekend", "chat", "en"),
    ("Could you explain that word", "question", "en"),
    ("got it", "noise", "en"),
]


def ask(system: str, prompt: str) -> tuple[dict, float]:
    payload = {
        "model": MODEL, "prompt": prompt, "system": system, "stream": False,
        "format": "json",
        "options": {"num_predict": 80, "temperature": 0.0, "num_ctx": 4096},
    }
    req = urllib.request.Request(
        HOST + "/api/generate", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as r:
        obj = json.loads(r.read())
    dt = time.perf_counter() - t0
    try:
        return json.loads(obj["response"]), dt
    except json.JSONDecodeError:
        return {"kind": "?", "lang": "?"}, dt


def evaluate(name: str, system: str) -> None:
    ok = 0
    times: list[float] = []
    print(f"\n=== {name} ===")
    for text, want_kind, want_lang in CASES:
        got, dt = ask(system, text)
        times.append(dt)
        hit = got.get("kind") == want_kind and got.get("lang") == want_lang
        ok += hit
        mark = "O" if hit else "X"
        print(f" {mark} {text[:28]:30} kind={got.get('kind','?'):9}"
              f"(want {want_kind:9}) lang={got.get('lang','?'):3} {dt:.2f}s")
    times.sort()
    print(f" 정확도 {ok}/{len(CASES)}   중앙값 {times[len(times)//2]:.2f}s  최대 {times[-1]:.2f}s")


if __name__ == "__main__":
    ask(BASE, "워밍업")  # 콜드 스타트 제외
    evaluate("few-shot 없음", BASE)
    evaluate("few-shot 있음 (3언어)", FEWSHOT)
