"""Shared data structures for the analysis pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Word:
    start: float
    end: float
    text: str
    probability: float = 0.0

    def to_dict(self) -> dict:
        return {"start": round(self.start, 3), "end": round(self.end, 3), "text": self.text, "probability": round(self.probability, 3)}

    @classmethod
    def from_dict(cls, data: dict) -> "Word":
        return cls(float(data["start"]), float(data["end"]), str(data["text"]), float(data.get("probability") or 0.0))


@dataclass
class Phrase:
    index: int
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)
    pause_before: float = 0.0
    pause_after: float = 0.0
    ends_sentence: bool = True
    is_question: bool = False
    is_exclamation: bool = False

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict:
        return {
            "index": self.index, "start": round(self.start, 3), "end": round(self.end, 3), "text": self.text,
            "words": [w.to_dict() for w in self.words], "pause_before": round(self.pause_before, 3),
            "pause_after": round(self.pause_after, 3), "ends_sentence": self.ends_sentence,
            "is_question": self.is_question, "is_exclamation": self.is_exclamation,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Phrase":
        return cls(
            index=int(data["index"]), start=float(data["start"]), end=float(data["end"]), text=str(data["text"]),
            words=[Word.from_dict(w) for w in data.get("words", [])], pause_before=float(data.get("pause_before", 0)),
            pause_after=float(data.get("pause_after", 0)), ends_sentence=bool(data.get("ends_sentence", True)),
            is_question=bool(data.get("is_question")), is_exclamation=bool(data.get("is_exclamation")),
        )


@dataclass
class Candidate:
    start: float
    end: float
    transcript: str
    category: str
    reason: str = ""
    score: float = 0.0
    breakdown: dict[str, float] = field(default_factory=dict)
    phrase_start: int | None = None
    phrase_end: int | None = None
    signals: dict[str, Any] = field(default_factory=dict)
    context_before: str = ""
    context_after: str = ""
    title: str = ""
    description: str = ""
    hashtags: list[str] = field(default_factory=list)
    caption: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["duration"] = round(self.duration, 3)
        data["start"] = round(self.start, 3)
        data["end"] = round(self.end, 3)
        return data
