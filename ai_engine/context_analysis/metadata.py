"""Accurate titles, descriptions, hashtags and captions.

Rule-based extraction works locally at zero cost. A local Ollama model can refine the result.
Misleading clickbait is not generated.
"""
from __future__ import annotations

import re
from collections import Counter

from ai_engine.lexicons import (
    ACHIEVEMENT, CATEGORY_LABELS, EMOTION_STRONG, FILLER_STARTS, GAMEPLAY_ACTION, HOOK_OPENERS, HUMOR,
    MOMENT_CATEGORY_LABELS, OPINION, STOPWORDS, STOPWORDS_MULTI, STORYTELLING, SURPRISE, clean_word_token, count_terms,
    matched_terms,
)
from ai_engine.types import Phrase

CATEGORY_HASHTAGS = {
    "gaming": ["#gaming", "#gameplay"],
    "podcast": ["#podcast", "#podcastclips"],
    "interview": ["#interview", "#story"],
    "irl": ["#irl", "#livestream"],
    "reaction": ["#reaction", "#reacts"],
    "educational": ["#learn", "#explained"],
    "commentary": ["#commentary", "#opinion"],
    "general": ["#entertainment", "#clips"],
}

MOMENT_HASHTAGS = {
    "funny": "#funny", "shocking": "#shocking", "emotional": "#emotional", "opinion": "#hottake",
    "storytelling": "#storytime", "achievement": "#clutch", "gameplay": "#gamingclips",
    "reaction": "#reaction", "interaction": "#banter", "visual_highlight": "#highlight",
    "audio_highlight": "#highlight", "general": "#moment",
}


def extract_keywords(text: str, limit: int = 6) -> list[str]:
    tokens = re.findall(r"[^\W\d_][\w'\-]*", text or "", flags=re.UNICODE)
    cleaned: list[str] = []
    for token in tokens:
        word = token.strip("'-").lower()
        if len(word) < 3 or word in STOPWORDS or word in STOPWORDS_MULTI or word.isdigit():
            continue
        cleaned.append(word)
    if not cleaned:
        return []
    counts = Counter(cleaned)
    first_pos: dict[str, int] = {}
    for idx, word in enumerate(cleaned):
        first_pos.setdefault(word, idx)
    ranked = sorted(counts.items(), key=lambda item: (item[1] * (1.0 + min(len(item[0]), 12) / 14.0), -first_pos[item[0]]), reverse=True)
    return [word for word, _ in ranked[:limit]]


def _hashtag_from_word(word: str) -> str:
    parts = [p for p in re.split(r"[-_']+", word) if p]
    if not parts:
        return ""
    if len(parts) > 1 or len(word) <= 3:
        tag = "".join(p[:1].upper() + p[1:] for p in parts)
    else:
        tag = word
    tag = re.sub(r"[^\w]", "", tag, flags=re.UNICODE)
    return f"#{tag}" if len(tag) >= 3 else ""


def sanitize_hashtags(values, fallback: list[str]) -> list[str]:
    result: list[str] = []
    if isinstance(values, str):
        values = values.split()
    for item in values or []:
        tag = re.sub(r"\s+", "", str(item))
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = "#" + tag
        tag = "#" + re.sub(r"[^\w]", "", tag[1:], flags=re.UNICODE)
        if len(tag) < 3 or len(tag) > 28:
            continue
        if tag.lower() in ("#viral", "#fyp", "#foryou", "#trending"):
            # Avoid empty reach-bait tags; keep hashtags tied to content.
            continue
        if all(tag.lower() != existing.lower() for existing in result):
            result.append(tag)
        if len(result) >= 6:
            break
    for tag in fallback:
        if len(result) >= 3:
            break
        if all(tag.lower() != existing.lower() for existing in result):
            result.append(tag)
    return result[:6]


def _clean_title(text: str, limit: int = 74) -> str:
    title = re.sub(r"\s+", " ", text or "").strip().strip('"“”')
    title = title.replace(" ,", ",")
    if not title:
        return ""
    if len(title) > limit:
        cut = title[:limit - 1]
        if " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        title = cut.rstrip(" ,;:-") + "…"
    if title and title[0].islower():
        title = title[0].upper() + title[1:]
    return title


