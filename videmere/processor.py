"""Runs jobs one at a time; can be cancelled from another thread."""
from __future__ import annotations

import errno
import os
import shutil
import subprocess
import tempfile
import threading
from enum import StrEnum
from pathlib import Path
from typing import Callable

from . import media
from .jobs import PART_SUFFIX, WHATSAPP, Job, Note, Status
from .system import BELOW_NORMAL_PRIORITY_CLASS, CREATE_NO_WINDOW, copy_times, write_log


class Event(StrEnum):
    STARTED = "started"
    PROGRESS = "progress"
    FINISHED = "finished"


EventHandler = Callable[[Job, Event, float], None]


class Cancelled(Exception):
    pass


class EncodeError(Exception):
    def __init__(self, note: Note, detail: str = ""):
        super().__init__(note)
        self.note = note
        self.detail = detail


def note_for(error: Exception) -> Note:
    if isinstance(error, EncodeError):
        return error.note
    if isinstance(error, FileNotFoundError):
        return Note.NOT_FOUND
    if isinstance(error, PermissionError):
        return Note.NO_ACCESS
    if isinstance(error, OSError) and (error.errno == errno.ENOSPC
                                       or getattr(error, "winerror", None) in (39, 112)):
        return Note.DISK_FULL
    return Note.UNEXPECTED


def existing_output(ffmpeg: str, job: Job) -> Path | None:
    if job.dst.exists():
        # All formats share the output folder; a video made in another format is made again.
        made_as = media.profile_of(ffmpeg, job.dst) if job.is_video else None
        return job.dst if made_as in (None, job.profile.key) else None
    # An original copied because encoding made it bigger keeps its own extension.
    same_ext = job.dst.with_suffix(job.src.suffix)
    return same_ext if job.is_video and same_ext.exists() else None


def inspect(ffmpeg: str, job: Job) -> None:
    """Works out how much encoding a queued video needs, so the time left can be estimated."""
    try:
        if existing_output(ffmpeg, job):
            job.cost = 0.0
            return
        info = media.probe(ffmpeg, job.src)
        if info.has_video:
            job.still = media.is_still(ffmpeg, job.src, info.duration)
        job.cost = media.encode_cost(info, bool(job.still), job.profile)
    except Exception:  # the estimate is a nicety; a file it cannot read fails properly later
        job.cost = 0.0


class Processor:
    def __init__(self, ffmpeg: str, on_event: EventHandler):
        self.ffmpeg = ffmpeg
        self.on_event = on_event
        self._proc: subprocess.Popen | None = None
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()
        proc = self._proc
        if proc and proc.poll() is None:
            proc.kill()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    def process(self, job: Job) -> None:
        part = job.dst.with_name(job.dst.name + PART_SUFFIX)
        try:
            job.src_size = job.src.stat().st_size
            existing = existing_output(self.ffmpeg, job)
            if existing:
                job.status, job.note = Status.SKIPPED, Note.ALREADY_DONE
                job.dst_size = existing.stat().st_size
                return
            if self.cancelled:
                raise Cancelled
            job.status = Status.RUNNING
            self.on_event(job, Event.STARTED, 0.0)
            job.dst.parent.mkdir(parents=True, exist_ok=True)
            if job.is_video:
                final = self._encode(job, part)
            else:
                shutil.copyfile(job.src, part)
                job.status, final = Status.COPIED, job.dst
            os.replace(part, final)
            # After the rename: Windows "file tunneling" would otherwise restore the old created time.
            copy_times(job.src, final)
            job.dst, job.dst_size = final, final.stat().st_size
            if job.is_video and job.profile is WHATSAPP and job.dst_size > media.WHATSAPP_VIDEO_LIMIT:
                job.note = Note.TOO_BIG_FOR_WHATSAPP
        except Cancelled:
            job.status, job.note = Status.CANCELLED, Note.STOPPED
        except KeyboardInterrupt:
            job.status, job.note = Status.CANCELLED, Note.STOPPED
            raise
        except Exception as e:  # one broken file must not stop the rest
            job.status, job.note = Status.FAILED, note_for(e)
            write_log(str(job.src), f"{e!r}\n{getattr(e, 'detail', '')}")
        finally:
            if part.exists():
                try:
                    part.unlink()
                except OSError:
                    pass
            self.on_event(job, Event.FINISHED, 1.0)

    def _encode(self, job: Job, part: Path) -> Path:
        info = media.probe(self.ffmpeg, job.src)
        if not info.has_video and not info.has_audio:
            raise EncodeError(Note.UNREADABLE)
        if not info.has_video:
            return self._copy_original(job, part, Note.NO_PICTURE)

        if job.still is None:
            job.still = media.is_still(self.ffmpeg, job.src, info.duration)
        still = job.still
        if job.cost is None:
            job.cost = media.encode_cost(info, still, job.profile)
        if self.cancelled:
            raise Cancelled
        args = media.encode_args(self.ffmpeg, job.src, part, still, info.audio_tracks, job.profile)
        self._run_ffmpeg(args, job, info.duration)

        out = media.probe(self.ffmpeg, part)
        if info.duration and (out.duration is None
                              or abs(out.duration - info.duration) > max(2.0, info.duration * 0.02)):
            raise EncodeError(Note.TRUNCATED, f"source {info.duration:.1f} s, output {out.duration} s")

        grew = part.stat().st_size >= job.src_size
        if grew and (job.profile is not WHATSAPP or media.is_whatsapp_ready(job.src, info)):
            part.unlink()
            return self._copy_original(job, part, Note.NOT_SMALLER)
        job.status = Status.DONE
        return job.dst

    @staticmethod
    def _copy_original(job: Job, part: Path, note: Note) -> Path:
        shutil.copyfile(job.src, part)
        job.status, job.note = Status.COPIED, note
        return job.dst.with_suffix(job.src.suffix)

    def _run_ffmpeg(self, args: list[str], job: Job, duration: float | None) -> None:
        with tempfile.TemporaryFile() as errfile:
            proc = self._proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=errfile, stdin=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS)
            try:
                # cancel() may have run just before _proc was set, when there was nothing to kill.
                if self.cancelled:
                    proc.kill()
                shown = 0.0
                for raw in proc.stdout:
                    key, _, value = raw.decode("ascii", "replace").strip().partition("=")
                    if key == "out_time_us" and duration and value.isdigit():
                        # ffmpeg can report a smaller time near the end; keep the bar from going back.
                        fraction = min(int(value) / 1e6 / duration, 1.0)
                        if fraction > shown:
                            shown = fraction
                            self.on_event(job, Event.PROGRESS, fraction)
                code = proc.wait()
            except BaseException:
                # ffmpeg runs in its own console and does not get Ctrl+C. Kill it and wait,
                # so the .part file is released and can be deleted.
                proc.kill()
                proc.wait()
                raise
            finally:
                self._proc = None
            if self.cancelled:
                raise Cancelled
            if code != 0:
                errfile.seek(0)
                tail = "\n".join(errfile.read().decode("utf-8", "replace").strip().splitlines()[-15:])
                raise EncodeError(Note.DISK_FULL if "No space left" in tail else Note.ENCODE_FAILED, tail)
