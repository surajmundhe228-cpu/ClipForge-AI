"""Clip timeline and careful silence tightening with a time map for captions."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TimelineSegment:
    src_start: float  # relative to clip start
    src_end: float
    out_start: float
    out_end: float


@dataclass
class Timeline:
    clip_duration: float
    segments: list[TimelineSegment] = field(default_factory=list)
    removed_ranges: list[tuple[float, float]] = field(default_factory=list)
    source: str = "none"

    @property
    def duration(self) -> float:
        return self.segments[-1].out_end if self.segments else 0.0

    @property
    def removed_total(self) -> float:
        return sum(max(0.0, b - a) for a, b in self.removed_ranges)

    @property
    def is_full(self) -> bool:
        return (
            len(self.segments) == 1
            and self.segments[0].src_start <= 0.002
            and self.segments[0].src_end >= self.clip_duration - 0.01
        )

    def map_time(self, clip_time: float) -> float:
        """Map a clip-relative source time to the tightened output timeline."""
        if not self.segments:
            return max(0.0, clip_time)
        if clip_time <= self.segments[0].src_start:
            return self.segments[0].out_start
        for seg in self.segments:
            if seg.src_start <= clip_time <= seg.src_end:
                return seg.out_start + (clip_time - seg.src_start)
            if clip_time < seg.src_start:
                # Falls inside a removed silence range: snap to the start of the next kept part.
                return seg.out_start
        return self.duration

    def to_dict(self) -> dict:
        return {
            "clip_duration": round(self.clip_duration, 3),
            "duration": round(self.duration, 3),
            "source": self.source,
            "removed_total": round(self.removed_total, 3),
            "segments": [
                {"src_start": round(s.src_start, 3), "src_end": round(s.src_end, 3), "out_start": round(s.out_start, 3), "out_end": round(s.out_end, 3)}
                for s in self.segments
            ],
        }


def build_timeline(
    clip_duration: float,
    *,
    words_rel: list[tuple[float, float, str]] | None = None,
    remove_silence: bool = True,
    min_gap: float = 0.9,
    keep_after: float = 0.22,
    keep_before: float = 0.10,
    max_removed_ratio: float = 0.35,
) -> Timeline:
    """Remove only clear silent gaps between speech words. Keeps sentence context intact.

    words_rel contains (start, end, text) relative to the clip start. If there are no words,
    nothing is removed, because cutting without speech timing can destroy important audio.
    """
    clip_duration = max(0.1, float(clip_duration))
    full = Timeline(
        clip_duration=clip_duration,
        segments=[TimelineSegment(0.0, clip_duration, 0.0, clip_duration)],
        removed_ranges=[],
        source="not-needed",
    )
    if not remove_silence or not words_rel:
        full.source = "disabled" if not remove_silence else "no-word-timing"
        return full

    ordered = sorted((max(0.0, s), min(clip_duration, e), t) for s, e, t in words_rel if e > s)
    if not ordered:
        full.source = "no-word-timing"
        return full

    cuts: list[tuple[float, float]] = []
    first_start = ordered[0][0]
    last_end = ordered[-1][1]
    # Leading and trailing dead air is safe to trim when it is clearly silent.
    if first_start > max(1.2, min_gap):
        cuts.append((0.0, first_start - 0.18))
    if clip_duration - last_end > max(1.2, min_gap):
        cuts.append((min(clip_duration, last_end + 0.35), clip_duration))
    for (prev_s, prev_e, _prev_t), (next_s, next_e, _next_t) in zip(ordered, ordered[1:]):
        gap = next_s - prev_e
        if gap > min_gap:
            cut_start = prev_e + keep_after
            cut_end = next_s - keep_before
            if cut_end - cut_start >= 0.2:
                cuts.append((cut_start, cut_end))

    if not cuts:
        full.source = "no-silence-gaps"
        return full

    budget = clip_duration * max_removed_ratio
    chosen: list[tuple[float, float]] = []
    used = 0.0
    for start, end in sorted(cuts, key=lambda c: c[1] - c[0], reverse=True):
        length = end - start
        if length <= 0.05:
            continue
        if used + length > budget + 1e-6:
            continue
        if any(min(end, other_end) - max(start, other_start) > 0.01 for other_start, other_end in chosen):
            continue
        chosen.append((max(0.0, start), min(clip_duration, end)))
        used += length
    if not chosen:
        full.source = "no-silence-gaps"
        return full
    chosen.sort()

    segments: list[TimelineSegment] = []
    cursor = 0.0
    out_cursor = 0.0
    for cut_start, cut_end in chosen:
        if cut_start - cursor > 0.06:
            length = cut_start - cursor
            segments.append(TimelineSegment(round(cursor, 3), round(cut_start, 3), round(out_cursor, 3), round(out_cursor + length, 3)))
            out_cursor += length
        cursor = max(cursor, cut_end)
    if clip_duration - cursor > 0.06:
        length = clip_duration - cursor
        segments.append(TimelineSegment(round(cursor, 3), round(clip_duration, 3), round(out_cursor, 3), round(out_cursor + length, 3)))
        out_cursor += length
    if not segments:
        return full
    return Timeline(clip_duration=clip_duration, segments=segments, removed_ranges=chosen, source="silence-tightened")


def map_words_to_output(
    words: list,
    clip_start: float,
    clip_end: float,
    timeline: Timeline,
    *,
    no_space_language: bool = False,
) -> list[dict]:
    """Map absolute source words into tightened clip time. Returns dicts for the ASS builder."""
    mapped: list[dict] = []
    for word in words:
        start = max(clip_start, float(word.start))
        end = min(clip_end, float(word.end))
        if end <= start and not (clip_start - 0.05 <= word.start <= clip_end):
            continue
        if float(word.end) < clip_start - 0.02 or float(word.start) > clip_end + 0.02:
            continue
        rel_start = max(0.0, min(timeline.clip_duration, start - clip_start))
        rel_end = max(rel_start, min(timeline.clip_duration, end - clip_start))
        out_start = timeline.map_time(rel_start)
        out_end = timeline.map_time(rel_end)
        if out_end - out_start < 0.04:
            out_end = out_start + 0.05
        text = (word.text or "").strip()
        if not text:
            continue
        mapped.append({"start": round(out_start, 3), "end": round(out_end, 3), "text": text})
    mapped.sort(key=lambda item: (item["start"], item["end"]))
    # Clamp each word's end so it does not overlap the next word's start.
    for i in range(len(mapped) - 1):
        if mapped[i]["end"] > mapped[i + 1]["start"]:
            mapped[i]["end"] = max(mapped[i]["start"] + 0.03, mapped[i + 1]["start"])
    return mapped
