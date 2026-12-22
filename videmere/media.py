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
from .jobs import QUALITY, SMALLEST, WHATSAPP, Profile
from .system import CREATE_NO_WINDOW, base_dir

REQUIRED_ENCODERS = ("libsvtav1", "libopus", "libx264")

# Each format has settings for still pictures (screen shares, slides, lessons) and for moving ones
# (camera, phone, games, films). A game recording is a screen recording, but it moves like camera
# footage and needs the same settings.


@dataclass(frozen=True)
class Encoding:
    codec: str  # "av1" or "h264"
    max_short_side: int
    max_fps: int
    crf: int
    preset: str
    audio_bitrate: str


# Quality: chosen by VMAF on a real screen recording and a phone video. Still: ~44% smaller than
# HandBrake x264 RF30 at 720p, with higher quality. Moving: keeping 1080p beat downscaling to 720p at
# the same size; CRF 40 matches the VMAF of HandBrake "Fast 1080p30" at a third of the size. Preset 9
# on still pictures is twice as fast as 6 with no measurable loss.
# Smallest: measured on games, phone, WhatsApp, webcam lessons, meetings and slides (30 s clips).
# Moving: halving the frame rate costs less than downscaling; 720p was blurrier (VMAF -8 to -12) for
# little gain. 1080p at 30 fps, CRF 46 is 45-65% of Quality's video at VMAF -1.5 to -3.5 (-7 on a
# very dark game). Still: the picture is already tiny, CRF 56 trims it by a quarter at VMAF -1 to
# -2.5; most of the file is audio, and Opus at 32k still carries speech cleanly.
# WhatsApp: it sends at most 720p, so anything above only adds size.
ENCODINGS = {
    (QUALITY, True): Encoding("av1", 720, 60, 48, "9", "48k"),
    (QUALITY, False): Encoding("av1", 1080, 60, 40, "8", "48k"),
    (SMALLEST, True): Encoding("av1", 720, 30, 56, "9", "32k"),
    (SMALLEST, False): Encoding("av1", 1080, 30, 46, "8", "32k"),
    (WHATSAPP, True): Encoding("h264", 720, 30, 26, "medium", "128k"),
    (WHATSAPP, False): Encoding("h264", 720, 30, 23, "medium", "128k"),
}
WHATSAPP_VIDEO_LIMIT = 64 * 1024 * 1024  # larger files must be sent as a document

# Frames are compared at a fixed rate: at the source rate a 60 fps game changes little from one frame
# to the next and looked still. Median luma difference at 10 fps below this means a still picture.
# Measured: slides and screen shares under 0.1, meetings with small webcams 0.3-0.4, games 1.0-1.5,
# webcam lessons and videos playing on screen 2-4.
STILL_SAMPLE_FPS = 10
STILL_YDIF_THRESHOLD = 0.7
# The video track's handler name records the format, so a video made in another format is made again.
TAG = "videmere "


@dataclass
class MediaInfo:
    duration: float | None
    has_video: bool
    audio_tracks: int
    video_codec: str | None = None
    audio_codec: str | None = None
    width: int = 0
    height: int = 0
    fps: float = 0.0

    @property
    def has_audio(self) -> bool:
        return self.audio_tracks > 0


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

    info = MediaInfo(duration, bool(videos), len(audios), codec(videos, "Video"), codec(audios, "Audio"))
    if videos:
        size = re.search(r", (\d{2,5})x(\d{2,5})", videos[0])
        fps = re.search(r", ([\d.]+) fps", videos[0]) or re.search(r", ([\d.]+) tbr", videos[0])
        if size:
            info.width, info.height = int(size[1]), int(size[2])
        if fps:
            info.fps = float(fps[1])
    return info


