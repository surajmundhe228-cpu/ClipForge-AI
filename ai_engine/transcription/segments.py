"""Turn word-level timestamps into sentence-like phrases and readable text."""
from __future__ import annotations

import re
from typing import Iterable

from ai_engine.lexicons import EXCLAIM_RE, QUESTION_RE, SENTENCE_END_RE
from ai_engine.types import Phrase, Word

NO_SPACE_LANGUAGES = {"zh", "ja", "th", "lo", "km", "my", "yue"}


def join_words(words: Iterable[Word], language: str | None = None) -> str:
    tokens = [w.text.strip() for w in words if w.text and w.text.strip()]
    if not tokens:
        return ""
    if (language or "").lower() in NO_SPACE_LANGUAGES:
        text = "".join(tokens)
    else:
        text = " ".join(tokens)
        text = re.sub(r"\s+([,.!?;:%…。，！？；：])", r"\1", text)
        text = re.sub(r"([(\[¿¡])\s+", r"\1", text)
        text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def build_phrases(
    words: list[Word],
    *,
    language: str | None = None,
    max_phrase_duration: float = 12.0,
    max_phrase_chars: int = 170,
    gap_break: float = 0.75,
) -> list[Phrase]:
    """Group words at pauses, sentence punctuation and sensible length limits."""
    clean = [w for w in words if w.text.strip() and w.end > w.start >= 0]
    clean.sort(key=lambda w: (w.start, w.end))
    if not clean:
        return []

    raw_groups: list[list[Word]] = []
    current: list[Word] = []
    for word in clean:
        if current:
            gap = word.start - current[-1].end
            duration = word.end - current[0].start
            chars = sum(len(w.text.strip()) + 1 for w in current)
            if gap >= gap_break or duration > max_phrase_duration or chars > max_phrase_chars:
                raw_groups.append(current)
                current = []
        current.append(word)
        token = word.text.strip()
        if SENTENCE_END_RE.search(token) and (word.end - current[0].start) >= 0.45:
            raw_groups.append(current)
            current = []
    if current:
        raw_groups.append(current)

    # Merge tiny orphan fragments (single short word) into a neighbour when timing allows.
    merged: list[list[Word]] = []
    for group in raw_groups:
        if merged:
            prev = merged[-1]
            gap = group[0].start - prev[-1].end
            short_prev = sum(len(w.text.strip()) for w in prev) < 12
            short_group = sum(len(w.text.strip()) for w in group) < 12
            if gap < 0.45 and (short_prev or short_group) and (group[-1].end - prev[0].start) <= max_phrase_duration + 2:
                prev.extend(group)
                continue
        merged.append(group)

    phrases: list[Phrase] = []
    previous_end = 0.0
    for index, group in enumerate(merged):
        text = join_words(group, language)
        if not text:
            continue
        phrases.append(Phrase(
            index=len(phrases),
            start=round(group[0].start, 3),
            end=round(group[-1].end, 3),
            text=text,
            words=list(group),
            pause_before=round(max(0.0, group[0].start - previous_end), 3),
            pause_after=0.0,
            ends_sentence=bool(SENTENCE_END_RE.search(text)),
            is_question=bool(QUESTION_RE.search(text)),
            is_exclamation=bool(EXCLAIM_RE.search(text)),
        ))
        previous_end = group[-1].end
    for i, phrase in enumerate(phrases):
        if i + 1 < len(phrases):
            phrase.pause_after = round(max(0.0, phrases[i + 1].start - phrase.end), 3)
    return phrases


def words_between(words: list[Word], start: float, end: float) -> list[Word]:
    """Return words that overlap a time window."""
    return [w for w in words if w.end > start + 0.01 and w.start < end - 0.01]


def merge_word_timestamps(segment_words: list[list[Word]]) -> list[Word]:
    """Flatten words from separate chunks and remove duplicates in overlap zones."""
    flat = sorted((w for group in segment_words for w in group), key=lambda w: (w.start, w.end))
    result: list[Word] = []
    for word in flat:
        if not word.text.strip() or word.end <= word.start:
            continue
        if result:
            last = result[-1]
            # Drop a repeated token with almost the same timing (chunk overlap).
            if word.text.strip().lower() == last.text.strip().lower() and abs(word.start - last.start) < 0.35:
                continue
            if word.start < last.start - 0.05:
                continue
        result.append(word)
    return result
