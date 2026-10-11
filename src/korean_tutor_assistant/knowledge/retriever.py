"""자연어 질문을 공식 한국어 규칙에 연결하는 로컬 검색 계층.

작은 로컬 모델이 규칙명을 직접 추론하게 두지 않고, 질문 속 단어·발음·변화
패턴을 먼저 찾는다. 모델은 검색된 근거를 학습자에게 설명하는 역할만 맡는다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import unicodedata
from typing import Any

from ..models import Utterance


def _knowledge_root() -> Path:
    override = os.environ.get("KTA_KNOWLEDGE_DIR")
    if override:
        return Path(override).expanduser()
    bundled = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
    if bundled.is_dir():
        return bundled
    return Path(__file__).resolve().parents[3] / "knowledge_base"


_RULE_INDEX_PATH = _knowledge_root() / "pronunciation_rules.json"
_MARKDOWN_ROOT = _knowledge_root() / "official" / "markdown"

_PRONUNCIATION_CUES = (
    "발음",
    "읽",
    "소리",
    "왜",
    "바뀌",
    "변하",
    "이동",
    "옮겨",
    "넘어",
    "받침",
    "자음",
    "모음",
    "된소리",
    "거센소리",
    "연음",
    "두음",
    "구개음화",
    "비음화",
    "유음화",
    "사이시옷",
    "치찰",
    "pronounc",
    "sound",
    "read",
    "発音",
    "読む",
    "読み",
    "音",
    "なぜ",
    "どうして",
)
_SEARCH_STOPWORDS = {
    "발음",
    "어떻게",
    "왜",
    "이",
    "그",
    "저",
    "것",
    "거",
    "이것",
    "저것",
    "처럼",
    "같이",
    "해요",
    "하나요",
    "되나요",
    "인가요",
    "말해",
    "알려",
    "설명",
    "문장",
    "표현",
}
_TOKEN_RE = re.compile(r"[가-힣]{2,}|[A-Za-z]{2,}|[ㄱ-ㅎㅏ-ㅣ]+|\d+")

_SOURCE_URLS = {
    "korean-orthography.md": "https://korean.go.kr/kornorms/m/m_regltn.do",
    "standard-language-pronunciation.md": (
        "https://korean.go.kr/kornorms/m/m_regltn.do?regltn_code=0002"
    ),
    "loanword-orthography.md": (
        "https://korean.go.kr/kornorms/m/m_regltn.do?regltn_code=0003"
    ),
    "romanization.md": (
        "https://korean.go.kr/kornorms/m/m_regltn.do?regltn_code=0004"
    ),
}


def _compact(text: str) -> str:
    """검색용으로 공백·문장부호를 제거한다."""
    normalized = unicodedata.normalize("NFKC", text).lower()
    return re.sub(
        r"[^0-9a-z가-힣\u1100-\u11ff\u3131-\u318eぁ-ヿ一-龯]+",
        "",
        normalized,
    )


def _tokens(text: str) -> set[str]:
    return {
        token.lower()
        for token in _TOKEN_RE.findall(unicodedata.normalize("NFKC", text))
        if token.lower() not in _SEARCH_STOPWORDS
    }


def _search_terms(text: str) -> set[str]:
    terms = _tokens(text)
    for phrase in re.findall(r"[가-힣]{1,8}\s*/\s*[가-힣]{1,8}", text):
        compact_phrase = phrase.replace(" ", "")
        terms.add(compact_phrase)
        terms.update(part for part in compact_phrase.split("/") if part)
    return terms


def _context_text(context: Sequence[Utterance] | None) -> str:
    rows = list(context or ())[-6:]
    return "\n".join(f"{row.speaker_label}: {row.text}" for row in rows)


def _has_pronunciation_signal(text: str) -> bool:
    compact = _compact(text)
    return any(_compact(cue) in compact for cue in _PRONUNCIATION_CUES)


@dataclass(frozen=True)
class PronunciationExample:
    form: str
    pronunciation: str
    change: str
    note: str = ""


@dataclass(frozen=True)
class RuleSource:
    name: str
    clause: str
    file: str
    url: str


@dataclass(frozen=True)
class PronunciationRule:
    rule_id: str
    title: str
    category: str
    aliases: tuple[str, ...]
    keywords: tuple[str, ...]
    patterns: tuple[str, ...]
    summary: str
    condition: str
    examples: tuple[PronunciationExample, ...]
    source: RuleSource


@dataclass(frozen=True)
class KnowledgeHit:
    """질문 하나에 대해 검색된 규칙과 일치 근거."""

    rule: PronunciationRule
    score: float
    evidence: tuple[str, ...]
    examples: tuple[PronunciationExample, ...]


@dataclass(frozen=True)
class _MarkdownChunk:
    file: Path
    heading: str
    text: str


def _rule_from_json(row: dict[str, Any]) -> PronunciationRule:
    source_row = row.get("source") or {}
    source_file = str(source_row.get("file", "")).strip()
    source = RuleSource(
        name=str(source_row.get("name", "공식 한국어 규정")).strip(),
        clause=str(source_row.get("clause", "")).strip(),
        file=source_file,
        url=str(
            source_row.get("url")
            or _SOURCE_URLS.get(Path(source_file).name, "")
        ).strip(),
    )
    examples = tuple(
        PronunciationExample(
            form=str(example.get("form", "")).strip(),
            pronunciation=str(example.get("pronunciation", "")).strip(),
            change=str(example.get("change", "")).strip(),
            note=str(example.get("note", "")).strip(),
        )
        for example in row.get("examples", ())
        if isinstance(example, dict) and str(example.get("form", "")).strip()
    )
    return PronunciationRule(
        rule_id=str(row.get("id", "")).strip(),
        title=str(row.get("title", "")).strip(),
        category=str(row.get("category", "")).strip(),
        aliases=tuple(
            str(item).strip()
            for item in row.get("aliases", ())
            if str(item).strip()
        ),
        keywords=tuple(
            str(item).strip()
            for item in row.get("keywords", ())
            if str(item).strip()
        ),
        patterns=tuple(
            str(item).strip()
            for item in row.get("patterns", ())
            if str(item).strip()
        ),
        summary=str(row.get("summary", "")).strip(),
        condition=str(row.get("condition", "")).strip(),
        examples=examples,
        source=source,
    )


class PronunciationRetriever:
    """발음 변화 사전에서 규칙명을 모르는 질문도 검색한다."""

    def __init__(self, index_path: Path | None = None) -> None:
        self.index_path = index_path or _RULE_INDEX_PATH
        self.rules = self._load_rules()

    def _load_rules(self) -> tuple[PronunciationRule, ...]:
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ()
        rows = raw.get("rules", []) if isinstance(raw, dict) else []
        if not isinstance(rows, list):
            return ()
        return tuple(
            _rule_from_json(row)
            for row in rows
            if isinstance(row, dict) and str(row.get("id", "")).strip()
        )

    @staticmethod
    def _score_rule(
        rule: PronunciationRule,
        query: str,
        search_text: str,
    ) -> tuple[float, tuple[str, ...], tuple[PronunciationExample, ...]]:
        query_compact = _compact(query)
        search_compact = _compact(search_text)
        score = 0.0
        evidence: list[str] = []
        examples: list[PronunciationExample] = []

        def add_match(label: str, points: float) -> None:
            nonlocal score
            if label not in evidence:
                evidence.append(label)
                score += points

        for alias in rule.aliases:
            compact_alias = _compact(alias)
            if compact_alias and compact_alias in search_compact:
                add_match(alias, min(8.0, max(2.0, len(compact_alias) / 2)))

        for keyword in rule.keywords:
            compact_keyword = _compact(keyword)
            if (
                len(compact_keyword) > 1
                and compact_keyword in search_compact
            ):
                add_match(keyword, 2.0)

        for pattern in rule.patterns:
            try:
                matched = re.search(pattern, search_text, re.IGNORECASE)
            except re.error:
                matched = None
            if matched:
                add_match(matched.group(0), 5.0)

        for example in rule.examples:
            compact_form = _compact(example.form)
            compact_pronunciation = _compact(example.pronunciation)
            matched_example = False
            if compact_form and compact_form in search_compact:
                add_match(example.form, 9.0)
                matched_example = True
            if (
                compact_pronunciation
                and compact_pronunciation in search_compact
            ):
                add_match(example.pronunciation, 7.0)
                matched_example = True
            if matched_example:
                examples.append(example)

        if _compact(rule.title) in query_compact:
            add_match(rule.title, 6.0)

        # 한글 질문의 핵심 변화 표기(예: ㄷ→ㅈ)를 직접 말한 경우를 강화한다.
        query_tokens = _tokens(query)
        for token in query_tokens:
            if len(token) == 1 and token in {"ㄷ", "ㅌ", "ㅈ", "ㅊ", "ㄱ", "ㅇ", "ㄴ", "ㅂ", "ㅁ", "ㄹ", "ㅎ", "ㅅ", "ㅆ", "ㅉ"}:
                if token in rule.keywords:
                    add_match(token, 2.5)

        return score, tuple(evidence), tuple(examples)

    def find(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None = None,
        limit: int = 3,
    ) -> tuple[KnowledgeHit, ...]:
        """질문에서 발음 변화 후보를 찾아 점수순으로 반환한다."""
        if not query.strip() or not _has_pronunciation_signal(query):
            return ()

        context = _context_text(conversation_context)
        search_text = f"{query}\n{context}"
        hits: list[KnowledgeHit] = []
        for rule in self.rules:
            score, evidence, examples = self._score_rule(
                rule,
                query,
                search_text,
            )
            if score < 4.0:
                continue
            hits.append(KnowledgeHit(rule, score, evidence, examples))

        hits.sort(
            key=lambda item: (
                item.score,
                len(item.examples),
                -self.rules.index(item.rule),
            ),
            reverse=True,
        )
        return tuple(hits[:limit])

    @staticmethod
    def format_hit(hit: KnowledgeHit) -> str:
        rule = hit.rule
        example_rows = hit.examples or rule.examples[:3]
        examples = "; ".join(
            f"{item.form} {item.pronunciation} ({item.change})"
            for item in example_rows[:3]
        )
        source = f"{rule.source.name} {rule.source.clause}"
        return (
            f"[발음 규칙] {rule.title} · {rule.category}\n"
            f"핵심: {rule.summary}\n"
            f"조건: {rule.condition}\n"
            f"예시: {examples}\n"
            f"근거: {source} · {rule.source.url}"
        )

    def context_for(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None = None,
        limit: int = 3,
    ) -> str:
        return "\n\n".join(
            self.format_hit(hit)
            for hit in self.find(query, conversation_context, limit=limit)
        )

    def answer_for(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None = None,
        detailed: bool = False,
    ) -> str | None:
        """LLM 장애 시에도 발음 질문에 근거 있는 최소 답변을 제공한다."""
        hits = self.find(query, conversation_context, limit=1)
        if not hits:
            return None
        hit = hits[0]
        rule = hit.rule
        example = (hit.examples or rule.examples)[0]
        form_parts = [part.strip() for part in example.form.split("→", 1)]
        display_form = form_parts[-1]
        if example.pronunciation.startswith("["):
            opening = f"단어 ‘{display_form}’는 {example.pronunciation}로 발음돼요."
        else:
            opening = f"‘{display_form}’은 {example.pronunciation}입니다."
        answer = f"{opening} {rule.summary} {rule.condition}"
        if detailed:
            if len(form_parts) == 2:
                example_explanation = (
                    f" 예를 들면 ‘{form_parts[0]}’가 ‘{form_parts[1]}’로 "
                    f"정착한 것은 {example.change}와 관련됩니다."
                )
            else:
                example_explanation = (
                    f" 예를 들면 ‘{display_form}’는 {example.pronunciation}이고, "
                    f"{example.change}와 관련됩니다."
                )
            answer += example_explanation
        return answer


class LocalKnowledgeBase:
    """구조화된 발음 인덱스와 공식 Markdown 검색을 함께 제공한다."""

    def __init__(
        self,
        rule_index_path: Path | None = None,
        markdown_root: Path | None = None,
    ) -> None:
        self.pronunciation = PronunciationRetriever(rule_index_path)
        self.markdown_root = markdown_root or _MARKDOWN_ROOT
        self._chunks: tuple[_MarkdownChunk, ...] | None = None

    def pronunciation_hits(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None = None,
        limit: int = 3,
    ) -> tuple[KnowledgeHit, ...]:
        return self.pronunciation.find(query, conversation_context, limit)

    def answer_for(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None = None,
        detailed: bool = False,
    ) -> str | None:
        return self.pronunciation.answer_for(
            query,
            conversation_context,
            detailed,
        )

    def context_for(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None = None,
        limit: int = 3,
    ) -> str:
        pronunciation_context = self.pronunciation.context_for(
            query,
            conversation_context,
            limit=limit,
        )
        if pronunciation_context:
            return pronunciation_context
        return self._markdown_context(query, conversation_context, limit)

    def _load_chunks(self) -> tuple[_MarkdownChunk, ...]:
        if self._chunks is not None:
            return self._chunks
        if not self.markdown_root.exists():
            self._chunks = ()
            return self._chunks

        files = sorted(
            path
            for path in self.markdown_root.rglob("*.md")
            if path.name.lower() != "readme.md"
        )
        chunks: list[_MarkdownChunk] = []
        for path in files:
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            is_grammar_item = path.parent.name == "grammar-items"
            heading = path.stem
            if is_grammar_item:
                for index, line in enumerate(lines[:-1]):
                    if line.strip() == "문법/표현":
                        candidate = lines[index + 1].strip()
                        if candidate:
                            heading = candidate
                            break
                detail_index = next(
                    (
                        index
                        for index, line in enumerate(lines)
                        if "상세 정보" in line
                    ),
                    0,
                )
                lines = lines[detail_index:]
            buffer: list[str] = []
            for line in lines:
                if line.startswith("#") and buffer:
                    text = "\n".join(buffer).strip()
                    if text:
                        chunks.append(_MarkdownChunk(path, heading, text))
                    buffer = []
                if line.startswith("#"):
                    heading = line.lstrip("#").strip()
                buffer.append(line)
            text = "\n".join(buffer).strip()
            if text:
                chunks.append(_MarkdownChunk(path, heading, text))
        self._chunks = tuple(chunks)
        return self._chunks

    @staticmethod
    def _chunk_score(chunk: _MarkdownChunk, search_text: str) -> float:
        query_tokens = _search_terms(search_text)
        if not query_tokens:
            return 0.0
        chunk_compact = _compact(chunk.text)
        heading_compact = _compact(chunk.heading)
        score = 0.0
        for token in query_tokens:
            compact_token = _compact(token)
            if "/" in token and compact_token in chunk_compact:
                score += 8.0
            elif compact_token and compact_token in heading_compact:
                score += 6.0
            elif compact_token and compact_token in chunk_compact:
                score += 1.0 if len(compact_token) < 3 else 2.0
        if _compact(search_text) in chunk_compact and len(_compact(search_text)) >= 5:
            score += 4.0
        return score

    def _markdown_context(
        self,
        query: str,
        conversation_context: Sequence[Utterance] | None,
        limit: int,
    ) -> str:
        search_text = f"{query}\n{_context_text(conversation_context)}"
        explicit_phrases = [
            _compact(phrase)
            for phrase in re.findall(
                r"[가-힣]{1,8}\s*/\s*[가-힣]{1,8}",
                query,
            )
        ]
        chunks = self._load_chunks()
        if explicit_phrases:
            exact_chunks = [
                chunk
                for chunk in chunks
                if any(
                    phrase in _compact(chunk.text)
                    or phrase in _compact(chunk.heading)
                    for phrase in explicit_phrases
                )
            ]
            if exact_chunks:
                chunks = tuple(exact_chunks)
        scored = [
            (self._chunk_score(chunk, search_text), chunk)
            for chunk in chunks
        ]
        scored = [(score, chunk) for score, chunk in scored if score >= 3.0]
        scored.sort(key=lambda item: item[0], reverse=True)
        blocks: list[str] = []
        for _score, chunk in scored[:limit]:
            source_name = chunk.file.name
            url = _SOURCE_URLS.get(source_name, "")
            if chunk.file.parent.name == "grammar-items":
                item_id = chunk.file.stem.lstrip("0") or "0"
                url = (
                    "https://kcenter.korean.go.kr/kcenter/search/"
                    f"dgrammar/view.do?id={item_id}&mode=view"
                )
            snippet = chunk.text[:1400].strip()
            blocks.append(
                f"[공식 한국어 자료] {chunk.heading}\n"
                f"{snippet}\n"
                f"출처: {source_name} · {url}"
            )
        return "\n\n".join(blocks)


@lru_cache(maxsize=1)
def get_default_knowledge_base() -> LocalKnowledgeBase:
    """앱과 fallback이 같은 읽기 전용 인덱스를 공유한다."""
    return LocalKnowledgeBase()
