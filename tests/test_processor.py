"""Cancelling and failures. A small Python script stands in for ffmpeg."""
import subprocess
import sys
import time

import pytest

from videmere import media
from videmere.jobs import Job, Note, Status
from videmere.processor import Cancelled, Event, Processor
from videmere.system import log_file
from conftest import touch

# Prints ffmpeg-style progress lines; runs 15 s unless killed, so a broken test fails instead of hanging.
FAKE_FFMPEG = [sys.executable, "-c", "import time\n"
               "for _ in range(300):\n print('out_time_us=1000000', flush=True)\n time.sleep(0.05)"]


def make_job(tmp_path) -> Job:
    return Job(src=touch(tmp_path / "a.mp4", 10), dst=tmp_path / "out" / "a.mp4", is_video=True)


def test_ctrl_c_kills_ffmpeg(tmp_path):
    procs: list[subprocess.Popen] = []

    def on_event(job, event, value):
        if event == Event.PROGRESS:
            procs.append(processor._proc)
            raise KeyboardInterrupt

    processor = Processor("ffmpeg", on_event)
    with pytest.raises(KeyboardInterrupt):
        processor._run_ffmpeg(FAKE_FFMPEG, make_job(tmp_path), duration=10.0)
    assert procs and procs[0].poll() is not None


def test_stop_right_before_ffmpeg_starts_still_stops_it(tmp_path):
    processor = Processor("ffmpeg", lambda *a: None)
    processor.cancel()
    started = time.monotonic()
    with pytest.raises(Cancelled):
        processor._run_ffmpeg(FAKE_FFMPEG, make_job(tmp_path), duration=10.0)
    assert time.monotonic() - started < 10


def test_ctrl_c_marks_the_job_and_removes_the_part_file(tmp_path, monkeypatch):
    job = make_job(tmp_path)
    part = job.dst.with_name(job.dst.name + ".part")

    def fake_encode(self, job, part):
        part.write_bytes(b"half")
        raise KeyboardInterrupt

    monkeypatch.setattr(Processor, "_encode", fake_encode)
    events = []
    processor = Processor("ffmpeg", lambda j, event, value: events.append((event, j.status)))
    with pytest.raises(KeyboardInterrupt):
        processor.process(job)
    assert (job.status, job.note) == (Status.CANCELLED, Note.STOPPED)
    assert not part.exists()
    assert events[-1] == (Event.FINISHED, Status.CANCELLED)


def test_progress_never_goes_back(tmp_path):
    script = "for t in (1, 5, 9, 6, 10): print(f'out_time_us={t * 1000000}', flush=True)"
    seen = []
    processor = Processor("ffmpeg", lambda j, event, value: seen.append(value))
    processor._run_ffmpeg([sys.executable, "-c", script], make_job(tmp_path), duration=10.0)
    assert seen == [0.1, 0.5, 0.9, 1.0]


def test_a_missing_source_fails_and_is_logged(tmp_path):
    job = make_job(tmp_path)
    job.src.unlink()
    Processor("ffmpeg", lambda *a: None).process(job)
    assert (job.status, job.note, job.src_size) == (Status.FAILED, Note.NOT_FOUND, 0)
    assert str(job.src) in log_file().read_text(encoding="utf-8")


def test_an_existing_output_is_skipped(tmp_path, monkeypatch):
    job = make_job(tmp_path)
    touch(job.dst, 4)
    monkeypatch.setattr(media, "profile_of", lambda ffmpeg, video: job.profile.key)
    Processor("ffmpeg", lambda *a: None).process(job)
    assert (job.status, job.note, job.dst_size) == (Status.SKIPPED, Note.ALREADY_DONE, 4)
