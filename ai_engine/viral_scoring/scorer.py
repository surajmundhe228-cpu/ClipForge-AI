"""Transparent 0-100 candidate scoring for ClipForge AI.

Weights: hook 20%, entertainment 20%, emotional 15%, unexpected 15%, shareable 15%,
context independence 10%, audio and visual quality 5%. Each feature is scored 0-100.
These are heuristic signals; no score guarantees virality.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from ai_engine.lexicons import (
    ACHIEVEMENT, DANGLING_ENDINGS, EMOTION_STRONG, FILLER_STARTS, GAMEPLAY_ACTION, HOOK_OPENERS, HUMOR,
    MOMENT_CATEGORY_LABELS, OPINION, STORYTELLING, SURPRISE, count_terms, matched_terms,
)
from ai_engine.types import Phrase
from ai_engine.viral_scoring.weights import WEIGHT_KEYS, normalize_weights

MOMENT_CATEGORIES = ["funny", "shocking", "emotional", "opinion", "storytelling", "achievement", "gameplay", "reaction", "interaction", "general"]


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return float(max(low, min(high, value)))


def _slice(series: list[float] | np.ndarray, step: float, start: float, end: float) -> np.ndarray:
    arr = np.asarray(series, dtype=np.float32)
    if arr.size == 0 or step <= 0:
        return np.zeros(0, dtype=np.float32)
    first = max(0, int(np.floor(start / step)))
    last = min(arr.size, int(np.ceil(end / step)))
    if last <= first:
        first = min(arr.size - 1, first)
        last = first + 1
    return arr[first:last]


def _mean(arr: np.ndarray, default: float = 0.0) -> float:
    return float(np.mean(arr)) if arr.size else default


def _max(arr: np.ndarray, default: float = 0.0) -> float:
    return float(np.max(arr)) if arr.size else default


def _std(arr: np.ndarray) -> float:
    return float(np.std(arr)) if arr.size else 0.0


def audio_visual_slice(audio: dict, visual: dict, start: float, end: float) -> dict:
    a_step = float(audio.get("step") or 0.5)
    reaction = _slice(audio.get("reaction", []), a_step, start, end)
    energy = _slice(audio.get("energy", []), a_step, start, end)
    speech = _slice(audio.get("speech", []), a_step, start, end)
    v_frames = [f for f in (visual.get("frames") or []) if start - 0.5 <= float(f.get("time", -1)) < end + 0.5]
    motions = np.array([float(f.get("motion") or 0.0) for f in v_frames], dtype=np.float32)
    face_acts = np.array([float(f.get("face_activity") or 0.0) for f in v_frames], dtype=np.float32)
    face_counts = np.array([int(f.get("face_count") or 0) for f in v_frames], dtype=np.int32)
    cuts = sum(1 for f in v_frames if f.get("scene_cut"))
    return {
        "a_step": a_step,
        "reaction_arr": reaction.astype(np.float32),
        "energy_arr": energy.astype(np.float32),
        "speech_arr": speech.reshape(-1),
        "reaction_mean": _mean(reaction),
        "reaction_max": _max(reaction),
        "reaction_std": _std(reaction),
        "energy_mean": _mean(energy),
        "energy_std": _std(energy),
        "speech_ratio": _mean((speech > 0.15).astype(np.float32)) if speech.size else 0.0,
        "visual_frames": v_frames,
        "motion_mean": _mean(motions),
        "motion_max": _max(motions),
        "face_activity_mean": _mean(face_acts),
        "face_activity_max": _max(face_acts),
        "face_frames_ratio": float(np.mean(face_counts > 0)) if face_counts.size else 0.0,
        "avg_faces": _mean(face_counts.astype(np.float32)),
        "scene_cuts": int(cuts),
    }


def _text_signals(text: str, phrases: list[Phrase], duration: float) -> dict:
    first = phrases[0].text.strip().lower() if phrases else ""
    last = phrases[-1].text.strip().lower() if phrases else ""
    words = text.split()
    word_count = len(words)
    # Leading filler / pronoun checks on the first few tokens
    first_tokens = first[:60]
    starts_filler = any(first_tokens.startswith(term + " ") or first_tokens == term for term in FILLER_STARTS)
    starts_hook = any(first_tokens.startswith(term) for term in HOOK_OPENERS)
    last_word_clean = ""
    if words:
        last_word_clean = "".join(ch for ch in last.split()[-1].lower() if ch.isalnum() or ch == "'") if last.split() else ""
    ends_dangling = last_word_clean in DANGLING_ENDINGS or last.rstrip().endswith((",", "and", "but", "because", "so", "-"))
    counts = {
        "humor": count_terms(text, HUMOR),
        "surprise": count_terms(text, SURPRISE),
        "emotion": count_terms(text, EMOTION_STRONG),
        "opinion": count_terms(text, OPINION),
        "storytelling": count_terms(text, STORYTELLING),
        "achievement": count_terms(text, ACHIEVEMENT),
        "gameplay": count_terms(text, GAMEPLAY_ACTION),
        "direct_address": count_terms(text, ["you", "your", "you're", "chat", "guys", "bro", "dude", "everyone"]),
    }
    questions = count_terms(text, ["?"]) + text.count("?")
    exclamations = text.count("!")
    hook_terms = matched_terms(" ".join(p.text for p in phrases[:2]), HOOK_OPENERS)
    return {
        "word_count": word_count,
        "word_rate": round(word_count / max(1.0, duration), 2),
        "first_phrase": first,
        "last_phrase": last,
        "starts_filler": bool(starts_filler),
        "starts_hook": bool(starts_hook),
        "hook_terms": hook_terms[:4],
        "ends_dangling": bool(ends_dangling),
        "first_is_question": bool(phrases and phrases[0].is_question),
        "first_is_exclamation": bool(phrases and phrases[0].is_exclamation),
        "questions": questions,
        "exclamations": exclamations,
        "ends_sentence": bool(phrases and phrases[-1].ends_sentence),
        "phrase_count": len(phrases),
        **counts,
    }


def _category_for(text_signals: dict, av: dict, content_type: str, has_speech: bool) -> tuple[str, float]:
    if not has_speech:
        if content_type == "gaming":
            return "gameplay", 0.8
        visual_strength = 0.5 * av["motion_max"] + 0.35 * av["face_activity_max"] + 0.12 * min(3, av["scene_cuts"])
        audio_strength = 0.65 * av["reaction_max"] + 0.3 * av["reaction_mean"]
        if audio_strength >= visual_strength and av["reaction_max"] >= 0.35:
            return "audio_highlight", 0.7
        if visual_strength >= 0.25:
            return "visual_highlight", 0.7
        return "general", 0.4

    t = text_signals
    scores = {
        "funny": 5.0 + 2.8 * t["humor"] + 12.0 * av["reaction_mean"] + 8.0 * av["reaction_max"] + 3.0 * t["exclamations"],
        "shocking": 4.0 + 2.9 * t["surprise"] + 16.0 * av["reaction_max"] + 7.0 * av["reaction_mean"]
                    + 4.0 * min(3, av["scene_cuts"]) + 5.0 * t["exclamations"],
        "emotional": 4.0 + 2.6 * t["emotion"] + 9.0 * av["reaction_mean"] + 18.0 * av["reaction_std"] + 5.0 * t["exclamations"],
        "opinion": 6.0 + 3.2 * t["opinion"] + 1.2 * t["direct_address"],
        "storytelling": 5.0 + 3.0 * t["storytelling"] + 0.12 * min(40.0, t["word_count"]) + 3.0 * t["phrase_count"],
        "achievement": 4.0 + 3.4 * t["achievement"] + 3.2 * t["gameplay"] + 4.0 * t["exclamations"],
        "gameplay": 2.0 + 4.0 * min(4, t["gameplay"]) + 9.0 * av["motion_max"] + 3.5 * min(4, av["scene_cuts"])
                    + (9.0 if content_type == "gaming" and t["gameplay"] > 0 else 0.0),
        "reaction": 3.0 + 26.0 * av["face_activity_max"] + 6.0 * av["reaction_mean"] + 2.2 * t["surprise"]
                    + 4.0 * t["exclamations"] + (7.0 if content_type == "reaction" and av["face_activity_max"] > 0.05 else 0.0),
        "interaction": 4.0 + 2.0 * t["direct_address"] + 3.5 * t["questions"] + 2.0 * min(3, av["avg_faces"])
                       + 5.0 * av["face_activity_mean"] + (8.0 if content_type in ("podcast", "interview", "irl") else 0.0),
        "general": 9.0,
    }
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top, top_score = ranked[0]
    second_score = ranked[1][1]
    confidence = max(0.35, min(0.95, 0.55 + 0.08 * (top_score - second_score)))
    return top, round(float(confidence), 3)


def _quality_score(meta: dict, av: dict, visual: dict, audio: dict, has_speech: bool) -> tuple[float, dict]:
    width = int(meta.get("width") or 0)
    height = int(meta.get("height") or 0)
    short_side = min(width, height) if min(width, height) > 0 else 0
    res_score = _clamp(short_side / 1080.0 * 100.0)
    sharpness = float((visual.get("summary") or {}).get("sharpness") or 0.0) * 100.0
    speech_ratio = float(audio.get("speech_ratio") or 0.0)
    stats = audio.get("stats") or {}
    loudness_range = max(0.0, float(stats.get("loudness_p95_db", 0.0)) - float(stats.get("loudness_p10_db", 0.0)))
    has_audio = bool(meta.get("has_audio"))
    if has_audio:
        audio_score = _clamp(45.0 + 28.0 * speech_ratio + 14.0 * min(1.0, loudness_range / 18.0) + (10.0 if has_speech else 3.0))
    else:
        audio_score = 35.0
    quality = 0.45 * res_score + 0.25 * sharpness + 0.30 * audio_score
    return round(_clamp(quality), 2), {
        "resolution": round(res_score, 1), "sharpness": round(sharpness, 1), "audio": round(audio_score, 1),
    }


def compute_feature_scores(
    *,
    phrases: list[Phrase],
    text: str,
    start: float,
    end: float,
    audio: dict,
    visual: dict,
    meta: dict,
    content_type: str,
    context_independence: float | None = None,
    has_speech: bool | None = None,
) -> dict:
    duration = max(0.5, end - start)
    if has_speech is None:
        has_speech = bool(text and text.strip())
    av = audio_visual_slice(audio, visual, start, end)
    t = _text_signals(text, phrases, duration)
    category, category_confidence = _category_for(t, av, content_type, has_speech)

    if has_speech:
        # 1. Hook strength
        hook = 20.0
        hook += 24.0 if t["starts_hook"] else 0.0
        hook += 12.0 if t["first_is_question"] else 0.0
        hook += 8.0 if t["first_is_exclamation"] else 0.0
        hook += 10.0 if any(ch.isdigit() for ch in t["first_phrase"]) else 0.0
        hook += 12.0 if t["hook_terms"] else 0.0
        first_words = len(t["first_phrase"].split())
        hook += 8.0 if 4 <= first_words <= 18 else (-6.0 if first_words > 30 else 0.0)
        hook += 18.0 * av["reaction_max"] + 8.0 * av["face_activity_mean"]
        hook -= 16.0 if t["starts_filler"] else 0.0
        hook = _clamp(hook)

        # 2. Entertainment value
        entertainment = 17.0
        entertainment += 10.5 * min(4, t["humor"])
        entertainment += 6.0 * min(4, t["surprise"])
        entertainment += 6.5 * min(3, t["storytelling"])
        entertainment += 5.0 * min(3, t["opinion"])
        entertainment += 6.5 * min(3, t["achievement"] + t["gameplay"])
        entertainment += 20.0 * av["reaction_mean"] + 11.0 * av["reaction_max"]
        entertainment += 14.0 * av["face_activity_mean"]
        entertainment += 2.6 * min(3, t["exclamations"]) + 1.8 * min(2, t["questions"])
        entertainment += 4.0 if 2.4 <= t["word_rate"] <= 5.2 else 0.0
        entertainment = _clamp(entertainment)

        # 3. Emotional intensity
        emotional = 16.0
        emotional += 12.0 * min(4, t["emotion"])
        emotional += 5.0 * min(3, t["exclamations"])
        emotional += 5.0 * min(3, t["surprise"])
        emotional += 13.0 * av["reaction_mean"] + 10.0 * av["reaction_max"]
        emotional += 26.0 * av["energy_std"]
        emotional = _clamp(emotional)

        # 4. Unexpectedness
        unexpected = 16.0
        unexpected += 11.5 * min(5, t["surprise"])
        unexpected += 19.0 * av["reaction_max"] + 8.0 * av["reaction_std"]
        unexpected += 3.5 * min(4, av["scene_cuts"])
        unexpected += 10.0 * av["motion_max"] + 8.0 * av["face_activity_max"]
        unexpected = _clamp(unexpected)

        # 5. Shareability: quotable, complete and easy to follow
        shareable = 20.0
        shareable += 11.0 * min(4, t["humor"])
        shareable += 6.0 * min(4, t["surprise"])
        shareable += 8.0 * min(3, t["achievement"])
        shareable += 6.0 * min(3, t["opinion"])
        shareable += 7.0 * min(3, t["storytelling"])
        shareable += 10.0 * av["reaction_mean"]
        shareable += 9.0 if t["ends_sentence"] and 6 <= t["word_count"] <= 70 else 0.0
        shareable += 5.0 if t["starts_hook"] or t["first_is_question"] else 0.0
        shareable -= 6.0 if t["starts_filler"] else 0.0
        shareable -= 5.0 if t["ends_dangling"] else 0.0
        shareable -= 8.0 if duration > 62 or t["word_count"] < 8 else 0.0
        shareable = _clamp(shareable)

        # 6. Context independence
        if context_independence is not None:
            context = _clamp(context_independence)
        else:
            context = 58.0 + (12.0 if t["starts_hook"] or t["first_is_question"] else 0.0)
            context += 12.0 if t["ends_sentence"] else 0.0
            context += 8.0 if t["first_is_question"] or t["first_is_exclamation"] else 0.0
            context -= 18.0 if t["starts_filler"] else 0.0
            context -= 16.0 if t["ends_dangling"] else 0.0
            context = _clamp(context)
    else:
        # No speech: visual and audio events lead the score.
        reaction_mean, reaction_max = av["reaction_mean"], av["reaction_max"]
        visual_energy = 0.55 * av["motion_mean"] + 0.45 * av["face_activity_mean"]
        density = min(1.0, (0.5 + av["motion_mean"] + av["face_activity_mean"]) * 0.9) if (
            av["motion_mean"] > 0.02 or av["face_activity_mean"] > 0.02 or reaction_mean > 0.12
        ) else 0.0
        hook = _clamp(8.0 + 38.0 * reaction_max + 28.0 * av["motion_max"] + 22.0 * av["face_activity_max"])
        entertainment = _clamp(7.0 + 40.0 * reaction_mean + 22.0 * reaction_max + 20.0 * visual_energy * 2.0 + 3.0 * min(3, av["scene_cuts"]))
        emotional = _clamp(8.0 + 38.0 * reaction_max + 24.0 * av["face_activity_max"] + 16.0 * min(1.0, av["reaction_std"] * 2.0))
        unexpected = _clamp(8.0 + 30.0 * reaction_max + 26.0 * av["motion_max"] + 18.0 * av["face_activity_max"] + 6.0 * min(3, av["scene_cuts"]))
        shareable = _clamp(10.0 + 34.0 * density + 18.0 * reaction_mean + 12.0 * visual_energy)
        context = _clamp(context_independence if context_independence is not None else (58.0 if density >= 0.22 else 36.0))
        if density < 0.2:
            hook *= 0.55
            entertainment *= 0.55
            shareable *= 0.55
            unexpected *= 0.6
        category = category if density >= 0.2 else "general"

    quality, quality_parts = _quality_score(meta, av, visual, audio, has_speech)
    scores = {
        "hook": round(hook, 2), "entertainment": round(entertainment, 2), "emotional": round(emotional, 2),
        "unexpected": round(unexpected, 2), "shareable": round(shareable, 2), "context": round(context, 2),
        "quality": round(quality, 2),
    }
    signals = {
        "text": t,
        "audio": {
            "reaction_mean": round(av["reaction_mean"], 4), "reaction_max": round(av["reaction_max"], 4),
            "reaction_std": round(av["reaction_std"], 4), "energy_mean": round(av["energy_mean"], 4),
            "energy_std": round(av["energy_std"], 4), "speech_ratio": round(av["speech_ratio"], 4),
        },
        "visual": {
            "motion_mean": round(av["motion_mean"], 4), "motion_max": round(av["motion_max"], 4),
            "face_activity_mean": round(av["face_activity_mean"], 4), "face_activity_max": round(av["face_activity_max"], 4),
            "face_frames_ratio": round(av["face_frames_ratio"], 4), "scene_cuts": av["scene_cuts"],
        },
        "quality_parts": quality_parts,
        "has_speech": bool(has_speech),
        "event_density": round(
            (0.5 + av["reaction_mean"] + av["motion_mean"] + av["face_activity_mean"]) if not has_speech else 1.0, 4,
        ),
        "category_confidence": category_confidence,
    }
    return {"scores": scores, "signals": signals, "category": category, "event_density": signals["event_density"]}


def weighted_total(scores: dict, weights: dict | None) -> tuple[float, dict]:
    norm = normalize_weights(weights)
    total = sum(norm[key] * float(scores.get(key, 0.0)) for key in WEIGHT_KEYS)
    return round(_clamp(total), 2), {key: round(norm[key] * 100.0, 2) for key in WEIGHT_KEYS}


def score_candidate(
    *,
    phrases: list[Phrase],
    text: str,
    start: float,
    end: float,
    audio: dict,
    visual: dict,
    meta: dict,
    weights: dict | None,
    content_type: str,
    context_independence: float | None = None,
    has_speech: bool | None = None,
    feedback_profile: dict | None = None,
    use_feedback: bool = True,
) -> dict:
    features = compute_feature_scores(
        phrases=phrases, text=text, start=start, end=end, audio=audio, visual=visual, meta=meta,
        content_type=content_type, context_independence=context_independence, has_speech=has_speech,
    )
    total, normalized = weighted_total(features["scores"], weights)
    breakdown: dict[str, Any] = {
        "scores": features["scores"],
        "weights": normalized,
        "base_score": total,
    }
    adjustment = 0.0
    if use_feedback and feedback_profile:
        category_stats = (feedback_profile.get("categories") or {}).get(features["category"]) or {}
        if category_stats.get("bias"):
            adjustment = float(category_stats["bias"])
    breakdown["feedback_adjustment"] = round(adjustment, 2)
    total = round(_clamp(total + adjustment), 2)
    breakdown["total"] = total
    return {
        "score": total,
        "breakdown": breakdown,
        "signals": features["signals"],
        "category": features["category"],
        "category_confidence": features["signals"].get("category_confidence", 0.5),
    }


def apply_llm_adjustment(
    breakdown: dict,
    signals: dict,
    *,
    llm_entertainment: float | None,
    weights: dict | None,
    category: str | None = None,
    feedback_profile: dict | None = None,
    use_feedback: bool = True,
) -> dict:
    """Blend an optional local-LLM entertainment judgement (25%) and re-score."""
    scores = dict(breakdown.get("scores") or {})
    if llm_entertainment is not None:
        llm_value = _clamp(float(llm_entertainment))
        old = float(scores.get("entertainment", 0.0))
        scores["entertainment"] = round(0.75 * old + 0.25 * llm_value, 2)
        signals.setdefault("llm", {})["entertainment"] = round(llm_value, 1)
        signals["llm"]["applied"] = True
    final_category = category or signals.get("llm", {}).get("category") or "general"
    total, normalized = weighted_total(scores, weights)
    adjustment = 0.0
    if use_feedback and feedback_profile:
        stats = (feedback_profile.get("categories") or {}).get(final_category) or {}
        adjustment = float(stats.get("bias") or 0.0)
    total = round(_clamp(total + adjustment), 2)
    new_breakdown = {
        "scores": scores,
        "weights": normalized,
        "base_score": round(total - adjustment, 2) if adjustment else total,
        "feedback_adjustment": round(adjustment, 2),
        "total": total,
    }
    return {"score": total, "breakdown": new_breakdown}


def build_reason(category: str, signals: dict, breakdown: dict) -> str:
    scores = breakdown.get("scores") or {}
    text = signals.get("text") or {}
    audio = signals.get("audio") or {}
    visual = signals.get("visual") or {}
    parts: list[str] = []
    positives: list[tuple[str, float]] = [
        ("a strong opening hook", float(scores.get("hook", 0))),
        ("high entertainment value", float(scores.get("entertainment", 0))),
        ("strong emotional intensity", float(scores.get("emotional", 0))),
        ("an unexpected turn", float(scores.get("unexpected", 0))),
        ("a quotable, shareable line", float(scores.get("shareable", 0))),
    ]
    positives.sort(key=lambda item: item[1], reverse=True)
    top_parts = [label for label, value in positives[:2] if value >= 50]
    if top_parts:
        parts.append("It has " + " and ".join(top_parts) + ".")
    elif positives[0][1] > 0:
        parts.append(f"Its strongest signal is {positives[0][0]} (score {positives[0][1]:.0f}/100).")
    if float(scores.get("context", 0)) >= 66:
        parts.append("It makes sense without extra setup.")
    elif float(scores.get("context", 0)) < 50:
        parts.append("It depends more on the surrounding context.")
    if text.get("humor"):
        parts.append("The transcript has clear humor cues.")
    elif text.get("surprise"):
        parts.append("The transcript contains surprise language.")
    elif text.get("storytelling"):
        parts.append("It tells a short story with a setup and payoff.")
    elif text.get("emotion"):
        parts.append("The speaker uses emotionally strong language.")
    elif text.get("opinion"):
        parts.append("It contains a clear opinion that invites discussion.")
    elif text.get("achievement") or text.get("gameplay"):
        parts.append("It describes an achievement or a key gameplay action.")
    if audio.get("reaction_max", 0) >= 0.6:
        parts.append("Audio shows a sharp shift in energy or reaction.")
    if visual.get("scene_cuts", 0) and not text:
        parts.append("The visuals change quickly around this event.")
    if not parts:
        parts.append("It scored highest on the combined interest signals in this video.")
    if breakdown.get("feedback_adjustment"):
        adj = float(breakdown["feedback_adjustment"])
        parts.append(f"Your past feedback adjusted this category by {adj:+.1f} points.")
    parts.append("Score reflects heuristic signals, not a guarantee of virality.")
    return " ".join(parts)


def category_label(category: str) -> str:
    return MOMENT_CATEGORY_LABELS.get(category, "Entertaining moment")
