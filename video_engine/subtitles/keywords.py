"""Pick words worth highlighting in captions."""
from __future__ import annotations

import re
from collections import Counter

from ai_engine.lexicons import (
    ACHIEVEMENT, EMOTION_STRONG, GAMEPLAY_ACTION, HUMOR, OPINION, STOPWORDS, STOPWORDS_MULTI, SURPRISE, clean_word_token,
)

SIGNAL_WORDS = set()
for _group in (HUMOR, SURPRISE, EMOTION_STRONG, ACHIEVEMENT, GAMEPLAY_ACTION, OPINION):
    for _term in _group:
        if " " not in _term:
            SIGNAL_WORDS.add(_term.lower())


def select_keywords(words: list[dict], limit: int = 6) -> set[str]:
    counts: Counter[str] = Counter()
    emphasis: Counter[str] = Counter()
    display: dict[str, str] = {}
    for item in words:
        token = clean_word_token(item.get("text", ""))
        if not token:
            continue
        low = token.lower()
        if len(low) < 3 or low in STOPWORDS or low in STOPWORDS_MULTI or low.isdigit():
            continue
        counts[low] += 1
        display.setdefault(low, token)
        if low in SIGNAL_WORDS:
            emphasis[low] += 2.5
        if len(low) >= 8:
            emphasis[low] += 0.8
        raw = item.get("text", "")
        if any(ch.isdigit() for ch in raw) and not raw.strip().strip(".,!?;:%").isdigit():
            emphasis[low] += 0.3
        if raw.rstrip().endswith("!") or raw.rstrip().endswith("?"):
            emphasis[low] += 0.8
    scored = sorted(counts.items(), key=lambda kv: (kv[1] + emphasis[kv[0]], len(kv[0])), reverse=True)
    return {word for word, _ in scored[:limit]}


def keyword_list_for_display(words: list[dict], limit: int = 6) -> list[str]:
    keys = select_keywords(words, limit)
    seen: set[str] = set()
    result: list[str] = []
    for item in words:
        token = clean_word_token(item.get("text", ""))
        low = token.lower()
        if low in keys and low not in seen:
            seen.add(low)
            result.append(token)
    return result