def is_still(ffmpeg: str, src: Path, duration: float | None) -> bool:
    """Samples a few short clips and checks how still the picture is."""
    if duration and duration > 30:
        samples = [(duration * f, 6) for f in (0.15, 0.5, 0.85)]
    else:
        samples = [(0.0, 20)]
    diffs: list[float] = []
    for start, length in samples:
        err = run([ffmpeg, "-hide_banner", "-nostdin", "-ss", f"{start:.2f}", "-t", str(length),
                   "-i", str(src), "-an", "-sn", "-vf",
                   f"fps={STILL_SAMPLE_FPS},scale=320:-2,signalstats,"
                   "metadata=print:key=lavfi.signalstats.YDIF",
                   "-f", "null", "-"]).stderr
        values = [float(v) for v in re.findall(r"YDIF=([\d.]+)", err)]
        diffs += values[1:]  # the first frame has no previous frame, so it is always 0
    return bool(diffs) and statistics.median(diffs) < STILL_YDIF_THRESHOLD


def profile_of(ffmpeg: str, video: Path) -> str | None:
    """The format a video was made in, or None if Videmere did not make it."""
    err = run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(video)]).stderr
    m = re.search(rf"handler_name\s*: {TAG}(\w+)", err)
    return m[1] if m else None


def scale_filter(max_short_side: int) -> str:
    # Limits the short side, so portrait phone videos shrink correctly too.
    side = max_short_side
    return f"scale=w='if(gte(iw,ih),-2,min({side},iw))':h='if(gte(iw,ih),min({side},ih),-2)'"


def encode_cost(info: MediaInfo, still: bool, profile: Profile) -> float:
    """Megapixels the encoder has to make. Encoding time follows it closely: measured 4-7 ms per
    megapixel for every kind of video, while seconds of video per minute differ tenfold."""
    enc = ENCODINGS[profile, still]
    short, long = sorted((info.width, info.height))
    if not short or not info.duration:
        return 0.0
    shrink = min(1.0, enc.max_short_side / short)
    fps = min(info.fps or enc.max_fps, enc.max_fps)
    return info.duration * fps * short * shrink * long * shrink / 1e6


def encode_args(ffmpeg: str, src: Path, out: Path, still: bool, audio_tracks: int,
                profile: Profile) -> list[str]:
    enc = ENCODINGS[profile, still]
    args = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(src), "-map", "0:V:0", "-map_metadata", "0",
            "-vf", scale_filter(enc.max_short_side), "-fpsmax", str(enc.max_fps)]
    if enc.codec == "h264":
        args += ["-c:v", "libx264", "-preset", enc.preset, "-crf", str(enc.crf),
                 "-pix_fmt", "yuv420p", "-profile:v", "high"]
        audio = ["-c:a", "aac", "-b:a", enc.audio_bitrate]
    else:
        args += ["-c:v", "libsvtav1", "-preset", enc.preset, "-crf", str(enc.crf),
                 "-pix_fmt", "yuv420p10le", "-svtav1-params", "tune=0:keyint=10s"]
        audio = ["-c:a", "libopus", "-b:a", enc.audio_bitrate]
    args += ["-metadata:s:v:0", f"handler_name={TAG}{profile.key}"]
    if audio_tracks == 1:
        args += ["-map", "0:a:0", *audio, "-ac", "2"]
    elif audio_tracks > 1:
        # Recorders such as OBS can put the microphone on its own track; mixing keeps every voice.
        # The limiter stops loud moments of the summed tracks from clipping.
        inputs = "".join(f"[0:a:{i}]" for i in range(audio_tracks))
        args += ["-filter_complex", f"{inputs}amix=inputs={audio_tracks}:duration=longest:normalize=0,"
                 "alimiter=limit=0.97[mix]", "-map", "[mix]", *audio, "-ac", "2"]
    args += ["-movflags", "+faststart", "-progress", "pipe:1", "-nostats", "-f", "mp4", str(out)]
    return args


def is_whatsapp_ready(src: Path, info: MediaInfo) -> bool:
    """Whether the original can be sent on WhatsApp as a video without converting."""
    return (src.suffix.lower() in (".mp4", ".m4v") and info.video_codec == "h264"
            and info.audio_codec in (None, "aac"))
