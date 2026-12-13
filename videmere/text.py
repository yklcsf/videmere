"""User-facing text shared by the window and the console."""
from __future__ import annotations

from .jobs import Job, Note, Status

NOTES = {
    Note.ALREADY_DONE: "Daha önce yapılmış",
    Note.NO_PICTURE: "Görüntü yok, olduğu gibi kopyalandı",
    Note.NOT_SMALLER: "Zaten küçük, olduğu gibi kopyalandı",
    Note.TOO_BIG_FOR_WHATSAPP: "64 MB'tan büyük, WhatsApp'ta belge olarak gönderin",
    Note.STOPPED: "Durduruldu",
    Note.UNREADABLE: "Dosya okunamadı",
    Note.ENCODE_FAILED: "Video işlenemedi",
    Note.TRUNCATED: "Video sonuna kadar okunamadı",
    Note.NOT_FOUND: "Dosya bulunamadı",
    Note.NO_ACCESS: "Dosyaya erişilemedi",
    Note.DISK_FULL: "Diskte yer kalmadı",
    Note.UNEXPECTED: "Beklenmeyen bir hata oluştu",
}

FFMPEG_NOT_FOUND = ("Video işleme bileşeni (ffmpeg) bulunamadı.\n\n"
                    "İndirdiğiniz zip dosyasının tamamını bir klasöre çıkarın ve programı o klasörden açın.")
FFMPEG_NOT_RUNNING = "Video işleme bileşeni (ffmpeg) çalıştırılamadı:\n{error}"
FFMPEG_MISSING_ENCODERS = "Bu ffmpeg sürümünde gerekli kodlayıcılar yok: {names}"


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            number = f"{n:.0f}" if unit in ("B", "KB") else f"{n:.1f}"
            return f"{number.replace('.', ',')} {unit}"
        n /= 1024
    return f"{n:.1f}".replace(".", ",") + " TB"


def remaining(seconds: float) -> str:
    if seconds < 60:
        return "1 dakikadan az kaldı"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"yaklaşık {minutes} dk kaldı"
    return f"yaklaşık {minutes // 60} sa {minutes % 60} dk kaldı"


def note(job: Job) -> str:
    return NOTES[job.note] if job.note else ""


def size(job: Job) -> str:
    if not job.src_size:
        return ""
    if job.status in (Status.DONE, Status.COPIED, Status.SKIPPED) and job.dst_size:
        return f"{human_size(job.src_size)} → {human_size(job.dst_size)}"
    return human_size(job.src_size)


def status(job: Job, fraction: float = 0.0) -> str:
    match job.status:
        case Status.QUEUED:
            return "Sırada"
        case Status.RUNNING:
            return f"%{fraction * 100:.0f}" if fraction > 0 else "İnceleniyor"
        case Status.DONE if job.note:
            return note(job)
        case Status.DONE if job.dst_size < job.src_size:
            return f"%{(1 - job.dst_size / job.src_size) * 100:.0f} küçüldü"
        case Status.DONE:
            return "Dönüştürüldü"
        case Status.COPIED:
            return note(job) or "Olduğu gibi kopyalandı"
        case Status.CANCELLED:
            return NOTES[Note.STOPPED]
    return note(job)


def summary(videos: list[Job], failed_hint: str = "") -> str:
    """The line shown when a batch is over."""
    done = [j for j in videos if j.status in (Status.DONE, Status.COPIED)]
    skipped = sum(1 for j in videos if j.status == Status.SKIPPED)
    failed = sum(1 for j in videos if j.status == Status.FAILED)
    parts = []
    if done:
        before, after = sum(j.src_size for j in done), sum(j.dst_size for j in done)
        parts.append(f"Bitti: {len(done)} video, {human_size(before)} → {human_size(after)}.")
    if skipped:
        parts.append(f"{skipped} video daha önce yapılmıştı, atlandı.")
    if failed:
        parts.append(f"{failed} video işlenemedi{failed_hint}.")
    if any(j.status == Status.CANCELLED for j in videos):
        parts.append("Durduruldu.")
    return " ".join(parts)
