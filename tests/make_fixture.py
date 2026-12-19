"""Build a synthetic test video with real spoken lines, pauses, motion and scene changes.

Used only for local end-to-end testing. Requires Windows speech synthesis (System.Speech)
and the project's FFmpeg. Output: tests/fixtures/demo_clip_source.mp4
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from video_engine.ffmpeg_utils import run_ffmpeg  # noqa: E402

FIXTURE_DIR = ROOT / "tests" / "fixtures"
OUTPUT = FIXTURE_DIR / "demo_clip_source.mp4"

LINES = [
    ("intro", "Welcome back to the show. Today we are going to talk about everyday habits and why small routines matter over time.", 0.6),
    ("kitchen fail", "But then my friend tried to microwave a whole egg. It exploded everywhere! I have never laughed so hard in my entire life. The kitchen looked like a crime scene and he just stood there saying, well, that was unexpected.", 1.6),
    ("boring", "Anyway, after we cleaned up, we talked about the weather and planned the rest of the week.", 2.8),
    ("clutch comeback", "Wait, hold on. You are telling me he actually won the tournament after breaking his controller? No way! That is the craziest comeback I have ever seen. He was one point away from losing and then hit three perfect shots in a row. Unbelievable!", 1.8),
    ("boring two", "We then discussed the schedule and agreed to meet again next Tuesday morning.", 3.0),
    ("secret", "Honestly, here is the thing nobody tells you. The best players are not the ones with the fastest hands. They are the ones who stay calm when everything goes wrong. That is the real secret.", 1.5),
    ("outro", "Thanks for listening. Please check the notes below for more details about our next episode.", 0.3),
]

COLORS = [(45, 60, 25), (30, 80, 110), (65, 50, 35), (25, 95, 80), (70, 45, 50), (35, 70, 120), (60, 55, 45)]


def tts_line(text: str, out_wav: Path) -> None:
    safe_text = text.replace("'", "''")
    script = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = 1
$s.Volume = 100
$s.SetOutputToWaveFile('{str(out_wav).replace("'", "''")}')
$s.Speak('{safe_text}')
$s.Dispose()
"""
    script_path = out_wav.with_suffix(".ps1")
    script_path.write_text(script, encoding="utf-8")
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
        capture_output=True, text=True, timeout=90,
    )
    script_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not out_wav.exists() or out_wav.stat().st_size < 1000:
        raise RuntimeError(f"TTS failed: {proc.stderr[-500:]}")


def read_wav(path: Path) -> tuple[wave._wave_params, bytes]:
    with wave.open(str(path), "rb") as wav:
        return wav.getparams(), wav.readframes(wav.getnframes())


def build_audio(work: Path) -> tuple[Path, list[float]]:
    """Return merged WAV path and start/end times per spoken line."""
    merged = work / "speech_merged.wav"
    params = None
    all_bytes = bytearray()
    spans: list[float] = []
    cursor = 0.0
    for index, (_label, text, pause_after) in enumerate(LINES):
        line_wav = work / f"line_{index}.wav"
        tts_line(text, line_wav)
        p, data = read_wav(line_wav)
        if params is None:
            params = p
        elif (p.nchannels, p.sampwidth, p.framerate) != (params.nchannels, params.sampwidth, params.framerate):
            # Re-encode to the first line's format
            target = work / f"line_{index}_norm.wav"
            proc = run_ffmpeg(["-i", str(line_wav), "-ac", str(params.nchannels), "-ar", str(params.framerate), "-c:a", "pcm_s16le", str(target)])
            if proc.returncode != 0:
                raise RuntimeError("ffmpeg failed to normalize TTS line")
            p, data = read_wav(target)
        duration = len(data) / float(p.framerate * p.nchannels * p.sampwidth)
        spans.extend([cursor, cursor + duration])
        all_bytes.extend(data)
        silence_frames = int(pause_after * p.framerate)
        frame_size = p.nchannels * p.sampwidth
        all_bytes.extend(b"\x00" * (silence_frames * frame_size))
        cursor += duration + pause_after
        print(f"line {index + 1}/{len(LINES)}: {duration:.1f}s, ends at {cursor:.1f}s")
    assert params is not None
    with wave.open(str(merged), "wb") as out:
        out.setnchannels(params.nchannels)
        out.setsampwidth(params.sampwidth)
        out.setframerate(params.framerate)
        out.writeframes(bytes(all_bytes))
    return merged, spans


