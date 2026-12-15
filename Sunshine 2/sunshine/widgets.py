"""Небольшие переиспользуемые виджеты."""

import tkinter as tk
from tkinter import ttk

from .theme import C, font


class ScrollableFrame(tk.Frame):
    """Вертикально прокручиваемая область. Содержимое кладётся в self.body."""

    def __init__(self, parent, bg=C.bg, **kwargs):
        super().__init__(parent, bg=bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            style="Sunshine.Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._on_body_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def _on_body_configure(self, _event=None):
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except tk.TclError:
            pass

    def _on_canvas_configure(self, event):
        try:
            self.canvas.itemconfigure(self._window, width=event.width)
        except tk.TclError:
            pass

    def scroll(self, delta):
        """Прокрутка колесом мыши (delta в единицах события Windows)."""
        try:
            if self.body.winfo_height() <= self.canvas.winfo_height():
                return
            if delta == 0:
                return
            step = -1 if delta > 0 else 1
            if abs(delta) >= 120:
                step = -int(delta / 120)
            self.canvas.yview_scroll(step, "units")
        except tk.TclError:
            pass

    def scroll_to_top(self):
        try:
            self.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass


class ProgressBar(tk.Canvas):
    """Тонкая полоса прогресса, нарисованная на Canvas."""

    def __init__(self, parent, height=8, track=C.card_alt, fill=C.accent, **kwargs):
        super().__init__(
            parent,
            height=height,
            bg=track,
            highlightthickness=0,
            bd=0,
            **kwargs
        )
        self._track = track
        self._fill = fill
        self._value = 0.0
        self.bind("<Configure>", lambda _e: self._draw())

    def set(self, value, fill=None):
        try:
            value = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            value = 0.0
        changed = abs(value - self._value) > 0.0005
        if fill is not None and fill != self._fill:
            self._fill = fill
            changed = True
        if changed:
            self._value = value
            self._draw()

    def _draw(self):
        try:
            self.delete("all")
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 2 or h <= 1:
                return
            r = h / 2.0
            if self._value > 0:
                fw = max(float(h), w * self._value)
                fw = min(float(w), fw)
                self._round_rect(0, 0, fw, h, r, fill=self._fill)
        except tk.TclError:
            pass

    def _round_rect(self, x1, y1, x2, y2, r, **kwargs):
        points = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.create_polygon(points, smooth=True, **kwargs)


_BUTTON_STYLES = {
    "primary": (C.accent, C.accent_hover, C.white),
    "secondary": ("#232a40", "#2d3652", C.text),
    "danger": ("#3a2030", "#4b283d", C.red),
    "success": ("#173b32", "#1f4a3f", C.green),
    "blue": ("#173247", "#1e405b", C.blue),
}


def make_button(parent, text, command, kind="primary", size=10, padx=14, pady=7, **kwargs):
    """Создаёт плоскую кнопку с подсветкой при наведении."""
    bg, hover, fg = _BUTTON_STYLES.get(kind, _BUTTON_STYLES["primary"])
    btn = tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=hover,
        activeforeground=fg,
        relief="flat",
        overrelief="flat",
        bd=0,
        highlightthickness=0,
        padx=padx,
        pady=pady,
        cursor="hand2",
        font=font(size, "bold" if kind == "primary" else "normal"),
        **kwargs
    )
    btn._normal_bg = bg
    btn._hover_bg = hover

    def on_enter(_event):
        try:
            btn.configure(bg=hover)
        except tk.TclError:
            pass

    def on_leave(_event):
        try:
            btn.configure(bg=bg)
        except tk.TclError:
            pass

    btn.bind("<Enter>", on_enter)
    btn.bind("<Leave>", on_leave)
    return btn


def make_entry(parent, textvariable=None, width=30, **kwargs):
    """Поле ввода в тёмной теме."""
    entry = tk.Entry(
        parent,
        bg=C.panel,
        fg=C.text,
        insertbackground=C.text,
        relief="flat",
        highlightthickness=1,
        highlightbackground=C.border,
        highlightcolor=C.accent,
        disabledbackground=C.panel,
        disabledforeground=C.dim,
        readonlybackground=C.panel,
        font=font(10),
        width=width,
        **kwargs
    )
    if textvariable is not None:
        entry.configure(textvariable=textvariable)
    return entry


def make_checkbutton(parent, text, variable, bg=None, **kwargs):
    """Чекбокс в тёмной теме."""
    bg = bg or C.bg
    return tk.Checkbutton(
        parent,
        text=text,
        variable=variable,
        bg=bg,
        fg=C.text,
        activebackground=bg,
        activeforeground=C.text,
        selectcolor=C.panel,
        highlightthickness=0,
        bd=0,
        anchor="w",
        justify="left",
        wraplength=620,
        cursor="hand2",
        font=font(10),
        **kwargs
    )
