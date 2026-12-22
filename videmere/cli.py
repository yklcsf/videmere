"""Console mode: python -m videmere --console [--smallest | --whatsapp] <files or folders>"""
from __future__ import annotations

import sys

from . import media, text
from .jobs import QUALITY, SMALLEST, WHATSAPP, Job, Status, plan
from .processor import Event, Processor
from .system import keep_awake

USAGE = "Kullanım: --console [--smallest | --whatsapp] <dosya ya da klasör>..."
FLAGS = {"--smallest": SMALLEST, "--whatsapp": WHATSAPP}


def result_line(job: Job) -> str:
    if job.status == Status.DONE and not job.note:
        return text.size(job)
    if job.status == Status.FAILED:
        return f"HATA: {text.note(job)}"
    return text.status(job)


def main(args: list[str]) -> int:
    # Redirected output would otherwise use the ANSI code page, which has no "→".
    # The packaged app has no console, so both streams are None there.
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.reconfigure(encoding="utf-8")
    profile = next((FLAGS[a] for a in args if a in FLAGS), QUALITY)
    paths = [a for a in args if a not in FLAGS]
    if not paths:
        print(USAGE, file=sys.stderr)
        return 2
    ffmpeg = media.find_ffmpeg()
    problem = media.check_ffmpeg(ffmpeg)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    jobs, _ = plan(paths, profile=profile)
    videos = [j for j in jobs if j.is_video]
    if not videos:
        print("Verilen yerlerde video yok.", file=sys.stderr)
        return 1

    def on_event(job: Job, event: Event, value: float) -> None:
        if not job.is_video:
            return
        if event == Event.STARTED:
            print(job.label)
        elif event == Event.PROGRESS:
            print(f"\r  %{value * 100:.0f}", end="", flush=True)
        elif event == Event.FINISHED:
            if job.status == Status.SKIPPED:
                print(job.label)
            print(f"\r  {result_line(job)}".ljust(40))

    processor = Processor(ffmpeg, on_event)
    keep_awake(True)
    try:
        for job in jobs:
            processor.process(job)
    except KeyboardInterrupt:
        processor.cancel()
        print("\nDurduruldu.")
        return 130
    finally:
        keep_awake(False)

    print()
    print(text.summary(videos))
    return 1 if any(j.status == Status.FAILED for j in videos) else 0
