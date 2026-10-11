"""갈래 상태 기계.

제안은 **항상 상대 발화를 듣고 난 뒤에** 만든다.
내가 말한 직후에는 만들지 않는다 — 상대가 아직 대답하지 않았으므로
다음 문장을 뽑을 근거가 없다.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
import re

from .models import MatchCandidate, SelectionReport, State, Suggestion, Utterance

SUGGESTION_TTL_SEC = 90.0
MATCH_THRESHOLD = 0.45

# ── 반복 패널티 ─────────────────────────────────────────────
# 같은 정보 슬롯(intent)이 반복해서 제안되는 것을 막는다. 금지가 아니라
# 감점이며, 턴이 지날수록 감점이 줄어 결국 다시 뽑힐 수 있다. 슬롯 후보가
# 6개뿐이라 하드 제외를 쓰면 서너 턴 만에 제안이 비기 때문이다.
PENALTY_OFFERED = 0.6    # 화면에 띄우기만 한 슬롯
PENALTY_CHOSEN = 1.0     # 내가 실제로 고른 슬롯 — 정보가 이미 소비되었다
PENALTY_DECAY = 0.5      # 한 턴 지날 때마다 남는 비율
PENALTY_FLOOR = 0.05     # 이보다 작아지면 잊는다

_KO_EQUIVALENTS = (
    ("무엇을", "뭐"),
    ("무엇이", "뭐"),
    ("무엇은", "뭐"),
    ("무엇", "뭐"),
    ("무얼", "뭐"),
    ("제일", "가장"),
    ("인상깊었던", "인상깊은"),
    ("인상깊었", "인상깊은"),
)
_KO_PAST_ENDING = re.compile(r"(?:었|았)(?:어요|아요|에요|예요|습니다|습니까|니|나요)$")
_KO_PAST_STEM = re.compile(r"(?:었|았)$")
_KO_PAST_HABITUAL = re.compile(r"(?:었|았)던")
_KO_ENDING = re.compile(r"(?:어요|아요|에요|예요|습니다|습니까|ㅂ니다|ㅂ니까|나요|니|죠|지|요)$")

_INTENT_MATCH_TERMS = {
    "음식": ("음식", "먹", "맛", "메뉴", "뭐 먹"),
    "장소": ("장소", "어디", "곳", "인상 깊은 곳"),
    "해변": ("해변", "바다", "바닷가", "해수욕장"),
    "동행": ("누구", "친구", "가족", "함께", "같이"),
    "계획": ("다음", "앞으로", "계획", "가고 싶"),
    "소감": ("느낌", "어땠", "생각", "소감", "인상"),
    "느낌": ("느낌", "어땠", "생각", "소감", "인상"),
}
_IGNORED_SUBSTRINGS = {
    "가", "이", "은", "는", "을", "를", "에", "와", "과", "도", "로", "의", "요",
}


@dataclass(frozen=True)
class SeenIntent:
    """과거에 제안된 정보 슬롯 하나의 기록."""

    intent: str
    turn: int
    chosen: bool


@dataclass
class Thread:
    """활성 대화 갈래. 제안 생성에 참조되는 얕은 맥락.

    패널티 기억은 갈래 단위다. ``discard()``로 갈래가 리셋되면 함께 비워진다.
    화제가 완전히 바뀌었는데도 예전 슬롯을 계속 막는 것은 과하기 때문이다.
    """

    thread_id: int = 0
    chosen: list[Suggestion] = field(default_factory=list)
    window: list[Utterance] = field(default_factory=list)  # 최근 발화(나·상대 양쪽)
    turn: int = 0
    seen: list[SeenIntent] = field(default_factory=list)

    def remember(self, utt: Utterance, limit: int = 6) -> None:
        self.window.append(utt)
        del self.window[:-limit]

    # ── 반복 패널티 기억 ─────────────────────────────────────
    def advance_turn(self) -> None:
        """상대 발화 하나를 새 턴으로 센다. 과거 감점이 그만큼 옅어진다."""
        self.turn += 1

    def note_offered(self, suggestions: Sequence[Suggestion]) -> None:
        for item in suggestions:
            key = intent_key(item)
            if key:
                self.seen.append(SeenIntent(key, self.turn, chosen=False))

    def note_chosen(self, suggestion: Suggestion) -> None:
        key = intent_key(suggestion)
        if key:
            self.seen.append(SeenIntent(key, self.turn, chosen=True))

    def penalty(self, intent: str) -> float:
        """슬롯 하나의 현재 감점. 최근일수록, 골랐던 것일수록 크다."""
        key = _normalize_intent(intent)
        if not key:
            return 0.0
        total = 0.0
        for record in self.seen:
            if _normalize_intent(record.intent) != key:
                continue
            base = PENALTY_CHOSEN if record.chosen else PENALTY_OFFERED
            weight = base * (PENALTY_DECAY ** max(0, self.turn - record.turn))
            if weight >= PENALTY_FLOOR:
                total += weight
        return total

    def penalty_of(self, suggestion: Suggestion) -> float:
        return self.penalty(intent_key(suggestion))


def _normalize_intent(intent: str) -> str:
    return re.sub(r"\s+", "", str(intent or "")).lower()


def intent_key(suggestion: Suggestion) -> str:
    """패널티의 비교 단위. 표시 문구가 아니라 정보 슬롯을 기준으로 삼는다.

    "무슨 음식"과 "먹은 음식"은 문자열로는 다르지만 같은 슬롯이므로,
    ``intent``를 먼저 쓰고 비어 있을 때만 표시 문구로 물러선다.
    """
    return _normalize_intent(suggestion.intent) or _normalize_intent(suggestion.text)


def _normalize_substring(text: str) -> str:
    """substring 비교용으로 띄어쓰기·기본 어미·표현 차이를 정리한다."""
    text = re.sub(r"\s+", "", str(text or "").lower())
    for source, target in _KO_EQUIVALENTS:
        text = text.replace(source, target)
    text = _KO_PAST_HABITUAL.sub("은", text)
    text = re.sub(r"[^\w가-힣ぁ-ヿ一-龯]", "", text)
    text = _KO_PAST_ENDING.sub("", text)
    text = _KO_ENDING.sub("", text)
    return _KO_PAST_STEM.sub("", text)


def _match_terms(suggestion: Suggestion) -> tuple[str, ...]:
    """제안 하나에 대해 substring으로 인정할 현재 규칙을 모은다."""
    terms = [suggestion.text, *suggestion.match_terms]
    intent = _normalize_intent(suggestion.intent)
    for name, aliases in _INTENT_MATCH_TERMS.items():
        if name in intent:
            terms.extend(aliases)
            break
    return tuple(dict.fromkeys(term for term in terms if str(term).strip()))


def _first_substring_hit(said: str, suggestion: Suggestion) -> tuple[int, str] | None:
    """발화 안에서 가장 먼저 나타난 제안 규칙과 위치를 반환한다."""
    normalized_said = _normalize_substring(said)
    if not normalized_said:
        return None
    hits: list[tuple[int, int, int, str]] = []
    for order, raw_term in enumerate(_match_terms(suggestion)):
        term = _normalize_substring(raw_term)
        if not term or term in _IGNORED_SUBSTRINGS:
            continue
        position = normalized_said.find(term)
        if position >= 0:
            # 같은 위치라면 긴 규칙을 우선하고, 그 다음 원래 규칙 순서를 따른다.
            hits.append((position, -len(term), order, term))
    if not hits:
        return None
    position, _, _, term = min(hits)
    return position, term


def first_substring_match(said: str, suggestion: Suggestion) -> str | None:
    """제안 판정에 사용된 최초 substring 규칙을 로그용으로 반환한다."""
    hit = _first_substring_hit(said, suggestion)
    return hit[1] if hit is not None else None


def apply_penalties(
    suggestions: Sequence[Suggestion],
    thread: Thread,
) -> list[Suggestion]:
    """감점이 적은 순으로 다시 세우고 번호를 1부터 매긴다.

    같은 감점이면 원래 순서를 지킨다. 감점은 ``Suggestion.penalty``에 실어
    화면에서 이유를 볼 수 있게 한다.
    """
    scored = [
        (thread.penalty_of(item), order, item)
        for order, item in enumerate(suggestions)
    ]
    scored.sort(key=lambda row: (row[0], row[1]))
    return [
        replace(item, index=position, penalty=round(value, 3))
        for position, (value, _, item) in enumerate(scored, start=1)
    ]


def avoid_intents(thread: Thread, limit: int = 5) -> tuple[str, ...]:
    """LLM 프롬프트에 넘길 '최근에 이미 쓴 슬롯' 목록.

    사후 재정렬만으로도 반복은 막히지만, 애초에 다른 슬롯을 만들어 오면
    선택지 3개가 온전히 새 내용으로 채워진다.
    """
    ranked = sorted(
        {record.intent for record in thread.seen},
        key=lambda name: -thread.penalty(name),
    )
    return tuple(name for name in ranked if thread.penalty(name) > 0.0)[:limit]


@dataclass
class ConversationState:
    state: State = State.IDLE
    pending: list[Suggestion] = field(default_factory=list)
    pending_since: float = 0.0
    thread: Thread = field(default_factory=Thread)
    _next_thread_id: int = 1

    # ── 제안 수명 ────────────────────────────────────────────
    def offer(self, suggestions: list[Suggestion]) -> None:
        self.thread.note_offered(suggestions)
        self.pending = suggestions
        self.pending_since = time.time()
        self.state = State.SUGGESTED

    def discard(self) -> None:
        """매칭 실패 / TTL 만료 — 갈래를 리셋하고 처음으로 돌아간다."""
        self.pending = []
        self.pending_since = 0.0
        self.state = State.IDLE
        self.thread = Thread(thread_id=self._next_thread_id)
        self._next_thread_id += 1

    def expired(self) -> bool:
        return bool(self.pending) and (time.time() - self.pending_since) > SUGGESTION_TTL_SEC

    def choose(self, suggestion: Suggestion) -> None:
        """내가 골랐다(음성 매칭 또는 클릭). 제안은 내리고 상대 응답을 기다린다."""
        self.thread.chosen.append(suggestion)
        self.thread.note_chosen(suggestion)
        self.pending = []
        self.state = State.AWAITING_REPLY


def match_score(said: str, suggestion: Suggestion) -> float:
    """내 발화 ↔ 제안 어휘 유사도 (0~1).

    제안을 그대로 읽으면 여기서 끝나 LLM 호출조차 들지 않는다.
    애매한 구간(임계 근처)만 2단 LLM 판정으로 넘긴다.
    """
    if _first_substring_hit(said, suggestion) is not None:
        return 1.0

    def toks(s: str) -> set[str]:
        return {t for t in re.split(r"[^\w가-힣ぁ-ヿ一-龯]+", s.lower()) if len(t) > 1}

    def normalized(s: str) -> str:
        text = re.sub(r"\s+", "", s.lower())
        for source, target in _KO_EQUIVALENTS:
            text = text.replace(source, target)
        text = _KO_PAST_HABITUAL.sub("은", text)
        text = re.sub(r"[^\w가-힣ぁ-ヿ一-龯]", "", text)
        text = _KO_PAST_ENDING.sub("", text)
        text = _KO_ENDING.sub("", text)
        return _KO_PAST_STEM.sub("", text)

    def normalized_token(s: str) -> str:
        text = normalized(s)
        # 조사만 토큰의 끝에서 제거한다. 문자열 전체에서 제거하면
        # '가장'의 첫 음절처럼 어휘의 일부를 훼손할 수 있다.
        for particle in ("에서", "으로", "에게", "한테", "은", "는", "이", "가", "을", "를", "에", "로", "도", "만", "의"):
            if len(text) > len(particle) + 1 and text.endswith(particle):
                text = text[:-len(particle)]
                break
        return text

    def normalized_tokens(s: str) -> set[str]:
        return {
            normalized_token(token)
            for token in re.split(r"[^\w가-힣ぁ-ヿ一-龯]+", s.lower())
            if normalized_token(token)
        }

    def score_text(candidate: str) -> float:
        a, b = toks(said), toks(candidate)
        token_score = len(a & b) / len(a | b) if a and b else 0.0
        compact_a, compact_b = normalized(said), normalized(candidate)
        char_score = 0.0
        if min(len(compact_a), len(compact_b)) >= 4:
            char_score = SequenceMatcher(None, compact_a, compact_b).ratio()
        core_a, core_b = normalized_tokens(said), normalized_tokens(candidate)
        core_token_score = (
            len(core_a & core_b) / len(core_a | core_b)
            if core_a and core_b else 0.0
        )
        candidate_coverage = (
            len(core_a & core_b) / len(core_b)
            if core_a and core_b else 0.0
        )
        return max(token_score, char_score, core_token_score, candidate_coverage)

    candidates = _match_terms(suggestion)
    if suggestion.gloss:
        candidates.append(suggestion.gloss)
    return max((score_text(candidate) for candidate in candidates if candidate), default=0.0)


def best_match(said: str, pending: list[Suggestion]) -> tuple[Suggestion | None, float]:
    if not pending:
        return None, 0.0
    substring_hits = [
        (hit[0], -len(hit[1]), order, suggestion)
        for order, suggestion in enumerate(pending)
        if (hit := _first_substring_hit(said, suggestion)) is not None
    ]
    if substring_hits:
        _, _, _, suggestion = min(substring_hits)
        return suggestion, 1.0
    scored = [(s, match_score(said, s)) for s in pending]
    best, score = max(scored, key=lambda x: x[1])
    return (best, score) if score >= MATCH_THRESHOLD else (None, score)


def rank_matches(said: str, pending: Sequence[Suggestion]) -> tuple[MatchCandidate, ...]:
    """대기 제안 전부의 점수를 내림차순으로 돌려준다. 판정 근거 표시용."""
    scored = []
    for order, item in enumerate(pending):
        hit = _first_substring_hit(said, item)
        score = 1.0 if hit is not None else match_score(said, item)
        position = hit[0] if hit is not None else 10**9
        scored.append((MatchCandidate(item, round(score, 3)), position, order))
    scored.sort(key=lambda row: (-row[0].score, row[1], row[2]))
    return tuple(row[0] for row in scored)


def explain_match(said: str, pending: Sequence[Suggestion], *, via: str = "voice") -> SelectionReport:
    """내 발화가 어느 제안으로 판정되는지와 그 근거를 함께 만든다."""
    candidates = rank_matches(said, pending)
    best, score = best_match(said, list(pending))
    if best is None:
        return SelectionReport(
            said=said,
            chosen_index=4,
            chosen_text="그 외",
            score=score,
            threshold=MATCH_THRESHOLD,
            candidates=candidates,
            via=via,
        )
    return SelectionReport(
        said=said,
        chosen_index=best.index,
        chosen_text=best.text,
        score=score,
        threshold=MATCH_THRESHOLD,
        candidates=candidates,
        via=via,
    )
