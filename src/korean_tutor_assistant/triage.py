"""1단 휴리스틱 — ko/ja/en 질문·노이즈 판별 (LLM 없이, 비용 ≈ 0).

설계 원칙: **재현율 우선.** 1단에서 놓치면 영영 처리되지 않지만,
과하게 통과시킨 것은 2단 LLM이 거른다. 애매하면 통과시킨다.

패턴은 세 언어 세트를 모두 돌린다(OR). 정규식 비용이 0에 가깝고,
코드 스위칭 발화에서 언어 감지가 흔들려도 놓치지 않기 위해서다.
"""

from __future__ import annotations

import re

from .models import Kind, Lang

# ── 언어 감지 (문자 체계 기반) ─────────────────────────────────
# 실제 구현에서는 faster-whisper 내장 LID로 대체된다.
_HANGUL = re.compile(r"[가-힣]")
_KANA = re.compile(r"[぀-ヿ]")
_LATIN = re.compile(r"[A-Za-z]")


def detect_lang(text: str, fallback: Lang = "ko") -> Lang:
    """문자 체계로 주 언어를 고른다. 혼용이면 더 많이 나온 쪽."""
    counts = {
        "ko": len(_HANGUL.findall(text)),
        "ja": len(_KANA.findall(text)),
        "en": len(_LATIN.findall(text)),
    }
    if not any(counts.values()):
        return fallback
    # 한자만 있는 일본어는 카나가 없을 수 있으나, 목업 범위에서는 무시.
    return max(counts, key=counts.get)  # type: ignore[arg-type]


# ── 질문 신호 ──────────────────────────────────────────────────
QUESTION_PATTERNS: dict[Lang, list[str]] = {
    "ko": [
        r"(요|까|나요|는가요|죠|니|냐|지)\s*\?",       # 의문 어미 + 물음표
        r"(나요|ㄹ까요|을까요|를까요|는가요|습니까|입니까)\s*$",  # 부호 없는 의문 어미
        r"\b(뭐|무엇|무슨|어떻게|어떤|왜|언제|어디|누가|누구|얼마|어느)\b",  # 의문사
        r"(해\s*주세요|알려\s*줘|알려\s*주세요|설명|가르쳐|말해\s*줘)",       # 요청·명령
        r"(맞죠|그렇죠|아닌가요|맞나요)\s*\??",         # 확인·부가의문
    ],
    "ja": [
        r"(ですか|ますか|のか|かな|かしら|だろうか)",
        r"[のだ]\s*\?|っけ\s*\?",
        r"(何|なに|なん|どこ|いつ|誰|だれ|なぜ|どうして|どう|どちら|いくら|どの)",
        r"(てください|てもらえます|ていただけます|教えて)",
        r"(ですよね|じゃないですか)",
    ],
    "en": [
        r"\b(what|how|why|when|where|who|which|whose)\b",
        r"^\s*(do|does|did|can|could|would|will|should|is|are|was|were|have|has|am)\b",
        r"\b(could you|can you|tell me|explain|let me know)\b",
        r",\s*(right|isn't it|don't you|aren't you)\s*\?",
    ],
}

# ── 맞장구·노이즈 (질문 아님 + 제안 생성도 건너뜀) ─────────────
BACKCHANNEL: dict[Lang, set[str]] = {
    "ko": {"네", "넵", "응", "어", "아", "음", "그렇군요", "맞아요", "그래요", "아하", "그렇구나"},
    "ja": {"はい", "うん", "ええ", "なるほど", "そうですね", "へえ", "うーん", "そっか"},
    "en": {"yeah", "yes", "right", "ok", "okay", "i see", "mhm", "got it", "sure"},
}

MIN_CONTENT_CHARS = 4  # 이보다 짧으면 내용어가 없다고 본다


def _normalize(text: str) -> str:
    return re.sub(r"[\s.,!?~…·。、！？]+", "", text).strip().lower()


def is_backchannel(text: str) -> bool:
    """짧은 맞장구인가. 세 언어 목록을 모두 확인한다."""
    norm = _normalize(text)
    if not norm:
        return True
    for words in BACKCHANNEL.values():
        if norm in {_normalize(w) for w in words}:
            return True
    return len(norm) < MIN_CONTENT_CHARS


def looks_like_question(text: str) -> bool:
    """세 언어 패턴을 모두 돌려 하나라도 걸리면 질문 후보."""
    if "?" in text or "？" in text:
        return True
    for patterns in QUESTION_PATTERNS.values():
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                return True
    return False


def triage(text: str) -> tuple[Kind, Lang]:
    """1단 판정. 최종 확정이 아니라 2단 LLM에 넘길지를 정하는 게이트."""
    lang = detect_lang(text)
    if is_backchannel(text):
        return "noise", lang
    if looks_like_question(text):
        return "question", lang
    return "chat", lang
