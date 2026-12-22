"""The main window."""
from __future__ import annotations

import ctypes
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from . import APP_NAME, __version__, instance, media, system, text, update
from .dropzone import DropZone
from .jobs import PROFILES, QUALITY, SMALLEST, VIDEO_EXTENSIONS, WHATSAPP, Job, Note, Profile, Status, plan
from .processor import Event, Processor, inspect
from .theme import (AMBER, FONT, GREEN, LINK, MUTED, RED, SLATE, WORDMARK_FALLBACK, WORDMARK_FILE,
                    WORDMARK_FONT, WORDMARK_SIZE)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    TkinterDnD = None

FORMATS = (
    (QUALITY, "Kalite", "AV1",
     "Görüntü neredeyse hiç değişmez, dosya yine çok küçülür. WhatsApp ve bazı eski cihazlar açamaz."),
    (SMALLEST, "Boyut", "AV1",
     "Dosya en çok küçülür, görüntü biraz yumuşar. WhatsApp ve bazı eski cihazlar açamaz."),
    (WHATSAPP, "Uyumluluk", "H.264",
     "WhatsApp dahil her telefonda ve bilgisayarda oynar. Görüntü 720p'ye iner."),
)
SENDTO_LABEL = "Sağ tık › Gönder menüsüne ekle"
DESKTOP_LABEL = "Masaüstüne kısayol koy"
LOG_LABEL = "Hata kaydını aç"
POLL_MS = 100

BATCH_OVER = "batch_over"
UPDATE_FOUND = "update_found"
HANDED_OVER = "handed_over"


def row_tag(job: Job) -> str:
    """Treeview tag, which sets the row color."""
    match job.status:
        case Status.RUNNING:
            return "active"
        case Status.DONE:
            return "warning" if job.note else "done"
        case Status.FAILED:
            return "failed"
    return "muted"