def _fallback_title(phrases: list[Phrase], transcript: str, *, content_type: str, category: str, start: float) -> str:
    best_text = ""
    best_score = -1e9
    candidates: list[str] = []
    for i, phrase in enumerate(phrases):
        text = phrase.text.strip()
        if not text:
            continue
        if len(text) < 20 and i + 1 < len(phrases):
            combined = f"{text} {phrases[i + 1].text.strip()}"
            if len(combined) <= 120:
                candidates.append(combined)
        candidates.append(text)
    for text in candidates:
        length = len(text)
        if length < 12:
            continue
        score = 0.0
        if 28 <= length <= 72:
            score += 8
        elif 16 <= length <= 95:
            score += 3
        else:
            score -= 6
        low = text.lower()
        if any(low.startswith(term) for term in HOOK_OPENERS):
            score += 7
        score += 3.5 * min(3, count_terms(text, HUMOR + SURPRISE))
        score += 2.5 * min(3, count_terms(text, EMOTION_STRONG + ACHIEVEMENT + GAMEPLAY_ACTION))
        score += 2.0 * min(2, count_terms(text, OPINION + STORYTELLING))
        if text.rstrip().endswith("?"):
            score += 4
        if text.rstrip().endswith("!"):
            score += 2
        if any(low.startswith(term + " ") for term in FILLER_STARTS):
            score -= 5
        if len(text) > 110:
            score -= 5
        if score > best_score:
            best_score = score
            best_text = text
    if not best_text:
        best_text = transcript.strip()[:80] or f"{MOMENT_CATEGORY_LABELS.get(category, 'Highlight')} at {int(start // 60):02d}:{int(start % 60):02d}"
    title = _clean_title(best_text)
    title = re.sub(r"[.]+$", "", title).strip() if not title.endswith("?") and not title.endswith("!") else title
    return title or f"{CATEGORY_LABELS.get(content_type, 'Video')} highlight"


def _fallback_description(transcript: str, *, content_type: str, category: str, duration: float, source_title: str) -> str:
    clean = re.sub(r"\s+", " ", transcript).strip()
    if clean:
        excerpt = clean if len(clean) <= 280 else clean[:277].rsplit(" ", 1)[0] + "…"
        return excerpt
    label = MOMENT_CATEGORY_LABELS.get(category, "highlight").lower()
    source = f" from “{source_title.strip()[:90]}”" if source_title.strip() else ""
    return f"A {int(round(duration))}-second {label}{source}, selected from the audio and visual signals in the video."


def fallback_metadata(
    *,
    phrases: list[Phrase],
    transcript: str,
    content_type: str,
    category: str,
    duration: float,
    start: float,
    source_title: str = "",
) -> dict:
    title = _fallback_title(phrases, transcript, content_type=content_type, category=category, start=start)
    description = _fallback_description(transcript, content_type=content_type, category=category, duration=duration, source_title=source_title)
    keywords = extract_keywords(transcript, limit=5)
    # Prefer words that matter to the moment type, then general keywords.
    signal_words: list[str] = []
    low = (transcript or "").lower()
    for term in HUMOR + SURPRISE + EMOTION_STRONG + ACHIEVEMENT + GAMEPLAY_ACTION + OPINION:
        if " " in term or term in signal_words:
            continue
        if count_terms(low, [term]) > 0:
            signal_words.append(term)
        if len(signal_words) >= 2:
            break
    # Prefer strong moment words, then content words. Keep keyword tags limited; category tags fill the rest.
    keyword_tags = [_hashtag_from_word(w) for w in (signal_words + keywords[:3])]
    keyword_tags = [t for t in keyword_tags if t][:3]
    fallback = ["#shorts", "#reels"] + CATEGORY_HASHTAGS.get(content_type, CATEGORY_HASHTAGS["general"])
    moment_tag = MOMENT_HASHTAGS.get(category)
    if moment_tag and moment_tag not in fallback:
        fallback.insert(2, moment_tag)
    hashtags = sanitize_hashtags(keyword_tags + fallback, fallback)
    excerpt = re.sub(r"\s+", " ", transcript).strip()
    if len(excerpt) > 120:
        excerpt = excerpt[:117].rsplit(" ", 1)[0] + "…"
    caption_bits = [title]
    if excerpt and excerpt.lower() not in title.lower():
        caption_bits.append(excerpt)
    caption = "\n\n".join(caption_bits) + "\n\n" + " ".join(hashtags)
    return {"title": title, "description": description, "hashtags": hashtags, "caption": caption[:380], "source": "local_rules"}


def validate_llm_metadata(parsed: dict | None, fallback: dict) -> dict:
    if not isinstance(parsed, dict):
        return {**fallback}
    title = str(parsed.get("title") or "").strip()
    if len(title) < 8 or len(title) > 90:
        title = fallback["title"]
    elif len(title) > 14 and title.isupper():
        title = title.title()
    title = re.sub(r"\s+", " ", title)
    # Reject classic misleading clickbait phrases.
    if re.search(r"(you won'?t believe|gone wrong|must see|shocking truth|will blow your mind)", title, re.I):
        title = fallback["title"]
    description = str(parsed.get("description") or "").strip()
    if len(description) < 12 or len(description) > 500:
        description = fallback["description"]
    hashtags = sanitize_hashtags(parsed.get("hashtags"), fallback["hashtags"])
    caption = str(parsed.get("caption") or "").strip()
    if len(caption) < 12 or len(caption) > 350:
        caption = fallback["caption"]
    elif not any(tag.lower() in caption.lower() for tag in hashtags[:2]):
        caption = caption.rstrip() + "\n\n" + " ".join(hashtags)
    return {
        "title": title, "description": description, "hashtags": hashtags, "caption": caption[:380], "source": "local_llm",
    }
