"""ViralMomentEngine: generate candidates across the whole video, score, deduplicate and rank."""
from __future__ import annotations

import time
from typing import Any

import numpy as np

from ai_engine.context_analysis.analyzer import analyze_context
from ai_engine.context_analysis.llm import LocalLLM
from ai_engine.context_analysis.metadata import fallback_metadata, validate_llm_metadata
from ai_engine.lexicons import (
    ACHIEVEMENT, EMOTION_STRONG, FILLER_STARTS, GAMEPLAY_ACTION, HOOK_OPENERS, HUMOR, OPINION, STORYTELLING, SURPRISE,
    count_terms,
)
from ai_engine.types import Candidate, Phrase
from ai_engine.viral_scoring.scorer import (
    apply_llm_adjustment, audio_visual_slice, build_reason, category_label, score_candidate,
)
from backend.core.config import DEFAULT_SETTINGS
from backend.core.errors import NoInterestingMomentsError


def overlap_ratio(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    """Overlap relative to the shorter clip. 0.3 means 30% of the shorter clip is shared."""
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    shorter = max(0.1, min(a_end - a_start, b_end - b_start))
    return inter / shorter


class ViralMomentEngine:
    def __init__(self, settings: dict | None = None, *, feedback_profile: dict | None = None, llm: LocalLLM | None = None):
        self.settings = {**DEFAULT_SETTINGS, **(settings or {})}
        self.feedback_profile = feedback_profile or {}
        self.llm = llm
        self.weights = self.settings.get("weights") or DEFAULT_SETTINGS["weights"]
        self._normalize_durations()
        self.use_feedback = bool(self.settings.get("use_feedback", True))

    def _normalize_durations(self) -> None:
        s = self.settings
        self.min_duration = max(4.0, float(s.get("min_duration", 12.0)))
        self.preferred_min = max(self.min_duration, float(s.get("preferred_min_duration", 18.0)))
        self.preferred_max = max(self.preferred_min, float(s.get("preferred_max_duration", 55.0)))
        self.max_duration = max(self.preferred_max, float(s.get("max_duration", 75.0)))
        self.max_clips = max(1, min(8, int(s.get("max_clips", 4))))
        self.min_score = max(0.0, min(100.0, float(s.get("min_viral_score", 42.0))))

    # ------------------------------------------------------------------
    # Candidate generation
    # ------------------------------------------------------------------
    def _phrase_anchor_strength(self, phrase: Phrase, audio: dict, visual: dict) -> float:
        text = phrase.text
        av = audio_visual_slice(audio, visual, phrase.start, phrase.end)
        low = text.strip().lower()
        strength = 0.0
        strength += 2.1 * min(3, count_terms(text, HUMOR))
        strength += 2.2 * min(3, count_terms(text, SURPRISE))
        strength += 1.7 * min(3, count_terms(text, EMOTION_STRONG))
        strength += 1.5 * min(2, count_terms(text, STORYTELLING))
        strength += 1.9 * min(2, count_terms(text, ACHIEVEMENT))
        strength += 1.6 * min(2, count_terms(text, GAMEPLAY_ACTION))
        strength += 1.2 * min(2, count_terms(text, OPINION))
        strength += 0.8 * min(2, count_terms(text, ["you", "your", "chat", "guys", "bro", "everyone"]))
        strength += 2.0 if phrase.is_question else 0.0
        strength += 1.2 if phrase.is_exclamation else 0.0
        strength += 2.2 if any(low.startswith(term) for term in HOOK_OPENERS) else 0.0
        strength += 4.5 * av["reaction_max"] + 2.5 * av["reaction_mean"]
        strength += 2.0 * av["motion_max"] + 2.5 * av["face_activity_max"]
        if any(low.startswith(term + " ") for term in FILLER_STARTS):
            strength -= 0.8
        return round(max(0.0, strength), 4)

    def _speech_specs(self, phrases: list[Phrase], audio: dict, visual: dict, duration: float) -> list[dict]:
        """Build focused spoken-moment windows.

        The transcript is split into natural blocks at pauses of 1.35 seconds or more. A short block
        is one candidate. A long block is scanned with compact sliding windows, so a candidate can
        not win only because it swallows several unrelated blocks of the video.
        """
        n = len(phrases)
        if n == 0:
            return []
        strengths = [self._phrase_anchor_strength(p, audio, visual) for p in phrases]

        # 1. Natural blocks: a clear pause starts a new block.
        blocks: list[tuple[int, int]] = []
        block_start = 0
        for idx in range(1, n):
            gap = phrases[idx].start - phrases[idx - 1].end
            if gap >= 1.35:
                blocks.append((block_start, idx - 1))
                block_start = idx
        blocks.append((block_start, n - 1))

        target_duration = min(self.preferred_max, max(self.preferred_min + 6.0, 25.0))
        specs: list[dict] = []
        seen: set[tuple[int, int]] = set()

        def add_spec(s: int, j: int, start: float, end: float, cheap: float, mode: str) -> None:
            key = (s, j)
            if key in seen:
                return
            seen.add(key)
            specs.append({
                "kind": "speech", "phrase_start": s, "phrase_end": j, "phrases": phrases[s:j + 1],
                "start": round(start, 3), "end": round(end, 3), "cheap": round(cheap, 4), "window_mode": mode,
            })

        for block_s, block_e in blocks:
            raw_start = max(0.0, phrases[block_s].start - 0.12)
            raw_end = min(duration, phrases[block_e].end + 0.22)
            block_dur = raw_end - raw_start
            block_strengths = np.asarray(strengths[block_s:block_e + 1], dtype=np.float32)
            block_mean = float(np.mean(block_strengths)) if len(block_strengths) else 0.0

            if block_dur <= self.max_duration + 0.01:
                if block_dur >= self.min_duration - 0.05:
                    bonus = 0.25 if phrases[block_e].ends_sentence else 0.0
                    add_spec(block_s, block_e, raw_start, raw_end, block_mean + bonus, "block")
                elif block_dur >= self.min_duration - 2.2:
                    # A strong but slightly short block may get a little surrounding room to reach
                    # the minimum length. This only uses nearby quiet time, never another block.
                    need = (self.min_duration + 0.2) - block_dur
                    pad_before = min(need / 2.0, raw_start)
                    pad_after = min(need - pad_before, duration - raw_end)
                    start = raw_start - pad_before
                    end = raw_end + pad_after
                    add_spec(block_s, block_e, start, end, block_mean - 0.05, "block_padded")
                continue

            # 2. Long block: best compact window for each start phrase.
            windows: list[tuple[float, int, int, float, float]] = []
            for s in range(block_s, block_e + 1):
                best: tuple[float, int, float, float] | None = None
                for j in range(s, min(block_e + 1, s + 28)):
                    start = max(0.0, phrases[s].start - 0.12)
                    end = min(duration, phrases[j].end + 0.22)
                    dur = end - start
                    if dur > self.max_duration + 0.01:
                        break
                    if dur < self.min_duration - 0.05:
                        continue
                    vals = np.asarray(strengths[s:j + 1], dtype=np.float32)
                    mean_val = float(np.mean(vals))
                    top1 = float(np.max(vals))
                    top2 = float(np.partition(vals, -2)[-2]) if len(vals) >= 2 else 0.0
                    bonus = 0.0
                    if phrases[j].ends_sentence and not phrases[j].is_question:
                        bonus += 0.3
                    if phrases[j].is_exclamation or phrases[j].is_question:
                        bonus += 0.15
                    if j + 1 <= block_e and phrases[j + 1].start - phrases[j].end > 0.6:
                        bonus += 0.35
                    ideal_penalty = abs(dur - target_duration) * 0.035
                    long_penalty = max(0.0, dur - self.preferred_max) * 0.12
                    value = mean_val + 0.45 * top1 + 0.25 * top2 + bonus - ideal_penalty - long_penalty
                    if best is None or value > best[0]:
                        best = (value, j, start, end)
                if best is not None:
                    windows.append((best[0], s, best[1], best[2], best[3]))

            # 3. Keep several different windows from a long block so the rest of the block is
            #    still covered, but never two windows that mostly show the same content.
            windows.sort(key=lambda item: item[0], reverse=True)
            kept: list[tuple[float, float]] = []
            for value, s, j, start, end in windows:
                if len(kept) >= 8:
                    break
                if any(overlap_ratio(start, end, a, b) > 0.25 for a, b in kept):
                    continue
                kept.append((start, end))
                add_spec(s, j, start, end, value, "window")

        # Short videos: use the complete spoken section as one candidate.
        if duration < self.min_duration + 0.01 or (duration <= 14.0 and n <= 3):
            add_spec(0, n - 1, max(0.0, phrases[0].start - 0.1), min(duration, phrases[-1].end + 0.25), 0.0, "short_video")

        # Limit total full-scored candidates while keeping timeline coverage.
        if len(specs) > 900:
            specs.sort(key=lambda item: item["cheap"], reverse=True)
            kept_specs: list[dict] = []
            bucket_count: dict[int, int] = {}
            for spec in specs:
                bucket = int(spec["start"] // 45)
                if bucket_count.get(bucket, 0) >= 6:
                    continue
                bucket_count[bucket] = bucket_count.get(bucket, 0) + 1
                kept_specs.append(spec)
                if len(kept_specs) >= 900:
                    break
            specs = kept_specs
        return specs

    def _av_specs(self, audio: dict, visual: dict, duration: float, has_speech: bool) -> list[dict]:
        specs: list[dict] = []
        if duration <= 0:
            return specs
        min_d = min(self.min_duration, duration)
        # Short video without speech (or very short overall): one full-video candidate.
        if duration < self.min_duration + 0.01:
            if not has_speech:
                specs.append({"kind": "av", "start": 0.0, "end": round(duration, 3), "cheap": 0.0, "anchor": "full"})
            return specs

        peaks: list[tuple[float, float, str]] = []
        for peak in (audio.get("audio_peaks") or []):
            peaks.append((float(peak["time"]), float(peak["value"]), "audio"))
        for peak in (visual.get("visual_peaks") or []):
            peaks.append((float(peak["time"]), float(peak["value"]), "visual"))
        peaks.sort(key=lambda item: item[1], reverse=True)
        selected_times: list[tuple[float, float]] = []
        for t, value, _source in peaks:
            if len(selected_times) >= 14:
                break
            if value < 0.35:
                break
            if all(abs(t - other) >= 8.0 for other, _ in selected_times):
                selected_times.append((t, value))

        # Fallback when no peaks passed the threshold: inspect the strongest few bins.
        if not selected_times:
            candidates: list[tuple[float, float]] = []
            step = float(audio.get("step") or 0.5)
            reaction = audio.get("reaction") or []
            for idx, value in enumerate(reaction):
                if float(value) > 0.1:
                    candidates.append(((idx + 0.5) * step, float(value) * 0.8))
            for frame in (visual.get("frames") or []):
                value = 0.55 * float(frame.get("motion") or 0) + 0.45 * float(frame.get("face_activity") or 0)
                if value > 0.03:
                    candidates.append((float(frame.get("time") or 0), value))
            candidates.sort(key=lambda item: item[1], reverse=True)
            for t, value in candidates:
                if len(selected_times) >= 4:
                    break
                if all(abs(t - other) >= 8.0 for other, _ in selected_times):
                    selected_times.append((t, value))

        if not selected_times:
            return specs

        target_durations: list[float] = []
        for seconds in (max(22.0, self.min_duration + 6.0), max(32.0, self.preferred_min + 10.0)):
            d = min(self.max_duration, max(min_d, seconds))
            if d >= self.min_duration - 0.01 and all(abs(d - existing) > 3.0 for existing in target_durations):
                target_durations.append(d)
        if not target_durations:
            target_durations = [min(self.max_duration, max(min_d, 25.0))]

        for t, value in selected_times:
            for dur in target_durations:
                dur = min(dur, duration)
                if dur < self.min_duration - 0.01 and duration >= self.min_duration:
                    continue
                start = max(0.0, min(duration - dur, t - dur * 0.38))
                end = min(duration, start + dur)
                if end - start < 3.0:
                    continue
                if has_speech:
                    speech_arr = audio.get("speech") or []
                    a_step = float(audio.get("step") or 0.5)
                    first = max(0, int(start / a_step))
                    last = min(len(speech_arr), int(np.ceil(end / a_step)))
                    speech_cov = float(np.mean(np.array(speech_arr[first:last]) > 0.15)) if last > first else 0.0
                    if speech_cov > 0.4:
                        continue  # a spoken candidate already covers this region
                specs.append({
                    "kind": "av", "start": round(start, 3), "end": round(end, 3), "cheap": value,
                    "anchor": "peak", "peak_time": t, "peak_value": value,
                })

        # Remove near-duplicate AV specs (same window from audio+visual peaks).
        unique: list[dict] = []
        for spec in specs:
            if any(overlap_ratio(spec["start"], spec["end"], other["start"], other["end"]) > 0.6 for other in unique):
                continue
            unique.append(spec)
        return unique

    # ------------------------------------------------------------------
    # Scoring and selection
    # ------------------------------------------------------------------
    def _score_spec(self, spec: dict, audio: dict, visual: dict, meta: dict, content_type: str, duration: float) -> Candidate:
        has_speech = spec["kind"] == "speech" and bool(spec.get("phrases"))
        window_phrases: list[Phrase] = spec.get("phrases") or []
        text = " ".join(p.text for p in window_phrases).strip()
        context = analyze_context(
            phrase_indices=list(range(len(window_phrases))),
            phrases=window_phrases if has_speech else [],
            duration=spec["end"] - spec["start"], has_speech=has_speech,
            min_duration=self.min_duration, preferred_min=self.preferred_min, preferred_max=self.preferred_max,
            max_duration=self.max_duration, content_type=content_type,
        )
        result = score_candidate(
            phrases=window_phrases, text=text, start=spec["start"], end=spec["end"], audio=audio, visual=visual,
            meta=meta, weights=self.weights, content_type=content_type,
            context_independence=context["independence"], has_speech=has_speech,
            feedback_profile=self.feedback_profile, use_feedback=self.use_feedback,
        )
        signals = result["signals"]
        signals["context"] = context
        signals["kind"] = spec["kind"]
        if spec["kind"] == "av":
            signals["peak_time"] = spec.get("peak_time")
        candidate = Candidate(
            start=round(spec["start"], 3), end=round(spec["end"], 3), transcript=text,
            category=result["category"], reason="", score=result["score"], breakdown=result["breakdown"],
            phrase_start=spec.get("phrase_start"), phrase_end=spec.get("phrase_end"), signals=signals,
            context_before=context.get("before", ""), context_after=context.get("after", ""),
        )
        candidate.reason = build_reason(candidate.category, signals, candidate.breakdown)
        return candidate

    def _apply_llm_reviews(self, candidates: list[Candidate]) -> int:
        if not self.llm or not candidates:
            return 0
        status = self.llm.status()
        if not status.get("available"):
            return 0
        reviewed = 0
        for cand in candidates:
            if reviewed >= self.llm.max_candidates:
                break
            if not cand.transcript.strip() or cand.signals.get("kind") != "speech":
                continue
            review = self.llm.review_candidate(
                transcript=cand.transcript, before=cand.context_before, after=cand.context_after,
                category=cand.category, content_type_label=str(cand.signals.get("content_type_label") or "video"),
                duration=cand.duration,
            )
            if not review:
                continue
            old_category = cand.category
            confidence = float(cand.signals.get("category_confidence") or 0.5)
            llm_category = review.get("category")
            new_category = llm_category if (llm_category and (confidence < 0.72 or llm_category == old_category)) else old_category
            adjusted = apply_llm_adjustment(
                cand.breakdown, cand.signals, llm_entertainment=review.get("entertainment_score"), weights=self.weights,
                category=new_category, feedback_profile=self.feedback_profile, use_feedback=self.use_feedback,
            )
            cand.score = adjusted["score"]
            cand.breakdown = adjusted["breakdown"]
            cand.category = new_category
            signal_llm = cand.signals.setdefault("llm", {})
            signal_llm["category"] = llm_category
            signal_llm["reason"] = review.get("reason")
            signal_llm["makes_sense_alone"] = review.get("makes_sense_alone")
            note = "Scores reflect heuristic signals, not a guarantee of virality."
            if review.get("reason"):
                cand.reason = f"{review['reason']} {note}"
            else:
                cand.reason = build_reason(cand.category, cand.signals, cand.breakdown)
            if review.get("makes_sense_alone") is False:
                cand.breakdown["llm_context_penalty"] = 0.0
            reviewed += 1
        return reviewed

    def _select(self, eligible: list[Candidate], avoid_ranges: list[tuple[float, float]]) -> tuple[list[Candidate], bool]:
        def pick(blocked_ranges: list[tuple[float, float]]) -> list[Candidate]:
            chosen: list[Candidate] = []
            for cand in eligible:
                if len(chosen) >= self.max_clips:
                    break
                if any(overlap_ratio(cand.start, cand.end, a, b) > 0.3 for a, b in blocked_ranges):
                    continue
                if any(overlap_ratio(cand.start, cand.end, other.start, other.end) > 0.32 for other in chosen):
                    continue
                chosen.append(cand)
            
            return chosen

        if avoid_ranges:
            chosen = pick(avoid_ranges)
            if chosen:
                return chosen, False
            # No fresh moments above the threshold: fall back to the best available instead of returning nothing.
            return pick([]), True
        return pick([]), False

    def find(
        self,
        *,
        phrases: list[Phrase],
        audio: dict,
        visual: dict,
        meta: dict,
        content_type: str,
        duration: float,
        avoid_ranges: list[list[float]] | list[tuple[float, float]] | None = None,
        content_type_label: str = "",
        progress_cb=None,
    ) -> dict:
        started = time.time()
        warnings: list[str] = []
        has_speech = bool(phrases and len(" ".join(p.text for p in phrases).strip()) >= 2)
        specs: list[dict] = []
        if has_speech:
            specs.extend(self._speech_specs(phrases, audio, visual, duration))
        specs.extend(self._av_specs(audio, visual, duration, has_speech))

        total_specs = len(specs)
        candidates: list[Candidate] = []
        for index, spec in enumerate(specs):
            if progress_cb and (index % 10 == 0 or index == total_specs - 1):
                progress_cb(0.35 + 0.45 * (index + 1) / max(1, total_specs), f"Scoring candidate {index + 1}/{total_specs}")
            try:
                cand = self._score_spec(spec, audio, visual, meta, content_type, duration)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"One candidate could not be scored: {type(exc).__name__}")
                continue
            cand.signals["content_type_label"] = content_type_label
            candidates.append(cand)

        candidates.sort(key=lambda c: c.score, reverse=True)
        # Preliminary de-duplication so the local LLM reviews distinct moments only.
        llm_pool: list[Candidate] = []
        for cand in candidates:
            if cand.score < self.min_score - 12:
                continue
            if any(overlap_ratio(cand.start, cand.end, other.start, other.end) > 0.35 for other in llm_pool):
                continue
            llm_pool.append(cand)
            if len(llm_pool) >= max(8, int(self.settings.get("llm_max_candidates", 6) or 0) + 2):
                break
        if progress_cb:
            progress_cb(0.82, "Checking context of top candidates")
        reviewed = self._apply_llm_reviews(llm_pool)
        if self.llm is not None and not self.llm.status().get("available"):
            warnings.append(self.llm.status().get("error") or "Local LLM is not available; rule-based context analysis was used.")
        candidates.sort(key=lambda c: c.score, reverse=True)

        eligible = [c for c in candidates if c.score >= self.min_score]
        # Avoid selecting non-events from silent, motionless videos even if weights are unusual.
        meaningful: list[Candidate] = []
        for cand in eligible:
            signals = cand.signals
            if signals.get("kind") == "av" and float(signals.get("event_density") or 0) < 0.2:
                continue
            text_sig = signals.get("text") or {}
            if signals.get("kind") == "speech":
                # A speech clip must show at least some interest beyond merely being speech.
                scores = cand.breakdown.get("scores") or {}
                interest = max(
                    float(scores.get("hook", 0)), float(scores.get("entertainment", 0)),
                    float(scores.get("emotional", 0)), float(scores.get("unexpected", 0)),
                    float(scores.get("shareable", 0)),
                )
                if interest < 38.0 and not (text_sig.get("humor") or text_sig.get("surprise") or text_sig.get("emotion")):
                    continue
            meaningful.append(cand)

        normalized_avoid: list[tuple[float, float]] = []
        for item in avoid_ranges or []:
            try:
                normalized_avoid.append((float(item[0]), float(item[1])))
            except (TypeError, ValueError, IndexError):
                continue
        selected, regen_fallback = self._select(meaningful, normalized_avoid)

        if selected and self.llm is not None:
            for cand in selected:
                fallback = fallback_metadata(
                    phrases=[p for p in phrases if cand.start - 0.3 <= p.start < cand.end + 0.3] if cand.signals.get("kind") == "speech" else [],
                    transcript=cand.transcript, content_type=content_type, category=cand.category, duration=cand.duration,
                    start=cand.start, source_title=str(meta.get("source_title") or meta.get("title") or ""),
                )
                final_meta = fallback
                if (self.llm.available and cand.transcript.strip() and has_speech):
                    parsed = self.llm.generate_metadata(
                        transcript=cand.transcript, category_label=category_label(cand.category),
                        content_type_label=content_type_label, source_title=str(meta.get("source_title") or ""),
                        duration=cand.duration, fallback_title=fallback["title"],
                    )
                    final_meta = validate_llm_metadata(parsed, fallback)
                cand.title = final_meta["title"]
                cand.description = final_meta["description"]
                cand.hashtags = final_meta["hashtags"]
                cand.caption = final_meta["caption"]
                cand.signals["metadata_source"] = final_meta.get("source", "local_rules")

        if progress_cb:
            progress_cb(1.0, f"Selected {len(selected)} clip{'s' if len(selected) != 1 else ''} from {len(candidates)} candidates")
        diagnostics = {
            "generated_candidates": len(candidates),
            "above_threshold": len(eligible),
            "meaningful_candidates": len(meaningful),
            "selected": len(selected),
            "top_score": candidates[0].score if candidates else 0.0,
            "threshold": self.min_score,
            "max_clips": self.max_clips,
            "has_speech": has_speech,
            "llm_reviewed": reviewed,
            "regenerate_fallback": regen_fallback,
            "warnings": warnings,
            "elapsed_seconds": round(time.time() - started, 2),
            "note": "Viral potential scores are heuristic rankings from 0 to 100. They do not guarantee virality.",
        }
        return {"selected": selected, "candidates": candidates, "diagnostics": diagnostics}
