import errno
from pathlib import Path

from videmere import text
from videmere.jobs import Job, Note, Status
from videmere.processor import EncodeError, note_for

MB = 1024 ** 2


def job(status, src_size=1000, dst_size=0, note=None):
    return Job(src=Path("a.mp4"), dst=Path("b.mp4"), is_video=True, status=status,
               src_size=src_size, dst_size=dst_size, note=note)


def test_every_note_has_a_text():
    assert set(text.NOTES) == set(Note)


def test_status_column():
    assert text.status(job(Status.QUEUED)) == "Sırada"
    assert text.status(job(Status.RUNNING)) == "İnceleniyor"
    assert text.status(job(Status.RUNNING), 0.372) == "%37"
    assert text.status(job(Status.DONE, dst_size=260)) == "%74 küçüldü"
    assert text.status(job(Status.DONE, dst_size=1200)) == "Dönüştürüldü"
    assert text.status(job(Status.DONE, note=Note.TOO_BIG_FOR_WHATSAPP)).startswith("64 MB'tan büyük")
    assert text.status(job(Status.COPIED, note=Note.NOT_SMALLER)) == "Zaten küçük, olduğu gibi kopyalandı"
    assert text.status(job(Status.SKIPPED, note=Note.ALREADY_DONE)) == "Daha önce yapılmış"
    assert text.status(job(Status.FAILED, note=Note.UNREADABLE)) == "Dosya okunamadı"
    assert text.status(job(Status.CANCELLED)) == "Durduruldu"


def test_size_column():
    assert text.size(job(Status.QUEUED, src_size=0)) == ""
    assert text.size(job(Status.QUEUED, 2 * MB)) == "2,0 MB"
    assert text.size(job(Status.DONE, 2 * MB, MB)) == "2,0 MB → 1,0 MB"


def test_summary():
    videos = [job(Status.DONE, 2 * MB, MB), job(Status.SKIPPED), job(Status.FAILED)]
    assert text.summary(videos, "; ayrıntı") == ("Bitti: 1 video, 2,0 MB → 1,0 MB. "
                                                 "1 video daha önce yapılmıştı, atlandı. "
                                                 "1 video işlenemedi; ayrıntı.")
    assert text.summary([job(Status.CANCELLED)]) == "Durduruldu."


def test_numbers_use_turkish_style():
    assert text.human_size(512) == "512 B"
    assert text.human_size(2.5 * MB) == "2,5 MB"
    assert text.human_size(3 * 1024 ** 3) == "3,0 GB"
    assert text.remaining(30) == "1 dakikadan az kaldı"
    assert text.remaining(125 * 60) == "yaklaşık 2 sa 5 dk kaldı"


def test_errors_become_plain_notes():
    assert note_for(EncodeError(Note.ENCODE_FAILED, "ffmpeg output")) == Note.ENCODE_FAILED
    assert note_for(FileNotFoundError(2, "x")) == Note.NOT_FOUND
    assert note_for(PermissionError(13, "x")) == Note.NO_ACCESS
    assert note_for(OSError(errno.ENOSPC, "x")) == Note.DISK_FULL
    assert note_for(ValueError("internal")) == Note.UNEXPECTED
