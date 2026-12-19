"""Subtitle style definitions and ASS colour helpers."""
from __future__ import annotations

STYLE_CONFIGS = {
    "classic_white": {
        "label": "Classic white", "font": "Arial", "font_ratio": 0.040, "primary": "#FFFFFF", "accent": "#FFFFFF",
        "outline_ratio": 0.070, "shadow_ratio": 0.028, "bold": -1, "italic": 0, "uppercase": False,
        "mode": "line", "max_chars": 22, "max_words": 5, "max_line_seconds": 2.9, "margin_v_ratio": 0.15,
        "max_width_ratio": 0.86, "fade": True, "pop": False,
    },
    "bold_creator": {
        "label": "Bold creator", "font": "Arial Black", "font_ratio": 0.0435, "primary": "#FFFFFF", "accent": "#FFE45C",
        "outline_ratio": 0.078, "shadow_ratio": 0.032, "bold": -1, "italic": 0, "uppercase": True,
        "mode": "word_highlight", "max_chars": 18, "max_words": 4, "max_line_seconds": 2.5, "margin_v_ratio": 0.155,
        "max_width_ratio": 0.86, "fade": False, "pop": True,
    },
    "keyword_highlight": {
        "label": "Highlighted keywords", "font": "Arial Black", "font_ratio": 0.041, "primary": "#FFFFFF", "accent": "#FFE45C",
        "outline_ratio": 0.074, "shadow_ratio": 0.030, "bold": -1, "italic": 0, "uppercase": False,
        "mode": "line_keywords", "max_chars": 21, "max_words": 5, "max_line_seconds": 2.8, "margin_v_ratio": 0.155,
        "max_width_ratio": 0.86, "fade": True, "pop": False,
    },
    "minimal_professional": {
        "label": "Minimal professional", "font": "Segoe UI", "font_ratio": 0.0335, "primary": "#FFFFFF", "accent": "#FFFFFF",
        "outline_ratio": 0.050, "shadow_ratio": 0.020, "bold": -1, "italic": 0, "uppercase": False,
        "mode": "line", "max_chars": 28, "max_words": 7, "max_line_seconds": 3.4, "margin_v_ratio": 0.135,
        "max_width_ratio": 0.82, "fade": True, "pop": False, "back_colour": "#CC101014",
    },
    "dynamic_word": {
        "label": "Dynamic word-by-word", "font": "Arial Black", "font_ratio": 0.060, "primary": "#FFFFFF", "accent": "#5CE1FF",
        "outline_ratio": 0.068, "shadow_ratio": 0.030, "bold": -1, "italic": 0, "uppercase": True,
        "mode": "word_only", "max_chars": 16, "max_words": 1, "max_line_seconds": 1.4, "margin_v_ratio": 0.17,
        "max_width_ratio": 0.86, "fade": False, "pop": True,
    },
}

DEFAULT_STYLE = "bold_creator"


def hex_to_bgr(hex_color: str) -> str:
    """Convert #RRGGBB to the 6-digit BBGGRR order used inside ASS override tags."""
    value = (hex_color or "#FFFFFF").strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        value = "FFFFFF"
    try:
        r, g, b = value[0:2], value[2:4], value[4:6]
        int(value, 16)
    except ValueError:
        r, g, b = "FF", "FF", "FF"
    return f"{b}{g}{r}".upper()


def ass_style_color(hex_color: str) -> str:
    """ASS style colours use &HAABBGGRR."""
    return "&H00" + hex_to_bgr(hex_color) + "&"


def resolve_style(style_id: str, width: int, height: int, orientation: str) -> dict:
    style_id = style_id if style_id in STYLE_CONFIGS else DEFAULT_STYLE
    cfg = dict(STYLE_CONFIGS[style_id])
    cfg["id"] = style_id
    cfg["width"] = int(width)
    cfg["height"] = int(height)
    cfg["orientation"] = orientation
    font_size = max(16, int(round(height * cfg["font_ratio"])))
    # Landscape and square exports can fit more characters per line; vertical stays compact.
    if orientation == "landscape":
        cfg["max_chars"] = int(round(cfg["max_chars"] * 1.22))
        cfg["max_words"] = int(round(cfg["max_words"] * 1.2))
    elif orientation == "square":
        cfg["max_chars"] = int(round(cfg["max_chars"] * 1.08))
    # Fit the requested safe width.
    margin_x = int(round(width * 0.07))
    usable_width = max(40, width - 2 * margin_x)
    fit_chars = max(4, int(usable_width / max(1.0, font_size * 0.64)))
    cfg["max_chars"] = max(4, min(cfg["max_chars"], fit_chars))
    cfg["margin_lr"] = margin_x
    cfg["margin_v"] = int(round(height * cfg["margin_v_ratio"]))
    cfg["font_size"] = font_size
    cfg["outline"] = round(max(1.5, font_size * cfg["outline_ratio"]), 2)
    cfg["shadow"] = round(max(0.5, font_size * cfg["shadow_ratio"]), 2)
    cfg["primary_ass"] = ass_style_color(cfg["primary"])
    cfg["accent_ass"] = ass_style_color(cfg["accent"])
    cfg["outline_ass"] = ass_style_color("#08080C")
    cfg["back_ass"] = "&H90000000" if not cfg.get("back_colour") else "&H" + "B0" + hex_to_bgr(cfg["back_colour"].lstrip("#")) + "&"
    cfg["primary_bgr"] = hex_to_bgr(cfg["primary"])
    cfg["accent_bgr"] = hex_to_bgr(cfg["accent"])
    return cfg
