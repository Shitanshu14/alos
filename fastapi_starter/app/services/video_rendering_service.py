"""
Week 7 (extended) — Render a real, playable video from a generated script.

content_generation_service.py writes a scene-by-scene script for
content_type="video". This module turns that script into a REAL .mp4:
one designed slide per scene (chapter header, scene label, auto-sized body
text, progress bar) + offline text-to-speech narration (espeak-ng), encoded
with ffmpeg. No paid API and no internet call - everything runs on this
server for free.

What a render produces (all under <output_dir>/videos/, same base name):
    <id>.mp4   the video (H.264 + AAC, `faststart` so playback begins before the
               whole file downloads)
    <id>.vtt   WebVTT captions, one cue per scene (accessibility; <track> tag)
    <id>.jpg   poster frame (first slide) for <video poster="...">

Changes vs. the original moviepy version:
  * ffmpeg is called directly (system ffmpeg, falling back to the binary that
    ships with the `imageio-ffmpeg` wheel). moviepy was dropped: it was slow
    for what are mostly static frames, and it pinned Pillow to a release with
    dozens of known CVEs.
  * At most MAX_CONCURRENT_RENDERS renders run at once (a semaphore). Each
    render is CPU/RAM heavy and the pipeline runs in an in-process thread pool;
    unbounded concurrency would OOM a small instance.

Honesty about quality: this is a "narrated slideshow" style video, not
hand-drawn animation - the ceiling of what is achievable locally without a
paid AI video service. The script (see content_generation_service) is the
brief such a service - or a human animator - would need, so swapping this
module out later changes nothing upstream.

If a render fails, VideoRenderingError is raised and the caller falls back to
script-only content instead of crashing the chapter pipeline.
"""
import logging
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
import wave
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from ..config import settings
from .butterfly_photo_animation import draw_butterfly_stage
from .kite_animation import KITE_LABELS, draw_kite_scene, load_kite_photo
from .sound_animation import SOUND_LABELS, draw_sound_scene
from .pulley_animation import PULLEY_LABELS, draw_pulley_scene
from .lesson_photos import butterfly_stage_photo, draw_photo_scene, find_scene_footage, find_scene_photo, isolate_photo_subject, topic_photo
from .magnet_photo_animation import draw_magnets, load_magnet_photo, magnet_sprite
from .plant_photo_animation import draw_plant_photo, load_plant_photos, plant_photo_scene
from .photosynthesis_animation import draw_photosynthesis
from .upload_walkthrough import draw_upload_step, upload_step
from .visual_scene import draw_diagram, draw_photo_stages, draw_physical_scene, uses_physical_motion
from .lesson_outline import lesson_sections
from .lesson_scene import LessonScene
from .motion_graph import draw_motion_graph
from .water_cycle_animation import draw_water_cycle, water_phases, write_water_frames

logger = logging.getLogger("app.services.video_rendering_service")

SLIDE_SIZE = (1280, 720)
FPS = 15                       # slides are static; low fps keeps files tiny
NARRATION_PLAYBACK_SPEED = 1.10
NARRATION_WORDS_PER_MINUTE = 150   # a little slower than espeak's default: for learners

BG_COLOR = (15, 23, 42)           # slate-900
PANEL_COLOR = (30, 41, 59)        # slate-800 (header band / progress track)
SLIDE_BG_COLOR = BG_COLOR         # kept for backwards compatibility
SLIDE_TEXT_COLOR = (241, 245, 249)
HEADER_TEXT_COLOR = (203, 213, 225)
CHIP_TEXT_COLOR = (15, 23, 42)
ACCENTS = {
    "intro": (96, 165, 250),      # blue
    "overview": (167, 139, 250),  # violet
    "concept": (52, 211, 153),    # green
    "recap": (251, 191, 36),      # amber
    "default": (147, 197, 253),
}

