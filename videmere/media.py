"""ffmpeg: finding it, inspecting videos and building encode commands."""
from __future__ import annotations

import re
import shutil
import statistics
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import text
from .jobs import WHATSAPP, Profile
from .system import CREATE_NO_WINDOW, base_dir

REQUIRED_ENCODERS = ("libsvtav1", "libopus", "libx264")

# Small format (AV1). Values were chosen by VMAF on a real screen recording and a phone video.
# Screen: ~44% smaller than HandBrake x264 RF30 at 720p, with higher quality.
# Camera: keeping 1080p beat downscaling to 720p at the same size; CRF 40 matches the VMAF of
# HandBrake "Fast 1080p30" at a third of the size. Preset 9 on screen recordings is twice as
# fast as 6 with no measurable loss.
SCREEN_MAX_SHORT_SIDE = 720
CAMERA_MAX_SHORT_SIDE = 1080
MAX_FPS = 60
SCREEN_PRESET = 9
CAMERA_PRESET = 8
SCREEN_CRF = 48
CAMERA_CRF = 40
AUDIO_BITRATE = "48k"

# WhatsApp format (H.264). WhatsApp sends at most 720p, so anything above only adds size.
WHATSAPP_MAX_SHORT_SIDE = 720
WHATSAPP_MAX_FPS = 30
WHATSAPP_SCREEN_CRF = 26
WHATSAPP_CAMERA_CRF = 23
WHATSAPP_AUDIO_BITRATE = "128k"
WHATSAPP_VIDEO_LIMIT = 64 * 1024 * 1024  # larger files must be sent as a document

# Median frame-to-frame luma difference below this means a screen recording.
# Measured: screen recordings ~0.0, camera and game footage 2+.
SCREEN_YDIF_THRESHOLD = 0.5


@dataclass
class MediaInfo:
    duration: float | None
    has_video: bool
    has_audio: bool
    video_codec: str | None = None
    audio_codec: str | None = None


def find_ffmpeg() -> str | None:
    for candidate in (base_dir() / "ffmpeg" / "ffmpeg.exe", base_dir() / "ffmpeg.exe",
                      Path(sys.executable).parent / "ffmpeg.exe"):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ffmpeg")


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          creationflags=CREATE_NO_WINDOW)


def check_ffmpeg(ffmpeg: str | None) -> str | None:
    """Returns a message for the user if ffmpeg is missing or unusable."""
    if not ffmpeg:
        return text.FFMPEG_NOT_FOUND
    try:
        encoders = run([ffmpeg, "-hide_banner", "-encoders"]).stdout
    except OSError as e:
        return text.FFMPEG_NOT_RUNNING.format(error=e)
    missing = [name for name in REQUIRED_ENCODERS if name not in encoders]
    return text.FFMPEG_MISSING_ENCODERS.format(names=", ".join(missing)) if missing else None


def probe(ffmpeg: str, src: Path) -> MediaInfo:
    err = run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(src)]).stderr
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", err)
    duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None
    streams = [line for line in err.splitlines() if re.match(r"\s*Stream #", line)]
    videos = [s for s in streams if ": Video:" in s and "(attached pic)" not in s]
    audios = [s for s in streams if ": Audio:" in s]

    def codec(lines: list[str], kind: str) -> str | None:
        m = re.search(rf": {kind}: (\w+)", lines[0]) if lines else None
        return m[1] if m else None

    return MediaInfo(duration, bool(videos), bool(audios), codec(videos, "Video"), codec(audios, "Audio"))


def is_screen_recording(ffmpeg: str, src: Path, duration: float | None) -> bool:
    """Samples a few short clips and checks how still the picture is."""
    if duration and duration > 30:
        samples = [(duration * f, 6) for f in (0.15, 0.5, 0.85)]
    else:
        samples = [(0.0, 20)]
    diffs: list[float] = []
    for start, length in samples:
        err = run([ffmpeg, "-hide_banner", "-nostdin", "-ss", f"{start:.2f}", "-t", str(length),
                   "-i", str(src), "-an", "-sn", "-vf",
                   "scale=320:-2,signalstats,metadata=print:key=lavfi.signalstats.YDIF",
                   "-f", "null", "-"]).stderr
        values = [float(v) for v in re.findall(r"YDIF=([\d.]+)", err)]
        diffs += values[1:]  # the first frame has no previous frame, so it is always 0
    return bool(diffs) and statistics.median(diffs) < SCREEN_YDIF_THRESHOLD


def scale_filter(max_short_side: int) -> str:
    # Limits the short side, so portrait phone videos shrink correctly too.
    side = max_short_side
    return f"scale=w='if(gte(iw,ih),-2,min({side},iw))':h='if(gte(iw,ih),min({side},ih),-2)'"


def encode_args(ffmpeg: str, src: Path, out: Path, screen: bool, has_audio: bool,
                profile: Profile) -> list[str]:
    args = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(src), "-map", "0:V:0", "-map_metadata", "0"]
    if profile is WHATSAPP:
        args += ["-vf", scale_filter(WHATSAPP_MAX_SHORT_SIDE), "-fpsmax", str(WHATSAPP_MAX_FPS),
                 "-c:v", "libx264", "-preset", "medium",
                 "-crf", str(WHATSAPP_SCREEN_CRF if screen else WHATSAPP_CAMERA_CRF),
                 "-pix_fmt", "yuv420p", "-profile:v", "high"]
        audio = ["-c:a", "aac", "-b:a", WHATSAPP_AUDIO_BITRATE]
    else:
        args += ["-vf", scale_filter(SCREEN_MAX_SHORT_SIDE if screen else CAMERA_MAX_SHORT_SIDE),
                 "-fpsmax", str(MAX_FPS),
                 "-c:v", "libsvtav1", "-preset", str(SCREEN_PRESET if screen else CAMERA_PRESET),
                 "-crf", str(SCREEN_CRF if screen else CAMERA_CRF),
                 "-pix_fmt", "yuv420p10le", "-svtav1-params", "tune=0:keyint=10s"]
        audio = ["-c:a", "libopus", "-b:a", AUDIO_BITRATE]
    if has_audio:
        args += ["-map", "0:a:0", *audio, "-ac", "2"]
    args += ["-movflags", "+faststart", "-progress", "pipe:1", "-nostats", "-f", "mp4", str(out)]
    return args


def is_whatsapp_ready(src: Path, info: MediaInfo) -> bool:
    """Whether the original can be sent on WhatsApp as a video without converting."""
    return (src.suffix.lower() in (".mp4", ".m4v") and info.video_codec == "h264"
            and info.audio_codec in (None, "aac"))
