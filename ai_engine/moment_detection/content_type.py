"""Detect the kind of source video so editing can use a fitting strategy."""
from __future__ import annotations

from ai_engine.lexicons import CATEGORY_KEYWORDS, CATEGORY_LABELS

STRATEGIES = {
    "gaming": "Keep the full gameplay frame over a blurred vertical background so the HUD, action and any facecam stay visible.",
    "podcast": "Track the main speaker's face and frame it vertically, with large readable captions.",
    "interview": "Track the active speaker and keep both speakers framed when they are far apart.",
    "irl": "Track the main subject and keep surrounding context where possible.",
    "reaction": "Keep the full frame so the reaction and the thing that caused it stay visible.",
    "educational": "Frame the speaker and emphasize key statements with highlighted captions.",
    "commentary": "Frame the speaker and emphasize strong statements with highlighted captions.",
    "general": "Track the main subject, or use a centered vertical crop when no face is found.",
}

# How often a keyword must appear, relative to the video's length, to count.
def _keyword_hits(text_lower: str, terms: list[str]) -> int:
    hits = 0
    for term in terms:
        if term in text_lower:
            hits += 1
    return hits


def detect_content_type(
    transcript_text: str,
    audio: dict | None,
    visual: dict | None,
    *,
    duration: float = 0.0,
    source_title: str = "",
) -> dict:
    text = f"{source_title or ''} {transcript_text or ''}".lower()
    audio = audio or {}
    visual = visual or {}
    vsummary = visual.get("summary") or {}
    speech_ratio = float(audio.get("speech_ratio") or 0.0)
    face_ratio = float(vsummary.get("face_frame_ratio") or 0.0)
    avg_faces = float(vsummary.get("avg_face_count") or 0.0)
    avg_motion = float(vsummary.get("avg_motion") or 0.0)
    cut_count = int(vsummary.get("scene_cut_count") or 0)
    cut_rate = cut_count / max(1.0, duration / 60.0) if duration else 0.0
    has_speech = bool(transcript_text and len(transcript_text.strip()) > 20)

    scores: dict[str, float] = {key: 0.35 for key in CATEGORY_LABELS}
    reasons: dict[str, list[str]] = {key: [] for key in CATEGORY_LABELS}

    # Keyword evidence (saturating, so one repeated word cannot dominate)
    for category, terms in CATEGORY_KEYWORDS.items():
        hits = _keyword_hits(text, terms)
        if hits:
            bonus = min(5.5, 1.45 * (hits ** 0.72))
            scores[category] += bonus
            reasons[category].append(f"{hits} topic keywords")

    # Signal evidence
    if face_ratio >= 0.45:
        scores["podcast"] += 0.5
        scores["commentary"] += 0.6
        scores["educational"] += 0.5
        scores["interview"] += 0.6
        scores["irl"] += 0.7
        scores["reaction"] += 0.6
        reasons["podcast"].append("faces on screen")
        reasons["irl"].append("main subject on camera")
        reasons["commentary"].append("speaker on camera")
    if avg_faces >= 1.25:
        scores["podcast"] += 0.7
        scores["interview"] += 1.0
        scores["reaction"] += 0.3
        reasons["podcast"].append("multiple people on screen")
        reasons["interview"].append("multiple people on screen")
    if speech_ratio >= 0.5 and has_speech:
        scores["podcast"] += 0.6
        scores["commentary"] += 0.6
        scores["educational"] += 0.8
        scores["interview"] += 0.5
        reasons["educational"].append("speech-dense audio")
        reasons["podcast"].append("speech-dense audio")
        reasons["commentary"].append("speech-dense audio")
    if speech_ratio < 0.35 and has_speech:
        scores["gaming"] += 0.8
        reasons["gaming"].append("sparse speech")
    if avg_motion >= 0.085 or cut_rate >= 4.0:
        scores["gaming"] += 1.0
        scores["reaction"] += 0.4
        scores["irl"] += 0.3
        reasons["gaming"].append("high motion and scene changes")
    if avg_motion > 0 and avg_motion < 0.035 and cut_rate < 1.5:
        scores["podcast"] += 0.6
        scores["educational"] += 0.5
        scores["commentary"] += 0.5
        scores["interview"] += 0.4
        reasons["podcast"].append("steady camera")
        reasons["educational"].append("steady camera")
    if face_ratio < 0.15 and speech_ratio >= 0.45 and has_speech:
        scores["gaming"] += 0.6
        scores["educational"] += 0.25
        reasons["gaming"].append("little face framing combined with a voice track")
    if not has_speech:
        scores["gaming"] += 1.2
        scores["reaction"] += 0.5
        reasons["gaming"].append("no narration; visual action only")
        reasons["reaction"].append("no narration; visual content only")
    if duration >= 25 * 60:
        scores["podcast"] += 0.25
        scores["irl"] += 0.2

    # Small priors for typical formats
    scores["general"] += 0.25
    base = 0.55
    scores = {key: base + max(0.0, value - 0.35) for key, value in scores.items()}
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_key, top_score = ranked[0]
    second_key, second_score = ranked[1]
    confidence = max(0.2, min(0.98, 0.5 + 0.22 * (top_score - second_score) + 0.06 * (top_score - base)))

    # If the top score is weak, prefer general entertainment.
    if top_score < 0.62:
        top_key = "general"
        confidence = min(confidence, 0.5)

    top_reasons = reasons.get(top_key) or ["no strong genre signals; general editing strategy selected"]
    return {
        "type": top_key,
        "label": CATEGORY_LABELS[top_key],
        "confidence": round(float(confidence), 3),
        "reasons": top_reasons[:4],
        "strategy": STRATEGIES[top_key],
        "scores": {key: round(float(value), 3) for key, value in ranked},
    }
