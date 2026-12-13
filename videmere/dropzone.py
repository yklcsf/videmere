"""The drop area: tall while the window is empty, a slim strip once the list is open."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .theme import FONT, FONT_BOLD, MUTED, SLATE, ZONE_FILL, ZONE_FILL_ACTIVE, ZONE_LINE, ZONE_LINE_ACTIVE

TALL = 210
SHORT = 58
MESSAGE_MS = 5000


def rounded_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> int:
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kw)


class DropZone(tk.Canvas):
    def __init__(self, master: tk.Misc, bg: str, can_drop: bool,
                 on_folder: Callable[[], None], on_files: Callable[[], None]):
        super().__init__(master, bg=bg, highlightthickness=0, height=TALL)
        self.can_drop = can_drop
        self.active = False
        self.compact = False
        self.message = ""
        self._timer: str | None = None
        self.buttons = tk.Frame(self, bg=ZONE_FILL)
        ttk.Button(self.buttons, text="Klasör seç…", command=on_folder).pack(side="left", padx=(0, 6))
        ttk.Button(self.buttons, text="Video seç…", command=on_files).pack(side="left")
        self.bind("<Configure>", lambda e: self.draw())

    def set_active(self, on: bool) -> None:
        self.active = on
        self.draw()

    def make_compact(self) -> None:
        self.compact = True
        self.configure(height=SHORT)
        self.draw()

    def show_message(self, message: str) -> None:
        self.message = message
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(MESSAGE_MS, self.clear_message)
        self.draw()

    def clear_message(self) -> None:
        if self._timer:
            self.after_cancel(self._timer)
        self.message, self._timer = "", None
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50:
            return
        fill = ZONE_FILL_ACTIVE if self.active else ZONE_FILL
        # Windows draws dashed outlines cleanly only at 1 px.
        rounded_rect(self, 1, 1, w - 2, h - 2, 12, fill=fill,
                     outline=ZONE_LINE_ACTIVE if self.active else ZONE_LINE,
                     width=2 if self.active else 1, dash="" if self.active else "-")
        self.buttons.configure(bg=fill)
        if self.compact:
            self._draw_strip(w, h)
        else:
            self._draw_tall(w, h)

    def _draw_strip(self, w: int, h: int) -> None:
        title = self.message or ("Başka video eklemek için buraya bırakın" if self.can_drop
                                 else "Başka video eklemek için seçin")
        self.create_text(20, h / 2, anchor="w", text=title, fill=SLATE, font=(FONT, 10),
                         width=max(w - 260, 100))
        self.create_window(w - 14, h / 2, anchor="e", window=self.buttons)

    def _draw_tall(self, w: int, h: int) -> None:
        title = ("Videoları ya da klasörleri buraya bırakın" if self.can_drop
                 else "Videoları ya da bir klasörü seçin")
        subtitle = self.message or "Yeni dosyalar ayrı bir klasöre kaydedilir, orijinaller değişmez."
        self.create_text(w / 2, h / 2 - 34, text=title, fill=SLATE, font=(FONT_BOLD, 13))
        self.create_text(w / 2, h / 2 - 8, text=subtitle, fill=SLATE if self.message else MUTED,
                         font=(FONT, 9), width=w - 40, justify="center")
        self.create_window(w / 2, h / 2 + 32, window=self.buttons)
