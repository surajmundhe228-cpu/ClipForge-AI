"""Generate ASS subtitle files with word-level sync and highlight effects."""
from __future__ import annotations

import re
from pathlib import Path

from video_engine.subtitles.keywords import select_keywords
from video_engine.subtitles.styles import resolve_style

NO_SPACE_LANGUAGES = {"zh", "ja", "th", "lo", "km", "my", "yue"}
PUNCT_END_RE = re.compile(r"[.!?。！？…][\"'”’)\]]*$")


def _fmt_time(seconds: float) -> str:
    cs = max(0, int(round(max(0.0, seconds) * 100)))
    hours, rem = divmod(cs, 360000)
    minutes, rem = divmod(rem, 6000)
    secs, centis = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def _clean_token(text: str) -> str:
    token = re.sub(r"\s+", " ", str(text or "")).strip()
    token = token.replace("{", "(").replace("}", ")").replace("\\", "/")
    return token


def _join(tokens: list[str], no_space: bool) -> str:
    if no_space:
        return "".join(tokens)
    text = " ".join(tokens)
    text = re.sub(r"\s+([,.!?;:%…。，！？；：])", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _group_lines(words: list[dict], cfg: dict, no_space: bool) -> list[list[dict]]:
    clean: list[dict] = []
    for item in words:
        token = _clean_token(item.get("text", ""))
        if not token:
            continue
        clean.append({"start": float(item["start"]), "end": float(item["end"]), "text": token})
    clean.sort(key=lambda w: (w["start"], w["end"]))
    if cfg["mode"] == "word_only":
        return [[w] for w in clean]
    lines: list[list[dict]] = []
    current: list[dict] = []
    for word in clean:
        if current:
            gap = word["start"] - current[-1]["end"]
            candidate = current + [word]
            text = _join([w["text"] for w in candidate], no_space)
            too_long = len(text) > cfg["max_chars"] and len(current) >= 1
            too_many = len(candidate) > cfg["max_words"]
            too_slow = word["end"] - current[0]["start"] > cfg["max_line_seconds"] and len(current) >= 1
            if gap > 0.65 or too_long or too_many or too_slow:
                lines.append(current)
                current = []
        current.append(word)
        # Break right after a sentence-ending word once the line has at least two words (or one long word).
        token = word["text"]
        if PUNCT_END_RE.search(token) and (len(current) >= 2 or len(token) >= 8 or word["end"] - current[0]["start"] > 1.3):
            lines.append(current)
            current = []
    if current:
        lines.append(current)
    return lines


def _decorate_plain(token: str, cfg: dict, is_keyword: bool, keyword_style: bool = True) -> str:
    if cfg["uppercase"]:
        token = token.upper()
    if keyword_style and is_keyword:
        return "{\\c&H" + cfg["accent_bgr"] + "&}" + token + "{\\r}"
    return token


def build_ass(words: list[dict], style_id: str, width: int, height: int, *, orientation: str = "vertical", language: str | None = None) -> tuple[str, dict]:
    """Build an ASS document. Returns (ass_text, info)."""
    cfg = resolve_style(style_id, width, height, orientation)
    no_space = (language or "").lower() in NO_SPACE_LANGUAGES
    keywords = select_keywords(words, limit=6)
    lines = _group_lines(words, cfg, no_space)
    effective_limit = 5 if not no_space else 10
    if not words:
        info = {"style": cfg["id"], "events": 0, "lines": 0, "keywords": [], "font_size": cfg["font_size"], "margin_v": cfg["margin_v"], "label": cfg["label"]}
        return "", info

    events: list[dict] = []

    def line_bounds(line_index: int) -> tuple[float, float, float | None]:
        line = lines[line_index]
        start = max(0.0, line[0]["start"] - 0.03)
        end = line[-1]["end"] + 0.14
        next_start = None
        if line_index + 1 < len(lines):
            next_start = max(0.0, lines[line_index + 1][0]["start"] - 0.03)
            end = min(end, next_start - 0.01)
        end = max(start + 0.06, end)
        return start, end, next_start

    for line_index, line in enumerate(lines):
        start, end, next_start = line_bounds(line_index)
        if cfg["mode"] in ("line", "line_keywords"):
            tokens = [_clean_token(w["text"]).upper() if cfg["uppercase"] else _clean_token(w["text"]) for w in line]
            decorated: list[str] = []
            for token, word in zip(tokens, line):
                low = re.sub(r"^[^\w]+|[^\w]+$", "", token.lower())
                is_kw = low in keywords
                if cfg["mode"] == "line_keywords" and is_kw:
                    decorated.append("{\\c&H" + cfg["accent_bgr"] + "&}" + token + "{\\r}")
                else:
                    decorated.append(token)
            text = _join(decorated, no_space)
            if cfg.get("fade"):
                text = "{\\fad(70,70)}" + text
            events.append({"start": start, "end": end, "text": text})

        elif cfg["mode"] == "word_highlight":
            tokens = [_clean_token(w["text"]).upper() if cfg["uppercase"] else _clean_token(w["text"]) for w in line]
            for idx, word in enumerate(line):
                ev_start = max(0.0, word["start"] - (0.03 if idx == 0 else 0.0))
                if idx + 1 < len(line):
                    ev_end = max(ev_start + 0.05, line[idx + 1]["start"])
                else:
                    ev_end = max(ev_start + 0.08, end)
                parts: list[str] = []
                for j, token in enumerate(tokens):
                    if j == idx:
                        if cfg.get("pop"):
                            tag = "{\\c&H" + cfg["accent_bgr"] + "&\\fscx108\\fscy108\\t(0,75,\\fscx100\\fscy100)}"
                        else:
                            tag = "{\\c&H" + cfg["accent_bgr"] + "&}"
                        parts.append(tag + token + "{\\r}")
                    else:
                        parts.append(token)
                events.append({"start": ev_start, "end": ev_end, "text": _join(parts, no_space)})

        elif cfg["mode"] == "word_only":
            word = line[0]
            token = _clean_token(word["text"]).upper() if cfg["uppercase"] else _clean_token(word["text"])
            ev_start = max(0.0, word["start"] - 0.015)
            ev_end = max(ev_start + 0.07, word["end"] + 0.08)
            if next_start is not None:
                ev_end = min(ev_end, next_start - 0.005)
            ev_end = max(ev_start + 0.05, ev_end)
            low = re.sub(r"^[^\w]+|[^\w]+$", "", token.lower())
            bgr = cfg["accent_bgr"]
            # Shrink very long words so they stay inside the safe area.
            plain_len = len(re.sub(r"[^\w]", "", token)) or 1
            usable = cfg["width"] * cfg["max_width_ratio"]
            fit_font = int(usable / max(0.5, plain_len * 0.68))
            font_override = ""
            if fit_font < cfg["font_size"]:
                font_override = f"\\fs{max(24, fit_font)}"
            if cfg.get("pop"):
                tag = "{\\c&H" + bgr + "&" + font_override + "\\fscx112\\fscy112\\t(0,80,\\fscx100\\fscy100)}"
            else:
                tag = "{\\c&H" + bgr + "&" + font_override + "}"
            events.append({"start": ev_start, "end": ev_end, "text": tag + token + "{\\r}"})

    # Ensure events are chronological and non-overlapping.
    events.sort(key=lambda e: (e["start"], e["end"]))
    for i in range(len(events) - 1):
        if events[i]["end"] > events[i + 1]["start"]:
            events[i]["end"] = max(events[i]["start"] + 0.04, events[i + 1]["start"] - 0.005)

    style_line = (
        "Style: Default,{font},{size},{primary},{primary},{outline_col},{back_col},{bold},0,0,0,100,100,0,0,1,{outline},{shadow},2,{mlr},{mlr},{mv},1"
    ).format(
        font=cfg["font"], size=cfg["font_size"], primary=cfg["primary_ass"], outline_col=cfg["outline_ass"],
        back_col=cfg["back_ass"], bold=cfg["bold"], outline=cfg["outline"], shadow=cfg["shadow"],
        mlr=cfg["margin_lr"], mv=cfg["margin_v"],
    )
    header = "\n".join([
        "[Script Info]",
        "Title: ClipForge AI captions",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        style_line,
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    body = "\n".join(
        f"Dialogue: 0,{_fmt_time(e['start'])},{_fmt_time(e['end'])},Default,,0,0,0,,{e['text']}"
        for e in events if e["end"] - e["start"] >= 0.02
    )
    ass_text = header + "\n" + body + "\n"
    info = {
        "style": cfg["id"], "label": cfg["label"], "events": len(events), "lines": len(lines),
        "keywords": sorted(keywords), "font_size": cfg["font_size"], "margin_v": cfg["margin_v"],
        "font": cfg["font"], "accent": cfg["accent"], "mode": cfg["mode"],
        "first_event_start": events[0]["start"] if events else None, "last_event_end": events[-1]["end"] if events else None,
    }
    return ass_text, info


def write_ass(path: str | Path, words: list[dict], style_id: str, width: int, height: int, *, orientation: str = "vertical", language: str | None = None) -> dict:
    text, info = build_ass(words, style_id, width, height, orientation=orientation, language=language)
    if text:
        Path(path).write_text(text, encoding="utf-8")
    return info
