"""Dev helper: re-run the moment engine on cached analysis for a job and list top candidates."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_engine.moment_detection.content_type import detect_content_type
from ai_engine.moment_detection.viral_engine import ViralMomentEngine
from ai_engine.transcription.segments import build_phrases
from ai_engine.types import Word
from backend.core.config import JOBS_DIR, get_default_settings
from backend.database import repository as repo


def load_cache(job_id: str, name: str):
    for path in (JOBS_DIR / job_id / "cache").glob(f"{name}.json"):
        return json.loads(path.read_text(encoding="utf-8"))["value"]
    raise FileNotFoundError(name)


def main() -> None:
    job_id = sys.argv[1]
    job = repo.get_job(job_id)
    cache = JOBS_DIR / job_id / "cache"
    transcript = None
    for path in cache.glob("transcript.json"):
        transcript = json.loads(path.read_text(encoding="utf-8"))["value"]
    audio = load_cache(job_id, "audio")
    visual = load_cache(job_id, "visual")
    meta = job["metadata"]["media"]
    options = {**get_default_settings(), **(job.get("options") or {}), "min_viral_score": 42, "max_clips": 4, "llm_enabled": False}
    words = [Word.from_dict(w) for w in transcript["words"]]
    phrases = build_phrases(words, language=transcript.get("language"))
    ct = detect_content_type(transcript["text"], audio, visual, duration=meta["duration"], source_title="Test")
    engine = ViralMomentEngine(options)
    result = engine.find(phrases=phrases, audio=audio, visual=visual, meta=meta, content_type=ct["type"], duration=meta["duration"], content_type_label=ct["label"])
    print("content:", ct["type"], ct["confidence"], ct["reasons"])
    print("phrases:")
    for p in phrases:
        print(f"  {p.index:2d} {p.start:6.2f}-{p.end:6.2f} {p.text[:90]}")
    print("\ntop candidates:")
    for c in result["candidates"][:18]:
        s = c.signals
        print(f"  {c.score:5.1f} {c.category:12s} {c.start:6.2f}-{c.end:6.2f} ({c.duration:4.1f}s) k={s.get('kind')} text={c.transcript[:70]!r}")
    print("\nselected:")
    for c in result["selected"]:
        print(f"  {c.score:5.1f} {c.category:12s} {c.start:6.2f}-{c.end:6.2f} ({c.duration:4.1f}s) | {c.title}")
        print("     ", c.transcript[:200])
        print("      tags", c.hashtags, "| scores", c.breakdown.get("scores"))
    print("diagnostics:", {k: v for k, v in result["diagnostics"].items() if k not in ("warnings", "note")})


if __name__ == "__main__":
    main()