class App:
    def __init__(self, root: tk.Misc, ffmpeg: str | None, ffmpeg_problem: str | None = None):
        self.root = root
        self.ffmpeg = ffmpeg
        self.ffmpeg_problem = ffmpeg_problem
        self.settings = system.load_settings()
        self.events: queue.Queue = queue.Queue()
        self.pending: deque[Job] = deque()
        self.lock = threading.Lock()
        self.seen: set[str] = set()
        self.processor: Processor | None = None
        self.worker: threading.Thread | None = None
        self.batch: list[Job] = []
        self.rows: dict[int, str] = {}  # id(job) -> row
        # row -> job; also keeps old jobs alive, so their id() is never reused.
        self.row_jobs: dict[str, Job] = {}
        self.output_roots: list[Path] = []
        self.started_at = 0.0
        self.current: Job | None = None
        self.current_fraction = 0.0
        self.list_open = False
        self.inspector: threading.Thread | None = None
        # still? -> [seconds, megapixels] of finished encodes, for the time estimate
        self.speeds: dict[bool, list[float]] = {}

        root.title(APP_NAME)
        root.geometry("760x560")
        root.minsize(600, 440)
        self._build()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(POLL_MS, self._poll)
        threading.Thread(target=lambda: self.events.put((None, UPDATE_FOUND, update.check())),
                         daemon=True).start()

    def _build(self) -> None:
        style = ttk.Style(self.root)
        bg = style.lookup("TFrame", "background") or "SystemButtonFace"
        style.configure("Title.TLabel", font=(wordmark_family(self.root), WORDMARK_SIZE), foreground=SLATE)
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Format.TRadiobutton", font=(FONT, 10))
        style.configure("Codec.TLabel", font=(FONT, 8), foreground=MUTED)
        style.configure("Treeview", rowheight=28, font=(FONT, 9))
        style.configure("Treeview.Heading", font=(FONT, 9))

        outer = ttk.Frame(self.root, padding=(20, 14, 20, 16))
        outer.pack(fill="both", expand=True)
        self._build_header(outer, bg)
        self._build_formats(outer)
        self.zone = DropZone(outer, bg, TkinterDnD is not None, self._pick_folder, self._pick_files)
        self.zone.pack(fill="both", expand=True)
        self._build_footer(outer)
        self._build_table(outer)

        if TkinterDnD:
            for widget in (self.root, self.zone, self.tree):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)
                widget.dnd_bind("<<DropEnter>>", lambda e: self._highlight(True))
                widget.dnd_bind("<<DropLeave>>", lambda e: self._highlight(False))

    def _build_header(self, parent: ttk.Frame, bg: str) -> None:
        header = ttk.Frame(parent)
        header.pack(fill="x")
        ttk.Label(header, text=APP_NAME.lower(), style="Title.TLabel").pack(side="left")
        ttk.Menubutton(header, text="Ayarlar", menu=self._build_menu()).pack(side="right")
        self.update_link = tk.Label(header, fg=LINK, bg=bg, cursor="hand2", font=(FONT, 9, "underline"))

    def _build_menu(self) -> tk.Menu:
        self.menu = tk.Menu(self.root, tearoff=False, postcommand=self._refresh_menu)
        self.sendto_var = tk.BooleanVar()
        self.desktop_var = tk.BooleanVar()
        for label, csidl, var in ((SENDTO_LABEL, system.CSIDL_SENDTO, self.sendto_var),
                                  (DESKTOP_LABEL, system.CSIDL_DESKTOP, self.desktop_var)):
            self.menu.add_checkbutton(label=label, variable=var,
                                      command=lambda c=csidl, v=var: self._toggle_shortcut(c, v))
        self.menu.add_separator()
        self.menu.add_command(label=LOG_LABEL, command=lambda: os.startfile(system.log_file()))
        self.menu.add_separator()
        self.menu.add_command(label=f"{APP_NAME} {__version__}", state="disabled")
        self._sync_shortcuts()
        return self.menu

    def _build_formats(self, parent: ttk.Frame) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(10, 0))
        saved = PROFILES.get(self.settings.get("format", ""), QUALITY)
        self.format_var = tk.StringVar(value=saved.key)
        for profile, label, codec, _ in FORMATS:
            ttk.Radiobutton(row, text=label, value=profile.key, variable=self.format_var,
                            style="Format.TRadiobutton", command=self._on_format_change
                            ).pack(side="left")
            tag = ttk.Label(row, text=codec, style="Codec.TLabel")
            tag.pack(side="left", padx=(1, 18), pady=(2, 0))
            tag.bind("<Button-1>", lambda _e, key=profile.key: self._pick_format(key))
        self.format_hint = ttk.Label(parent, style="Muted.TLabel")
        self.format_hint.pack(fill="x", pady=(2, 12))
        wrap(self.format_hint)
        self._show_format_hint()

    def _build_footer(self, parent: ttk.Frame) -> None:
        self.footer = ttk.Frame(parent)
        self.status = ttk.Label(self.footer)
        self.status.pack(fill="x")
        wrap(self.status)
        self.progress = ttk.Progressbar(self.footer, maximum=1000)
        self.progress.pack(fill="x", pady=(6, 10))
        buttons = ttk.Frame(self.footer)
        buttons.pack(fill="x")
        self.stop_button = ttk.Button(buttons, text="Durdur", command=self._stop)
        self.open_button = ttk.Button(buttons, text="Çıktı klasörünü aç", command=self._open_output)

    def _build_table(self, parent: ttk.Frame) -> None:
        self.table = ttk.Frame(parent)
        self.tree = ttk.Treeview(self.table, columns=("name", "size", "status"), show="headings",
                                 selectmode="browse")
        for column, title in (("name", "Dosya"), ("size", "Boyut"), ("status", "Durum")):
            self.tree.heading(column, text=title, anchor="w")
        self.tree.column("name", width=300, stretch=True)
        self.tree.column("size", width=150, stretch=False)
        self.tree.column("status", width=220, stretch=False)
        for tag, color in (("muted", MUTED), ("active", SLATE), ("done", GREEN), ("warning", AMBER),
                           ("failed", RED)):
            self.tree.tag_configure(tag, foreground=color)
        scroll = ttk.Scrollbar(self.table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._on_double_click)

    def _open_list(self) -> None:
        if self.list_open:
            return
        self.list_open = True
        self.zone.pack_configure(fill="x", expand=False)
        self.zone.make_compact()
        self.footer.pack(side="bottom", fill="x", pady=(10, 0))
        self.table.pack(fill="both", expand=True, pady=(12, 0))

    def _highlight(self, on: bool) -> str:
        self.zone.set_active(on)
        return "copy"

    @property
    def profile(self) -> Profile:
        return PROFILES[self.format_var.get()]

    def _show_format_hint(self) -> None:
        self.format_hint.configure(text=next(hint for p, *_, hint in FORMATS if p is self.profile))

    def _pick_format(self, key: str) -> None:
        self.format_var.set(key)
        self._on_format_change()

    def _on_format_change(self) -> None:
        self._show_format_hint()
        self.settings["format"] = self.profile.key
        system.save_settings(self.settings)

    def _refresh_menu(self) -> None:
        self.menu.entryconfigure(LOG_LABEL, state="normal" if system.log_file().exists() else "disabled")

    def _sync_shortcuts(self) -> None:
        existing = []
        for csidl, var in ((system.CSIDL_SENDTO, self.sendto_var), (system.CSIDL_DESKTOP, self.desktop_var)):
            lnk = system.shortcut_path(csidl)
            var.set(bool(lnk and lnk.exists()))
            if var.get():
                existing.append(lnk)
        # If the program was moved, point the shortcuts at its new place.
        if existing and getattr(sys, "frozen", False):
            threading.Thread(target=lambda: [system.write_shortcut(p) for p in existing], daemon=True).start()

    def _toggle_shortcut(self, csidl: int, var: tk.BooleanVar) -> None:
        lnk = system.shortcut_path(csidl)
        if not lnk:
            var.set(False)
        elif var.get():
            if not system.write_shortcut(lnk):
                var.set(False)
                messagebox.showerror(APP_NAME, "Kısayol oluşturulamadı.")
        else:
            try:
                lnk.unlink(missing_ok=True)
            except OSError as e:
                var.set(True)
                messagebox.showerror(APP_NAME, f"Kısayol silinemedi.\n\n{e.strerror or e}")

    def _on_drop(self, event) -> str:
        self._highlight(False)
        self.add_paths(self.root.tk.splitlist(event.data))
        return event.action

    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Klasör seçin")
        if folder:
            self.add_paths([folder])

    def _pick_files(self) -> None:
        patterns = " ".join(f"*{ext}" for ext in sorted(VIDEO_EXTENSIONS))
        files = filedialog.askopenfilenames(title="Video seçin",
                                            filetypes=[("Videolar", patterns), ("Tüm dosyalar", "*.*")])
        if files:
            self.add_paths(list(files))

    def add_paths(self, paths: list[str]) -> None:
        if not self.ffmpeg:
            messagebox.showerror(APP_NAME, self.ffmpeg_problem or text.FFMPEG_NOT_FOUND)
            return
        jobs, roots = plan(paths, self.seen, self.profile)
        videos = [j for j in jobs if j.is_video]
        if not videos:
            # Without videos, other files are not copied either; forget them so they can come back.
            for job in jobs:
                self.seen.discard(job.key)
            listed = any(j.is_video for j in plan(paths, set(), self.profile)[0])
            self.zone.show_message("Bu videolar zaten listede." if listed
                                   else "Bıraktıklarınızın içinde video yok.")
            return
        self.output_roots += [r for r in roots if r not in self.output_roots]
        self.zone.clear_message()
        self._open_list()
        if not self._running():
            self.batch = []
            self.progress.configure(value=0)
        self.batch += jobs
        for job in videos:
            try:
                job.src_size = job.src.stat().st_size
            except OSError:
                pass
            row = self.tree.insert("", "end", tags=(row_tag(job),),
                                   values=(job.label, text.size(job), text.status(job)))
            self.rows[id(job)] = row
            self.row_jobs[row] = job
        with self.lock:
            self.pending.extend(jobs)
        self._start_worker()
        self._update_progress()

    def _running(self) -> bool:
        return bool(self.worker and self.worker.is_alive())

    def _start_worker(self) -> None:
        if not (self.inspector and self.inspector.is_alive()):
            self.inspector = threading.Thread(target=self._inspect_queue, daemon=True)
            self.inspector.start()
        if self._running():
            return
        self.processor = Processor(self.ffmpeg, lambda *event: self.events.put(event))
        self.worker = threading.Thread(target=self._work, args=(self.processor,), daemon=True)
        self.stop_button.pack(side="right")
        self.stop_button.configure(state="normal")
        self.worker.start()

    def _work(self, processor: Processor) -> None:
        system.keep_awake(True)
        try:
            while not processor.cancelled:
                with self.lock:
                    if not self.pending:
                        break
                    job = self.pending.popleft()
                processor.process(job)
        finally:
            system.keep_awake(False)
            self.events.put((None, BATCH_OVER, None))

    def _inspect_queue(self) -> None:
        """Looks at queued videos ahead of time, so the time left covers all of them."""
        while True:
            with self.lock:
                job = next((j for j in self.pending if j.is_video and j.cost is None), None)
            if job is None:
                return
            inspect(self.ffmpeg, job)

    def _stop(self) -> None:
        if self.processor:
            self.processor.cancel()
        with self.lock:
            leftover = list(self.pending)
            self.pending.clear()
        for job in leftover:
            job.status, job.note = Status.CANCELLED, Note.STOPPED
            self._update_row(job)
            self.seen.discard(job.key)
        self.stop_button.configure(state="disabled")
        self.status.configure(text="Durduruluyor…")

    def _poll(self) -> None:
        try:
            while True:
                try:
                    job, kind, value = self.events.get_nowait()
                except queue.Empty:
                    break
                try:
                    self._handle(job, kind, value)
                except Exception:  # one bad event must not freeze the window
                    system.write_log("window", traceback.format_exc())
        finally:
            self.root.after(POLL_MS, self._poll)

    def _handle(self, job: Job | None, kind: str, value) -> None:
        if kind == BATCH_OVER:
            self._finish_batch()
            return
        if kind == UPDATE_FOUND:
            if value:
                self._show_update(*value)
            return
        if kind == HANDED_OVER:
            self._come_forward()
            if value:
                self.add_paths(value)
            return
        if kind == Event.STARTED:
            self.current, self.current_fraction, self.started_at = job, 0.0, time.monotonic()
        elif kind == Event.PROGRESS:
            self.current_fraction = value
        elif kind == Event.FINISHED:
            if job is self.current:
                if job.status == Status.DONE and job.cost:
                    speed = self.speeds.setdefault(bool(job.still), [0.0, 0.0])
                    speed[0] += time.monotonic() - self.started_at
                    speed[1] += job.cost
                self.current, self.current_fraction = None, 0.0
            if job.status == Status.CANCELLED:
                self.seen.discard(job.key)
        if job.is_video:
            self._update_row(job)
        self._update_progress()

    def receive(self, paths: list[str]) -> None:
        """Paths from a second start of the program; called from another thread."""
        self.events.put((None, HANDED_OVER, paths))

    def _come_forward(self) -> None:
        self.root.deiconify()
        self.root.lift()
        # Windows keeps a background window from taking focus; a moment on top still shows it.
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def _show_update(self, version: str, url: str) -> None:
        if not url.startswith("https://github.com/"):
            return
        self.update_link.configure(text=f"Yeni sürüm çıktı: {version}")
        self.update_link.bind("<Button-1>", lambda e: os.startfile(url))
        self.update_link.pack(side="right", padx=(0, 14))

    def _update_row(self, job: Job) -> None:
        row = self.rows.get(id(job))
        if not row:
            return
        fraction = self.current_fraction if job is self.current else 0.0
        self.tree.item(row, values=(job.label, text.size(job), text.status(job, fraction)),
                       tags=(row_tag(job),))
        if job.status == Status.RUNNING:
            self.tree.see(row)

    def _update_progress(self) -> None:
        videos = [j for j in self.batch if j.is_video]
        if not videos or not (self._running() or self.pending):
            return
        done = sum(1 for j in videos if j.status not in (Status.QUEUED, Status.RUNNING))
        self.progress.configure(value=(done + self.current_fraction) / len(videos) * 1000)
        line = f"{min(done + 1, len(videos))}/{len(videos)} video"
        seconds = self._seconds_left(videos)
        if seconds is not None:
            line += f" · {text.remaining(seconds)}"
        self.status.configure(text=line)

    def _seconds_left(self, videos: list[Job]) -> float | None:
        """Time left, or None while there is not enough to go on.

        Encoding time follows the megapixels to make (media.encode_cost) far better than file size
        or length: a long lesson and a short game recording can take the same time.
        """
        queued = [j for j in videos if j.status == Status.QUEUED]
        if any(j.cost is None for j in queued):
            return None
        speeds = {still: seconds / cost for still, (seconds, cost) in self.speeds.items()}
        job, fraction = self.current, self.current_fraction
        elapsed = time.monotonic() - self.started_at
        if job and job.cost and fraction > 0.03:
            # The video being made is the freshest measure of this computer's speed.
            speeds[bool(job.still)] = elapsed / (fraction * job.cost)
        if not speeds:
            return None
        fallback = sum(speeds.values()) / len(speeds)
        left = sum(j.cost * speeds.get(bool(j.still), fallback) for j in queued)
        if job:
            if fraction > 0.03:
                left += elapsed / fraction * (1 - fraction)
            elif job.cost:
                left += job.cost * speeds.get(bool(job.still), fallback)
            else:
                return None
        return left

    def _finish_batch(self) -> None:
        if self._running():
            return
        if self.pending:  # added right before the worker stopped
            self._start_worker()
            return
        self.stop_button.pack_forget()
        videos = [j for j in self.batch if j.is_video]
        self.status.configure(text=text.summary(videos, "; nedenini görmek için satıra çift tıklayın"))
        if not any(j.status == Status.CANCELLED for j in videos):
            self.progress.configure(value=1000)
        if any(r.exists() for r in self.output_roots):
            self.open_button.pack(side="right", padx=(0, 8))
        self.root.bell()

    def _open_output(self) -> None:
        existing = [r for r in self.output_roots if r.exists()]
        if existing:
            os.startfile(existing[-1])

    def _on_double_click(self, event) -> None:
        job = self.row_jobs.get(self.tree.identify_row(event.y))
        if not job:
            return
        if job.status == Status.FAILED:
            messagebox.showerror("Video işlenemedi", f"{text.note(job)}.", detail=str(job.src))
        elif job.status in (Status.DONE, Status.COPIED, Status.SKIPPED) and job.dst.exists():
            subprocess.Popen(["explorer", "/select,", str(job.dst)])

    def _on_close(self) -> None:
        if self._running():
            question = "Bir video işleniyor. Kapatırsanız bu video kaydedilmez.\n\nYine de kapatılsın mı?"
            if not messagebox.askyesno(APP_NAME, question, icon="warning", default="no"):
                return
            self._stop()
            self.worker.join(timeout=5)
        self.root.destroy()