FONT_PATH_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",   # Linux / the Docker image
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",      # macOS
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/arialbd.ttf",                           # Windows
    "C:/Windows/Fonts/arial.ttf",
]
# DejaVu Sans has no Devanagari glyphs - Hindi rendered as empty "tofu" boxes.
# Noto Sans Devanagari is used automatically for Devanagari text runs.
DEVANAGARI_FONT_CANDIDATES = [
    str(Path(os.getenv("LOCALAPPDATA") or "/nonexistent") / "ALOS" / "fonts" / "NotoSansDevanagari.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/System/Library/Fonts/Supplemental/DevanagariMT.ttc",    # macOS
    "/System/Library/Fonts/Kohinoor.ttc",
    "C:/Windows/Fonts/Nirmala.ttf",                           # Windows
]
TITLE_FONT_SIZE = 40
BODY_FONT_SIZES = (46, 42, 38, 34, 30, 27, 24)   # tried largest-first until the text fits
BODY_TOP = 215
BODY_BOTTOM = 650

# Bounds how many renders run at once (see module docstring).
_render_slots = threading.BoundedSemaphore(max(1, int(getattr(settings, "MAX_CONCURRENT_RENDERS", 1))))


class VideoRenderingError(Exception):
    """Raised when video rendering can't complete (missing system deps,
    bad script format, etc). Callers should treat this as non-fatal and
    fall back to script-only content."""


# --------------------------------------------------------------------------- #
# Script parsing
# --------------------------------------------------------------------------- #
_SCENE_RE = re.compile(r"Scene\s+\d+\s*(?:\(([^)]*)\))?\s*:\s*(.+)")


def _parse_scene_details(script_body: str) -> list:
    """Pulls 'Scene N (Label): text' lines out of the generated script.
    Returns [{"label": str, "text": str}, ...]; falls back to treating
    non-empty lines as scenes if the expected format isn't found."""
    scenes = []
    for line in script_body.splitlines():
        m = _SCENE_RE.search(line.strip())
        if m:
            scenes.append({"label": (m.group(1) or "").strip(), "text": m.group(2).strip()})

    if not scenes:
        lines = [
            l.strip() for l in script_body.splitlines()
            if l.strip() and not l.strip().startswith("[") and "SCRIPT" not in l.upper()
        ]
        scenes = [{"label": "", "text": t} for t in (lines if lines else [script_body[:200]])]

    return scenes


def _parse_scenes(script_body: str) -> list:
    """Scene texts only (kept for backwards compatibility / tests)."""
    return [s["text"] for s in _parse_scene_details(script_body)]


def _scene_kind(label: str) -> str:
    l = (label or "").lower()
    if l.startswith(("intro", "परिचय")):
        return "intro"
    if l.startswith(("what we", "overview", "इस पाठ")):
        return "overview"
    if l.startswith(("key idea", "मुख्य")):
        return "concept"
    if l.startswith(("recap", "दोहराव")):
        return "recap"
    return "default"


# --------------------------------------------------------------------------- #
# Fonts / text layout (per-script font choice - see Devanagari note above)
# --------------------------------------------------------------------------- #
def _contains_devanagari(text: str) -> bool:
    """Devanagari Unicode block is U+0900-U+097F (Hindi, Marathi, Sanskrit...)."""
    return any("\u0900" <= ch <= "\u097F" for ch in text)


@lru_cache(maxsize=64)
def _load_truetype(path: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(path, size)


def _get_font(size: int, text: str = ""):
    from PIL import ImageFont

    candidates = DEVANAGARI_FONT_CANDIDATES if _contains_devanagari(text) else FONT_PATH_CANDIDATES
    for path in candidates:
        if Path(path).exists():
            return _load_truetype(path, size)
    # Fall back to the other script's font rather than PIL's tiny bitmap default.
    for path in FONT_PATH_CANDIDATES + DEVANAGARI_FONT_CANDIDATES:
        if Path(path).exists():
            return _load_truetype(path, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _split_script_runs(text: str) -> list:
    """Splits text into consecutive runs of the same script (Devanagari vs
    everything else): no single installed font covers both and PIL has no
    automatic font-fallback, so mixed text is drawn run-by-run."""
    runs = []
    current_is_dev = None
    current = ""
    for ch in text:
        is_dev = "\u0900" <= ch <= "\u097F"
        if current_is_dev is None:
            current_is_dev = is_dev
            current = ch
        elif is_dev == current_is_dev:
            current += ch
        else:
            runs.append((current, current_is_dev))
            current = ch
            current_is_dev = is_dev
    if current:
        runs.append((current, current_is_dev))
    return runs


def _text_width_mixed(draw, text: str, size: int) -> int:
    width = 0
    for run_text, is_dev in _split_script_runs(text):
        font = _get_font(size, text=run_text if is_dev else "")
        bbox = draw.textbbox((0, 0), run_text, font=font)
        width += bbox[2] - bbox[0]
    return width


def _draw_mixed_script_text(draw, xy, text: str, fill, size: int) -> None:
    x, y = xy
    for run_text, is_dev in _split_script_runs(text):
        font = _get_font(size, text=run_text if is_dev else "")
        draw.text((x, y), run_text, fill=fill, font=font)
        bbox = draw.textbbox((0, 0), run_text, font=font)
        x += bbox[2] - bbox[0]


def _wrap_text(text: str, size: int, max_width: int) -> list:
    """Word-wraps text to max_width using the correct per-script font."""
    from PIL import Image, ImageDraw
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if _text_width_mixed(draw, candidate, size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fit_single_line(draw, text: str, start_size: int, min_size: int, max_width: int):
    """Largest size (down to min_size) at which `text` fits on one line;
    truncates with an ellipsis if even min_size is too wide."""
    size = start_size
    while size > min_size and _text_width_mixed(draw, text, size) > max_width:
        size -= 2
    if _text_width_mixed(draw, text, size) > max_width:
        while len(text) > 1 and _text_width_mixed(draw, text + "…", size) > max_width:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, size


def _make_slide_image(scene_number: int, chapter_name: str, scene_text: str, out_path: str,
                      *, total: int = None, label: str = "") -> None:
    """Draws one 1280x720 slide: header band with the chapter name and 'n / total',
    a coloured label chip, body text auto-shrunk to fit, and a progress bar."""
    from PIL import Image, ImageDraw

    total = total or scene_number
    accent = ACCENTS[_scene_kind(label)]
    img = Image.new("RGB", SLIDE_SIZE, color=BG_COLOR)
    draw = ImageDraw.Draw(img)
    width, height = SLIDE_SIZE

    # Header band
    draw.rectangle([0, 0, width, 108], fill=PANEL_COLOR)
    counter = f"{scene_number} / {total}"
    counter_w = _text_width_mixed(draw, counter, 28)
    title, title_size = _fit_single_line(draw, chapter_name, TITLE_FONT_SIZE, 26, width - 120 - counter_w - 40)
    _draw_mixed_script_text(draw, (60, 26), title, fill=HEADER_TEXT_COLOR, size=title_size)
    _draw_mixed_script_text(draw, (width - 60 - counter_w, 36), counter, fill=accent, size=28)

    # Label chip
    y = 140
    if label:
        label_text, label_size = _fit_single_line(draw, label.upper(), 24, 18, width - 200)
        chip_w = _text_width_mixed(draw, label_text, label_size) + 44
        draw.rounded_rectangle([60, y, 60 + chip_w, y + 46], radius=23, fill=accent)
        _draw_mixed_script_text(draw, (82, y + 6), label_text, fill=CHIP_TEXT_COLOR, size=label_size)

    # Body: largest font size at which the text fits the body box
    max_width = width - 160
    box_height = BODY_BOTTOM - BODY_TOP
    chosen_lines, chosen_size = None, BODY_FONT_SIZES[-1]
    for size in BODY_FONT_SIZES:
        line_h = int(size * 1.4)
        lines = _wrap_text(scene_text, size, max_width)
        if len(lines) * line_h <= box_height:
            chosen_lines, chosen_size = lines, size
            break
    if chosen_lines is None:
        size = BODY_FONT_SIZES[-1]
        max_lines = max(1, box_height // int(size * 1.4))
        lines = _wrap_text(scene_text, size, max_width)
        chosen_lines, chosen_size = lines[:max_lines], size
        chosen_lines[-1] = chosen_lines[-1].rstrip(" .,;") + "…"

    line_h = int(chosen_size * 1.4)
    block_h = len(chosen_lines) * line_h
    # Centre the text block vertically in the body area (short scenes otherwise
    # leave the lower half of the slide empty); nudged up slightly for balance.
    ty = BODY_TOP + max(0, (box_height - block_h) // 2 - 30)
    draw.rectangle([60, ty, 68, ty + block_h - 8], fill=accent)  # accent rule
    for line in chosen_lines:
        _draw_mixed_script_text(draw, (96, ty), line, fill=SLIDE_TEXT_COLOR, size=chosen_size)
        ty += line_h

    # Progress bar
    draw.rectangle([0, height - 14, width, height], fill=PANEL_COLOR)
    draw.rectangle([0, height - 14, int(width * scene_number / max(total, 1)), height], fill=accent)

    img.save(out_path)


# --------------------------------------------------------------------------- #
# Narration
# --------------------------------------------------------------------------- #
def _piper_model(language: str) -> Path | None:
    voice = {"hi": "hi_IN-rohan-medium", "en": "en_US-lessac-medium"}[language]
    default_dir = Path(__file__).resolve().parents[2] / "piper_voices" / voice
    model = Path(os.getenv(f"PIPER_MODEL_{language.upper()}") or default_dir / f"{voice}.onnx")
    if find_spec("piper") and model.is_file() and Path(f"{model}.json").is_file():
        return model
    return None


def _espeak_binary() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


def narration_available() -> bool:
    """Report whether the host has a usable configuration for both languages."""
    return bool(_espeak_binary() or (_piper_model("en") and _piper_model("hi")))


def _silent_duration(text: str) -> float:
    """How long to show a slide with no narration: ~reading speed, min 4 s."""
    return max(len(text.split()) / 2.5 + 1.5, 4.0)


def _narrate(text: str, out_path: str) -> None:
    """Prefer Windows Hindi voices for Hindi scenes, with Piper and eSpeak fallbacks."""
    voice = "hi" if _contains_devanagari(text) else "en"
    if voice == "hi" and os.name == "nt" and (powershell := shutil.which("powershell.exe")):
        voice_script = Path(__file__).with_name("windows_hindi_voice.ps1")
        try:
            subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-File", str(voice_script),
                 str(Path(out_path).resolve())],
                input=text.encode("utf-8"),
                check=True,
                capture_output=True,
                timeout=30,
            )
            if _wav_duration(out_path) > 0:
                return
        except (OSError, EOFError, wave.Error, subprocess.SubprocessError):
            logger.info("Windows Hindi voice unavailable for scene, trying Piper")
        Path(out_path).unlink(missing_ok=True)

    model = _piper_model(voice)
    if model:
        try:
            subprocess.run(
                [sys.executable, "-m", "piper", "--model", str(model), "--output-file", out_path],
                input=text.encode("utf-8"),
                check=True,
                capture_output=True,
                timeout=60,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            if _wav_duration(out_path) <= 0:
                raise VideoRenderingError("Piper produced no audio")
            return
        except (OSError, EOFError, wave.Error, subprocess.SubprocessError, VideoRenderingError) as exc:
            Path(out_path).unlink(missing_ok=True)
            detail = getattr(exc, "stderr", None)
            logger.warning("Piper failed for %s: %s", voice, detail.decode("utf-8", errors="replace")[-500:] if detail else exc)
            if not _espeak_binary():
                raise VideoRenderingError(f"Piper could not narrate the {voice} scene") from exc

    binary = _espeak_binary()
    if not binary:
        raise VideoRenderingError(f"No narration engine configured for {voice}")

    cmd = [binary, "-v", voice, "-s", str(NARRATION_WORDS_PER_MINUTE), "--stdin", "-w", out_path]
    try:
        subprocess.run(cmd, input=text.encode("utf-8"), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderingError("Text-to-speech timed out") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode("utf-8", errors="replace").strip()
        raise VideoRenderingError(f"Text-to-speech failed: {detail or exc}") from exc

    out = Path(out_path)
    if not out.exists() or out.stat().st_size == 0:
        raise VideoRenderingError("Text-to-speech produced no audio")


def _wav_duration(path: str) -> float:
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


# --------------------------------------------------------------------------- #
# ffmpeg
# --------------------------------------------------------------------------- #
def _ffmpeg_binary() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # ImportError, or the wheel has no binary for this platform
        raise VideoRenderingError(
            "ffmpeg not found - install it (apt-get install ffmpeg) or `pip install imageio-ffmpeg`"
        ) from exc


def ffmpeg_available() -> bool:
    try:
        _ffmpeg_binary()
        return True
    except VideoRenderingError:
        return False


def _run_ffmpeg(args: list, timeout: int = 180) -> None:
    cmd = [_ffmpeg_binary(), "-hide_banner", "-loglevel", "error", "-y", *args]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderingError("ffmpeg timed out") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode("utf-8", errors="replace").strip()[-400:]
        raise VideoRenderingError(f"ffmpeg failed: {detail or exc}") from exc


def _prepare_scene_footage(query, folder):
    from PIL import Image

    folder.mkdir()
    clip = folder / "source"
    asset = find_scene_footage(query, clip)
    if not asset:
        return None, []
    try:
        _run_ffmpeg(["-i", str(clip), "-t", "8", "-an", "-vf",
                     f"fps={FPS},scale=640:314:force_original_aspect_ratio=decrease",
                     str(folder / "%05d.jpg")], timeout=30)
        frames = []
        for path in sorted(folder.glob("*.jpg")):
            with Image.open(path) as frame:
                frames.append(frame.convert("RGB"))
        if len(frames) >= FPS:
            return asset, frames
    except (OSError, VideoRenderingError):
        logger.info("Commons clip decoding failed; using a diagram")
    return None, []


def _encode_segment(slide_path: str, audio_path, duration: float, out_path: str, *, animated: bool = False) -> None:
    """One scene -> one mp4 segment (still image for `duration` seconds + optional audio)."""
    args = [] if animated else ["-loop", "1"]
    args += ["-framerate", str(FPS), "-i", slide_path]
    if audio_path:
        args += ["-i", audio_path]
    args += ["-t", f"{duration:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", str(FPS * 2)]
    if animated:
        args += ["-vf", f"scale={SLIDE_SIZE[0]}:{SLIDE_SIZE[1]}"]
    if audio_path:
        # apad + -t: keep the slide up a moment after the voice ends
        args += ["-af", f"atempo={NARRATION_PLAYBACK_SPEED},volume=-2dB,alimiter=limit=0.8:level=0:latency=1,apad", "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "1"]
    else:
        args += ["-an"]
    _run_ffmpeg(args + [out_path])


def _vtt_timestamp(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _write_vtt(path: Path, cues: list) -> None:
    """cues: [(start_seconds, end_seconds, text), ...]"""
    lines = ["WEBVTT", ""]
    for i, (start, end, text) in enumerate(cues, start=1):
        lines += [str(i), f"{_vtt_timestamp(start)} --> {_vtt_timestamp(end)}", text, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def artifact_paths(relative_mp4: str) -> list:
    """All files a render produced for a given 'videos/<id>.mp4' path."""
    base = relative_mp4[: -len(".mp4")] if relative_mp4.endswith(".mp4") else relative_mp4
    return [relative_mp4, base + ".vtt", base + ".jpg", base + ".credits.json"]


def delete_rendered(relative_mp4: str, output_dir: str) -> None:
    """Removes a render's files (used when the DB write that would have
    referenced them fails, so they don't pile up as orphans)."""
    root = Path(output_dir).resolve()
    for rel in artifact_paths(relative_mp4):
        try:
            target = (root / rel).resolve()
            if root in target.parents and target.exists():
                target.unlink()
        except OSError:
            logger.warning("Could not delete rendered file %s", rel)


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def render_video(chapter_name: str, script_body: str, output_dir: str, *, source_pdf: str | None = None, source_text: str = "") -> str:
    """Renders the script into a real .mp4 (+ .vtt captions + .jpg poster) under
    output_dir/videos/. Returns the mp4's relative path ('videos/<id>.mp4') for
    building a servable media_url. Raises VideoRenderingError on failure -
    callers should catch it and fall back to script-only content."""
    scenes = _parse_scene_details(script_body)
    if not scenes:
        raise VideoRenderingError("Could not extract any scenes from the script")

    if not _render_slots.acquire(timeout=getattr(settings, "RENDER_QUEUE_TIMEOUT_SECONDS", 900)):
        raise VideoRenderingError("Too many videos are rendering right now - try again shortly")
    try:
        plant_photos = load_plant_photos() if any(s["label"] == "Making glucose" for s in scenes) else {}
        magnet_photo = load_magnet_photo() if any(s["label"] == "Same poles repel" for s in scenes) else None
        kite = tuple(scene["label"] for scene in scenes[:4]) == KITE_LABELS
        kite_photo = load_kite_photo() if kite else None
        teaching_labels = tuple(scene["label"] for scene in scenes[:3])
        scripted_motion = teaching_labels in (SOUND_LABELS, PULLEY_LABELS)
        photo = None if plant_photos or magnet_photo or kite or scripted_motion else topic_photo(chapter_name, script_body, source_pdf)
        sections, _ = lesson_sections(source_text)
        source_by_heading = dict(sections)
        return _render_locked(chapter_name, scenes, output_dir, photo, plant_photos=plant_photos, magnet_photo=magnet_photo, kite=kite, kite_photo=kite_photo, source_pdf=source_pdf, source_by_heading=source_by_heading)
    finally:
        _render_slots.release()


def _render_locked(chapter_name: str, scenes: list, output_dir: str, photo=None, *, plant_photos=None, magnet_photo=None, kite=False, kite_photo=None, source_pdf=None, source_by_heading=None) -> str:
    source_by_heading = source_by_heading or {}
    timed_scenes = []
    teaching_labels = tuple(scene["label"] for scene in scenes[:3])
    teaching_draw = {SOUND_LABELS: draw_sound_scene, PULLEY_LABELS: draw_pulley_scene}.get(teaching_labels)
    for scene in scenes:
        sentences = re.split(r"(?<=[.!?।])\s+", scene["text"])
        steps = {upload_step(sentence) for sentence in sentences} - {None}
        if len(sentences) > 1 and (len(water_phases(scene["text"])) > 1 or len(steps) > 1):
            timed_scenes.extend({"label": scene["label"], "text": sentence} for sentence in sentences)
        else:
            timed_scenes.append(scene)
    scenes = timed_scenes
    photosynthesis = any(scene["label"] == "Making glucose" for scene in scenes)
    butterfly = all(label in {scene["label"] for scene in scenes} for label in (
        "Butterfly egg", "Caterpillar", "Chrysalis", "Adult butterfly"
    ))

    videos_dir = Path(output_dir) / "videos"
    videos_dir.mkdir(parents=True, exist_ok=True)
    work_id = uuid.uuid4().hex[:12]
    work_dir = videos_dir / f"_tmp_{work_id}"
    work_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = videos_dir / f"{work_id}.mp4"
    vtt_path = videos_dir / f"{work_id}.vtt"
    jpg_path = videos_dir / f"{work_id}.jpg"
    credits_path = videos_dir / f"{work_id}.credits.json"
    scene_photos = {}
    graph_assets = {}
    used_photos = []
    magnet = magnet_sprite(magnet_photo) if magnet_photo else None

    narrate = narration_available()
    if not narrate:
        logger.warning("Narration unavailable. Configure both Piper voices or install espeak-ng.")

    try:
        segments, cues, clock = [], [], 0.0
        total = len(scenes)
        for i, scene in enumerate(scenes, start=1):
            text = scene["text"]
            label = scene["label"]
            if label in ("Evaporation", "Condensation", "Precipitation"):
                phases = [label]
            else:
                phases = water_phases(text) or water_phases(label)
            step = upload_step(text)
            plant_scene = photosynthesis and label in (
                "Photosynthesis", "Sunlight", "Water", "Air", "Chlorophyll", "Making glucose", "Quick recap"
            )
            stage_photo = butterfly_stage_photo(label) if butterfly else None
            quick_check = label == "Quick check"
            kite_scene = kite and label in KITE_LABELS
            teaching_scene = teaching_draw is not None and label in teaching_labels
            plan = None
            lesson_scene = None
            if not (teaching_scene or kite_scene or quick_check or phases or step or plant_scene or magnet is not None or stage_photo):
                lesson_scene = LessonScene.plan(label, text, source_by_heading.get(label, ""))
                plan = lesson_scene.visual
            animated = not quick_check and bool(teaching_scene or kite_scene or stage_photo or magnet is not None or plant_scene or step or phases or (plan and plan["layout"] != "static"))

            scene_photo = stage_photo or photo
            cutout = None
            footage = None
            footage_frames = []
            graph_photos = {}
            stage_assets = {}
            if plan:
                query = plan.get("photo_query", "")
                physical_motion = uses_physical_motion(plan)
                photo_key = (query, physical_motion)
                if query and (physical_motion or plan["layout"] == "static") and photo_key not in scene_photos:
                    scene_photos[photo_key] = find_scene_photo(query, source_pdf=source_pdf, isolated=physical_motion)
                scene_photo = None
                if physical_motion:
                    scene_photo = scene_photos.get(photo_key)
                    plan["title"] = label if not re.fullmatch(r"Step \d+", label) else plan["labels"][0]
                    cutout = isolate_photo_subject(scene_photo) if scene_photo else None
                    if cutout is None:
                        scene_photo = None
                elif plan["layout"] == "static":
                    scene_photo = scene_photos.get(photo_key)
                elif plan["layout"] == "motion_graph":
                    # A PDF page can name several objects beside one photo. Avoid
                    # assigning that same photo to multiple graph nodes.
                    embedded_source = source_pdf if sum(bool(node.photo_query) for node in plan["objects"]) == 1 else None
                    for object_index, node in enumerate(plan["objects"]):
                        if not node.photo_query:
                            continue
                        key = (node.photo_query, node.shape, embedded_source)
                        if key not in graph_assets:
                            asset = find_scene_photo(node.photo_query, source_pdf=embedded_source, isolated=True)
                            foreground = isolate_photo_subject(asset) if asset else None
                            if foreground:
                                foreground.thumbnail((108, 65) if node.shape == "bar" else (61, 61))
                            graph_assets[key] = (asset, foreground)
                        asset, foreground = graph_assets[key]
                        if foreground:
                            graph_photos[object_index] = (foreground, asset.credit)
                            if all(asset is not previous for previous in used_photos):
                                used_photos.append(asset)
                if (plan["layout"] != "static" and plan["layout"] != "motion_graph"
                        and cutout is None and plan.get("footage_query")):
                    footage, footage_frames = _prepare_scene_footage(plan["footage_query"], work_dir / f"clip_{i}")
                    if footage:
                        scene_photo = footage
                if not footage and plan["layout"] in ("sequence", "cycle"):
                    seen_sources = set()
                    for stage_index, stage_query in enumerate(plan.get("stage_queries", [])):
                        if not stage_query:
                            continue
                        key = (stage_query, False, "stage")
                        if key not in scene_photos:
                            scene_photos[key] = find_scene_photo(stage_query, strict_title=True)
                        asset = scene_photos[key]
                        if asset and asset.source not in seen_sources:
                            seen_sources.add(asset.source)
                            stage_assets[stage_index] = asset
                            if all(asset is not previous for previous in used_photos):
                                used_photos.append(asset)

            audio_path = None
            action_start = None
            if narrate:
                audio_path = str(work_dir / f"narration_{i}.wav")
                action_parts = lesson_scene.action_parts() if lesson_scene else None
                if action_parts:
                    lead_path = str(work_dir / f"narration_{i}_lead.wav")
                    action_path = str(work_dir / f"narration_{i}_action.wav")
                    _narrate(action_parts[0], lead_path)
                    _narrate(action_parts[1], action_path)
                    _run_ffmpeg(["-i", lead_path, "-i", action_path, "-filter_complex",
                                 "[0:a][1:a]concat=n=2:v=0:a=1", audio_path])
                    action_start = _wav_duration(lead_path) / NARRATION_PLAYBACK_SPEED
                else:
                    _narrate(text, audio_path)
                duration = _wav_duration(audio_path) / NARRATION_PLAYBACK_SPEED + 0.7   # small pad so the voice isn't cut off
                if action_start is not None:
                    action_start /= duration
            else:
                duration = _silent_duration(text)

            if quick_check:
                duration += 2.5
                slide_path = str(work_dir / f"slide_{i}.png")
                _make_slide_image(i, chapter_name, text, slide_path, total=total, label=label)

            elif step:
                duration = max(duration + 1.5, 7.0 if step == "select" else 5.0)
                folder = work_dir / f"frames_{i}"
                folder.mkdir()
                count = math.ceil(duration * FPS)
                for frame in range(count):
                    draw_upload_step(step, frame / max(1, count - 1)).save(
                        folder / f"{frame:06d}.png", compress_level=1
                    )
                slide_path = str(folder / "%06d.png")
                if i == 1:
                    draw_upload_step(step, 0).resize(SLIDE_SIZE).save(jpg_path, quality=85)
            elif kite_scene or teaching_scene:
                def teaching_frame(progress):
                    if teaching_scene:
                        return teaching_draw(label, progress)
                    return draw_kite_scene(kite_photo, label, progress)

                folder = work_dir / f"frames_{i}"
                folder.mkdir()
                count = max(1, math.ceil(duration * FPS))
                for frame in range(count):
                    teaching_frame(frame / max(1, count - 1)).save(
                        folder / f"{frame:06d}.png", compress_level=1
                    )
                slide_path = str(folder / "%06d.png")
                if i == 1:
                    teaching_frame(0).resize(SLIDE_SIZE).save(jpg_path, quality=85)
            elif magnet is not None:
                folder = work_dir / f"frames_{i}"
                folder.mkdir()
                count = math.ceil(duration * FPS)
                for frame in range(count):
                    draw_magnets(magnet_photo, magnet, label, frame / max(1, count - 1)).save(
                        folder / f"{frame:06d}.png", compress_level=1
                    )
                slide_path = str(folder / "%06d.png")
                if i == 1:
                    draw_magnets(magnet_photo, magnet, label, 0).resize(SLIDE_SIZE).save(jpg_path, quality=85)
            elif plant_scene:
                scene_photo = plant_photo_scene(label, plant_photos or {})
                def plant_frame(progress):
                    assets = plant_photos or {}
                    if label == "Water":
                        if progress >= 0.69 and assets.get("leaf"):
                            return draw_plant_photo("Water in leaf", assets["leaf"], progress)
                        if progress >= 0.36 and assets.get("plant"):
                            return draw_plant_photo("Water in stem", assets["plant"], progress)
                    if scene_photo:
                        sun = assets.get("sun") if label in ("Sunlight", "Quick recap") else None
                        return draw_plant_photo(label, scene_photo, progress, sun=sun)
                    return draw_photosynthesis(label, progress)
                folder = work_dir / f"frames_{i}"
                folder.mkdir()
                count = math.ceil(duration * FPS)
                for frame in range(count):
                    plant_frame(frame / max(1, count - 1)).save(
                        folder / f"{frame:06d}.png", compress_level=1
                    )
                slide_path = str(folder / "%06d.png")
                if i == 1:
                    plant_frame(0).resize(SLIDE_SIZE).save(jpg_path, quality=85)
            elif phases:
                slide_path = write_water_frames(work_dir / f"frames_{i}", phases, duration, FPS)
                if i == 1:
                    draw_water_cycle(phases[0], 0).resize(SLIDE_SIZE).save(jpg_path, quality=85)
            elif plan or scene_photo:
                if scene_photo and all(asset is not scene_photo for asset in used_photos):
                    used_photos.append(scene_photo)

                def visual_frame(progress):
                    if stage_photo:
                        return draw_butterfly_stage(stage_photo, label, progress)
                    if lesson_scene:
                        progress = lesson_scene.visual_progress(progress, action_start)
                    if footage:
                        from .lesson_photos import LessonPhoto

                        motion_duration = duration * (1 - (action_start or 0))
                        frame_index = min(len(footage_frames) - 1, int(progress * motion_duration * FPS))
                        return draw_photo_scene(LessonPhoto(footage_frames[frame_index], footage.credit), label, plan, progress)
                    if plan and plan["layout"] == "motion_graph":
                        return draw_motion_graph(plan["objects"], progress, graph_photos)
                    if stage_assets:
                        return draw_photo_stages(plan, stage_assets, progress)
                    if uses_physical_motion(plan):
                        return draw_physical_scene(plan, progress, cutout, scene_photo.credit if scene_photo else "")
                    if plan and plan["layout"] != "static":
                        return draw_diagram(plan, progress)
                    if scene_photo:
                        return draw_photo_scene(scene_photo, scene["label"], plan or {"layout": "static"}, progress)
                    return draw_diagram(plan, progress)
                if animated:
                    folder = work_dir / f"frames_{i}"
                    folder.mkdir()
                    count = max(1, math.ceil(duration * FPS))
                    for frame in range(count):
                        visual_frame(frame / max(1, count - 1)).save(
                            folder / f"{frame:06d}.png", compress_level=1
                        )
                    slide_path = str(folder / "%06d.png")
                else:
                    slide_path = str(work_dir / f"slide_{i}.png")
                    visual_frame(0).resize(SLIDE_SIZE).save(slide_path)
                if i == 1:
                    visual_frame(0).resize(SLIDE_SIZE).save(jpg_path, quality=85)
            else:
                slide_path = str(work_dir / f"slide_{i}.png")
                _make_slide_image(i, chapter_name, text, slide_path, total=total, label=scene["label"])
                if i == 1:
                    from PIL import Image
                    with Image.open(slide_path) as slide:
                        slide.convert("RGB").save(jpg_path, quality=85)

            seg_path = str(work_dir / f"seg_{i}.mkv")
            _encode_segment(slide_path, audio_path, duration, seg_path, animated=animated)
            segments.append(Path(seg_path).name)
            cues.append((clock, clock + duration, text))
            clock += duration
            # The segment now owns these frames and samples. Bound scratch
            # space to one scene even when the chapter has many sections.
            for suffix in ("", "_lead", "_action"):
                (work_dir / f"narration_{i}{suffix}.wav").unlink(missing_ok=True)
            slide = Path(slide_path)
            if slide.parent == work_dir:
                slide.unlink(missing_ok=True)
            elif slide.parent.parent == work_dir and slide.parent.name == f"frames_{i}":
                shutil.rmtree(slide.parent, ignore_errors=True)
            clip_folder = work_dir / f"clip_{i}"
            if clip_folder.is_dir():
                shutil.rmtree(clip_folder, ignore_errors=True)

        list_file = work_dir / "segments.txt"
        list_file.write_text("".join(f"file '{p}'\n" for p in segments), encoding="utf-8")
        _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(list_file), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                     "-movflags", "+faststart", str(mp4_path)])
        _write_vtt(vtt_path, cues)
        credited = list((plant_photos or {}).values())
        if magnet_photo:
            credited.append(magnet_photo)
        if kite_photo:
            credited.append(kite_photo)
        for asset in used_photos:
            if all(existing.source != asset.source for existing in credited):
                credited.append(asset)
        if credited:
            credits = [{
                "credit": asset.credit,
                "source": asset.source,
                "license_url": asset.license_url,
                "changes": "Cropped or resized, annotated and animated for the lesson."
            } for asset in credited]
            credits_path.write_text(json.dumps(
                {**credits[0], "photos": credits}, ensure_ascii=False, indent=2
            ), encoding="utf-8")
        return f"videos/{mp4_path.name}"

    except VideoRenderingError:
        _cleanup_outputs(mp4_path, vtt_path, jpg_path, credits_path)
        raise
    except Exception as exc:
        logger.exception("Video rendering failed for chapter '%s'", chapter_name)
        _cleanup_outputs(mp4_path, vtt_path, jpg_path, credits_path)
        raise VideoRenderingError(f"Video rendering failed: {exc}") from exc
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)   # temp slides/audio/segments


def _cleanup_outputs(*paths: Path) -> None:
    for p in paths:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
