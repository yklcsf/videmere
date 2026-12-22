"""Output formats, jobs and the plan of which file goes where."""
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

VIDEO_EXTENSIONS = {
    ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv",
    ".ts", ".mts", ".m2ts", ".3gp", ".mpg", ".mpeg",
}
IGNORED_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
PART_SUFFIX = ".part"


# Every format writes to the same place: 'D:\\Videos' gives 'D:\\Videos (videmere)'.
OUTPUT_NAME = "videmere"


@dataclass(frozen=True)
class Profile:
    key: str


QUALITY = Profile("quality")
SMALLEST = Profile("smallest")
WHATSAPP = Profile("whatsapp")
PROFILES = {p.key: p for p in (QUALITY, SMALLEST, WHATSAPP)}


class Status(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    COPIED = "copied"
    SKIPPED = "skipped"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Note(StrEnum):
    ALREADY_DONE = "already_done"
    NO_PICTURE = "no_picture"
    NOT_SMALLER = "not_smaller"
    TOO_BIG_FOR_WHATSAPP = "too_big_for_whatsapp"
    STOPPED = "stopped"
    UNREADABLE = "unreadable"
    ENCODE_FAILED = "encode_failed"
    TRUNCATED = "truncated"
    NOT_FOUND = "not_found"
    NO_ACCESS = "no_access"
    DISK_FULL = "disk_full"
    UNEXPECTED = "unexpected"


@dataclass
class Job:
    src: Path
    dst: Path
    is_video: bool
    profile: Profile = QUALITY
    label: str = ""
    status: Status = Status.QUEUED
    note: Note | None = None
    src_size: int = 0
    dst_size: int = 0
    still: bool | None = None
    # Megapixels to encode, for the time estimate; None until the video has been looked at.
    cost: float | None = None

    @property
    def key(self) -> str:
        return f"{self.profile.key}|{os.path.normcase(self.src)}"


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def is_output_folder(path: Path) -> bool:
    return path.name == OUTPUT_NAME or path.name.endswith(f" ({OUTPUT_NAME})")


def output_root(folder: Path) -> Path:
    """A drive root gets a subfolder instead of a sibling."""
    if folder.parent == folder:
        return folder / OUTPUT_NAME
    return folder.parent / f"{folder.name} ({OUTPUT_NAME})"


def plan(paths: list[str | Path], seen: set[str] | None = None,
         profile: Profile = QUALITY) -> tuple[list[Job], list[Path]]:
    """Returns the jobs for the given files and folders, and their output roots.

    Pass the same `seen` set between calls to skip sources that are already planned.
    """
    seen = set() if seen is None else seen
    taken: set[str] = set()
    jobs: list[Job] = []
    roots: list[Path] = []

    def add(src: Path, dst: Path, label: str) -> None:
        job = Job(src=src, dst=dst, is_video=is_video(src), profile=profile, label=label)
        if job.key in seen:
            return
        seen.add(job.key)
        if job.is_video:
            job.dst = dst.with_suffix(".mp4")
            # With 'a.mkv' and 'a.mp4' side by side, the real mp4 keeps the name.
            clash = src.suffix.lower() != ".mp4" and src.with_suffix(".mp4").exists()
            if clash or os.path.normcase(job.dst) in taken:
                job.dst = dst.with_name(f"{src.stem}_{src.suffix[1:].lower()}.mp4")
        taken.add(os.path.normcase(job.dst))
        jobs.append(job)

    for raw in paths:
        path = Path(os.path.abspath(raw))
        if path.is_dir():
            if is_output_folder(path):
                continue
            root = output_root(path)
            roots.append(root)
            for dirpath, dirnames, filenames in os.walk(path):
                folder = Path(dirpath)
                dirnames[:] = sorted(n for n in dirnames if not is_output_folder(folder / n))
                for name in sorted(filenames, key=str.lower):
                    if name.lower() in IGNORED_FILES or name.endswith(PART_SUFFIX):
                        continue
                    src = folder / name
                    rel = src.relative_to(path)
                    add(src, root / rel, str(Path(path.name) / rel))
        elif path.is_file() and is_video(path) and not is_output_folder(path.parent):
            root = path.parent / OUTPUT_NAME
            if root not in roots:
                roots.append(root)
            add(path, root / path.name, path.name)
    return jobs, roots