def wordmark_family(root: tk.Misc) -> str:
    return WORDMARK_FONT if WORDMARK_FONT in tkfont.families(root) else WORDMARK_FALLBACK


def wrap(label: ttk.Label) -> None:
    """Lets a label's text wrap to its width instead of being cut off."""
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(e.width, 100)))


def run(paths: list[str]) -> int:
    if system.WINDOWS:
        # This start was made by the user, so it may let the open window come to the front.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
        # Show our own icon in the taskbar instead of Python's.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
    if instance.hand_over(paths):
        return 0
    assets = system.base_dir() / "assets"
    system.load_font(assets / "fonts" / WORDMARK_FILE)
    root = TkinterDnD.Tk() if TkinterDnD else tk.Tk()
    icon = assets / "icon.ico"
    if icon.exists():
        root.iconbitmap(default=str(icon))

    ffmpeg = media.find_ffmpeg()
    problem = media.check_ffmpeg(ffmpeg)
    app = App(root, None if problem else ffmpeg, problem)
    # Two starts at the same moment: the one that lost the race hands over after all.
    if instance.listen(app.receive) is None and instance.hand_over(paths):
        root.destroy()
        return 0
    if problem:
        root.after(200, lambda: messagebox.showerror(APP_NAME, problem))
    elif paths:
        root.after(200, lambda: app.add_paths(paths))
    root.mainloop()
    return 0
