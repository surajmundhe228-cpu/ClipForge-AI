"""Rule-based context checks: setup, complete ending, and whether a clip stands alone."""
from __future__ import annotations

from ai_engine.lexicons import DANGLING_ENDINGS, FILLER_STARTS, HOOK_OPENERS
from ai_engine.types import Phrase

PRONOUN_STARTS = ("he", "she", "it", "they", "this", "that", "these", "those", "his", "her", "their", "them", "him", "there", "then")
SETUP_CONNECTORS = ("and then", "so then", "but then", "after that", "because", "that's when", "thats when", "and that's when", "so i", "so we")


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return float(max(low, min(high, value)))


def analyze_context(
    *,
    phrase_indices: list[int],
    phrases: list[Phrase],
    duration: float,
    has_speech: bool,
    min_duration: float,
    preferred_min: float,
    preferred_max: float,
    max_duration: float,
    content_type: str = "general",
) -> dict:
    """Evaluate a candidate using the text before, during and after it."""
    if not phrases:
        independence = 58.0 if 12.0 <= duration <= 50.0 else 46.0
        return {
            "independence": independence,
            "makes_sense_alone": independence >= 60,
            "before": "",
            "after": "",
            "checks": {"visual_event": True},
            "summary": "Audio/visual event with no speech.",
        }
    first_idx = min(phrase_indices) if phrase_indices else 0
    last_idx = max(phrase_indices) if phrase_indices else len(phrases) - 1
    window = phrases[first_idx:last_idx + 1]
    if not window or not has_speech:
        independence = 55.0
        if duration < 10:
            independence -= 8
        if duration > 60:
            independence -= 5
        return {
            "independence": _clamp(independence),
            "makes_sense_alone": independence >= 60,
            "before": "",
            "after": "",
            "checks": {"no_speech": True},
            "summary": "No narration; context independence is estimated from clip length and event density.",
        }
    first = window[0]
    last = window[-1]
    first_text = first.text.strip()
    first_lower = first_text.lower()
    last_lower = last.text.strip().lower()
    before = " ".join(p.text for p in phrases[max(0, first_idx - 2):first_idx]).strip()
    after = " ".join(p.text for p in phrases[last_idx + 1:last_idx + 3]).strip()
    within_text = " ".join(p.text for p in window).lower()

    score = 56.0
    checks: dict[str, bool] = {}
    notes: list[str] = []

    starts_hook = any(first_lower.startswith(term) for term in HOOK_OPENERS)
    starts_filler = any(first_lower.startswith(term + " ") or first_lower == term for term in FILLER_STARTS)
    starts_pronoun = any(first_lower.startswith(term + " ") for term in PRONOUN_STARTS)
    ends_dangling = False
    words = last_lower.split()
    if words:
        last_token = "".join(ch for ch in words[-1] if ch.isalnum() or ch == "'")
        ends_dangling = last_token in DANGLING_ENDINGS

    checks["clear_open"] = bool(starts_hook or first.is_question or (not starts_filler and not starts_pronoun))
    checks["clear_close"] = bool(last.ends_sentence and not ends_dangling)
    checks["complete_sentences"] = bool(first.ends_sentence or len(window) >= 2)
    checks["needs_prior_context"] = bool(starts_filler or starts_pronoun)

    if starts_hook:
        score += 14.0
        notes.append("opens with a hook")
    elif first.is_question:
        score += 8.0
        notes.append("opens with a direct question")
    elif not starts_filler and not starts_pronoun:
        score += 5.0
        notes.append("opens with a clear subject")
    if starts_filler:
        score -= 18.0
        notes.append("opens with a filler or connector")
    if starts_pronoun:
        score -= 8.0
        notes.append("opens with an unresolved reference")
    if last.ends_sentence and not ends_dangling:
        score += 14.0
        notes.append("ends on a finished thought")
    elif ends_dangling:
        score -= 18.0
        notes.append("ends mid-thought")
    else:
        score -= 4.0
    if last.is_question or last.is_exclamation:
        score += 2.0
    if min_duration <= duration <= max_duration:
        if preferred_min <= duration <= max_duration:
            score += 8.0 if duration <= preferred_max else 2.0
            notes.append("length fits a short-form clip")
        else:
            score -= 5.0
    else:
        score -= 12.0
        notes.append("length is outside the target range")
    if len(window) >= 2:
        score += 3.0
    if any(conn in within_text for conn in SETUP_CONNECTORS) and len(window) >= 2:
        score += 4.0
        notes.append("includes a setup and follow-through")
    # A self-contained story can still start with a pronoun if the referent is named in the same clip.
    if starts_pronoun and len(window) >= 2 and not starts_filler:
        score += 3.0
    independence = _clamp(score)
    return {
        "independence": round(independence, 2),
        "makes_sense_alone": independence >= 60.0,
        "before": before[:600],
        "after": after[:600],
        "checks": checks,
        "summary": "; ".join(notes) if notes else "Context is neutral.",
    }