def build_video(audio_wav: Path, spans: list[float], work: Path) -> None:
    p, _data = read_wav(audio_wav)
    total = 0.0
    with wave.open(str(audio_wav), "rb") as wav:
        total = wav.getnframes() / float(wav.getframerate())
    fps = 24
    width, height = 1280, 720
    raw_avi = work / "video_raw.avi"
    writer = cv2.VideoWriter(str(raw_avi), cv2.VideoWriter_fourcc(*"MJPG"), fps, (width, height))
    total_frames = int(round(total * fps))
    # Map times to a "scene" (including pauses). Alternate scenes at every line and its pause.
    boundaries: list[tuple[float, int, str]] = []
    for idx in range(len(LINES)):
        start = spans[idx * 2]
        end = spans[idx * 2 + 1]
        pause_end = spans[(idx + 1) * 2] if idx + 1 < len(LINES) else total
        boundaries.append((start, idx, LINES[idx][0]))
        boundaries.append((end, idx + 1, f"{LINES[idx][0]} reaction"))

    def scene_at(t: float) -> tuple[int, str]:
        current = (0, LINES[0][0])
        for b_start, b_idx, b_label in boundaries:
            if t >= b_start - 0.03:
                current = (b_idx, b_label)
            else:
                break
        return current

    for frame_idx in range(total_frames):
        t = frame_idx / fps
        scene_idx, label = scene_at(t)
        color = COLORS[scene_idx % len(COLORS)]
        img = np.zeros((height, width, 3), dtype=np.uint8)
        img[:] = color
        # Soft gradient background
        grad = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
        img = np.clip(img.astype(np.float32) + grad * np.array([25, 10, 35], dtype=np.float32), 0, 255).astype(np.uint8)
        # Animated "subject" circles to create motion and frame-level changes
        phase = t * 1.7
        for k in range(7):
            cx = int(width * (0.12 + 0.12 * k) + 90 * np.sin(phase * (0.6 + 0.13 * k) + k))
            cy = int(height * (0.38 + 0.12 * np.sin(phase * 0.8 + k * 1.3)))
            radius = 34 + (k % 3) * 14
            col = ((73 * k + 60) % 255, (111 * k + 90) % 255, (167 * k + 140) % 255)
            cv2.circle(img, (cx, cy), radius, col, -1, lineType=cv2.LINE_AA)
            cv2.circle(img, (cx, cy), radius, (245, 245, 245), 2, lineType=cv2.LINE_AA)
        if scene_idx % 3 == 1:
            # Sharp flashes around "action" scenes
            if (frame_idx % 16) < 3:
                cv2.rectangle(img, (0, 0), (width - 1, height - 1), (240, 240, 250), 24)
        cv2.rectangle(img, (0, 0), (width, 92), (16, 18, 26), -1)
        cv2.putText(img, f"CLIPFORGE TEST | {label.upper()}", (28, 58), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (240, 240, 245), 2, cv2.LINE_AA)
        cv2.putText(img, f"t={t:05.1f}s  scene={scene_idx}", (width - 360, height - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (210, 215, 230), 2, cv2.LINE_AA)
        writer.write(img)
    writer.release()
    proc = run_ffmpeg([
        "-i", str(raw_avi), "-i", str(audio_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(OUTPUT),
    ], timeout=600)
    if proc.returncode != 0 or not OUTPUT.exists():
        raise RuntimeError(f"ffmpeg mux failed: {proc.stderr[-1200:]}")
    print(f"fixture: {OUTPUT} ({OUTPUT.stat().st_size / 1024 / 1024:.1f} MB, {total:.1f}s)")


def main() -> None:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clipforge_fixture_") as temp:
        work = Path(temp)
        audio, spans = build_audio(work)
        build_video(audio, spans, work)


if __name__ == "__main__":
    main()
