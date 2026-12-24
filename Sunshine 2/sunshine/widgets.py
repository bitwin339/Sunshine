"""Fluent-виджеты Windows 11: скруглённые кнопки, поля, чекбоксы, прогресс-бар, скролл."""

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from .theme import C, font


def _widget_bg(widget):
    """Возвращает цвет фона родителя, чтобы скруглённые углы совпадали с фоном."""
    try:
        value = widget.cget("bg")
        if value:
            return value
    except Exception:
        pass
    try:
        return widget.master.cget("bg")
    except Exception:
        return C.bg


def round_rect_points(x1, y1, x2, y2, r):
    """Точки для сглаженного скруглённого прямоугольника на Canvas."""
    r = max(1.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


class FluentButton(tk.Canvas):
    """Скруглённая кнопка в стиле Windows 11 с подсветкой при наведении."""

    def __init__(self, parent, text, command, bg, hover, fg, size=10, weight="normal",
                 padx=14, pady=7, width=None, radius=None, anchor="center", state="normal",
                 font_obj=None, **_kwargs):
        self._parent_bg = _widget_bg(parent)
        super().__init__(parent, bg=self._parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._text = str(text)
        self._command = command
        self._bg = bg
        self._hover = hover
        self._fg = fg
        self._padx = padx
        self._pady = pady
        self._fixed_chars = width
        self._radius = radius if radius is not None else getattr(C, "radius_button", 10)
        self._anchor = anchor
        self._font = font_obj or font(size, weight)
        self._state = state
        self._hovering = False
        self._pressed = False
        self._char_w = tkfont.Font(font=self._font).measure("0")
        super().bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._update_geometry()

    def _measure(self):
        f = tkfont.Font(font=self._font)
        text_w = f.measure(self._text)
        text_h = f.metrics("linespace")
        if self._fixed_chars:
            content_w = max(text_w, self._char_w * int(self._fixed_chars))
        else:
            content_w = text_w
        return int(content_w + 2 * self._padx), int(text_h + 2 * self._pady)

    def _update_geometry(self):
        w, h = self._measure()
        super().configure(width=w, height=h)
        self._redraw()

    def configure(self, **kwargs):
        redraw = False
        geometry = False
        if "state" in kwargs:
            self._state = kwargs.pop("state")
            redraw = True
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
            geometry = True
        if "fg" in kwargs:
            self._fg = kwargs.pop("fg")
            redraw = True
        if "font" in kwargs:
            self._font = kwargs.pop("font")
            self._char_w = tkfont.Font(font=self._font).measure("0")
            geometry = True
        if "bg" in kwargs:
            self._bg = kwargs.pop("bg")
            redraw = True
        if "hover" in kwargs:
            self._hover = kwargs.pop("hover")
            redraw = True
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if "width" in kwargs:
            self._fixed_chars = kwargs.pop("width")
            geometry = True
        if kwargs:
            super().configure(**kwargs)
        if geometry:
            self._update_geometry()
        elif redraw:
            self._redraw()

    config = configure

    def _on_enter(self, _event=None):
        self._hovering = True
        if self._state != "disabled":
            self.configure(cursor="hand2")
            self._redraw()

    def _on_leave(self, _event=None):
        self._hovering = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _event=None):
        if self._state == "disabled":
            return
        self._pressed = True
        self._redraw()

    def _on_release(self, event=None):
        if self._state == "disabled":
            return
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and event is not None:
            try:
                inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
            except Exception:
                inside = True
            if inside and self._command is not None:
                self._command()

    def _redraw(self):
        try:
            self.delete("all")
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 1:
                w = self.winfo_reqwidth()
            if h <= 1:
                h = self.winfo_reqheight()
            if w <= 2 or h <= 2:
                return
            disabled = self._state == "disabled"
            if disabled:
                fill = "#333333"
                fg = "#777777"
            elif self._pressed and self._hovering:
                fill = self._bg
                fg = self._fg
            elif self._hovering:
                fill = self._hover
                fg = self._fg
            else:
                fill = self._bg
                fg = self._fg
            pts = round_rect_points(1, 1, w - 1, h - 1, self._radius)
            self.create_polygon(pts, smooth=True, fill=fill, outline="")
            f = tkfont.Font(font=self._font)
            if self._anchor == "w":
                self.create_text(self._padx, h / 2.0, text=self._text, anchor="w", fill=fg, font=self._font)
            else:
                self.create_text(w / 2.0, h / 2.0, text=self._text, anchor="center", fill=fg, font=self._font)
        except tk.TclError:
            pass


class FluentEntry(tk.Canvas):
    """Скруглённое поле ввода: Canvas-рамка + внутренний tk.Entry."""

    HEIGHT = 36

    def __init__(self, parent, textvariable=None, width=30, **kwargs):
        self._parent_bg = _widget_bg(parent)
        super().__init__(parent, bg=self._parent_bg, highlightthickness=0, bd=0, height=self.HEIGHT)
        self._radius = getattr(C, "radius_input", 10)
        self._focused = False
        self._width_chars = width
        entry_kwargs = {
            "bg": C.panel,
            "fg": C.text,
            "insertbackground": C.text,
            "disabledbackground": C.panel,
            "disabledforeground": C.dim,
            "readonlybackground": C.panel,
            "insertwidth": 1,
        }
        if textvariable is not None:
            entry_kwargs["textvariable"] = textvariable
        for key in ("font", "justify", "show", "state"):
            if key in kwargs:
                entry_kwargs[key] = kwargs.pop(key)
        entry_kwargs.setdefault("font", font(10))
        self.entry = tk.Entry(
            self, relief="flat", bd=0, highlightthickness=0,
            selectbackground=C.accent, selectforeground=C.accent_text,
            **entry_kwargs
        )
        self._win = self.create_window((12, self.HEIGHT // 2), window=self.entry, anchor="w")
        super().bind("<Configure>", self._on_configure)
        self.entry.bind("<FocusIn>", self._on_focus_in, add="+")
        self.entry.bind("<FocusOut>", self._on_focus_out, add="+")
        if kwargs:
            self.entry.configure(**kwargs)
        self._update_width()

    def _update_width(self):
        char_w = tkfont.Font(font=font(10)).measure("0")
        w = int(char_w * self._width_chars + 30)
        super().configure(width=max(60, w), height=self.HEIGHT)
        self._redraw()

    def _on_configure(self, _event=None):
        try:
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 1 or h <= 1:
                return
            self.coords(self._win, 12, h / 2.0)
            self.itemconfigure(self._win, width=max(20, w - 24), height=max(16, h - 8))
            self._redraw(w, h)
        except tk.TclError:
            pass

    def _on_focus_in(self, _event=None):
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _event=None):
        self._focused = False
        self._redraw()

    def _redraw(self, w=None, h=None):
        try:
            self.delete("bgshape")
            if w is None or h is None:
                w = self.winfo_width()
                h = self.winfo_height()
                if w <= 1 or h <= 1:
                    w = self.winfo_reqwidth()
                    h = self.HEIGHT
            outline = C.accent if self._focused else C.border
            if str(self.entry.cget("state")) == "readonly":
                outline = C.border
            pts = round_rect_points(1, 1, w - 1, h - 1, self._radius)
            poly = self.create_polygon(pts, smooth=True, fill=C.panel, outline=outline, width=1, tags="bgshape")
            self.tag_lower(poly)
        except tk.TclError:
            pass

    # Прокси-методы внутреннего Entry
    def bind(self, sequence=None, func=None, add=None):
        return self.entry.bind(sequence, func, add)

    def focus_set(self):
        return self.entry.focus_set()

    def focus_get(self):
        return self.entry.focus_get()

    def icursor(self, index):
        return self.entry.icursor(index)

    def delete(self, first, last=None):
        return self.entry.delete(first, last)

    def insert(self, index, text):
        return self.entry.insert(index, text)

    def get(self):
        return self.entry.get()

    def index(self, index):
        return self.entry.index(index)

    def select_range(self, start, end):
        return self.entry.select_range(start, end)

    def selection_range(self, start, end):
        return self.entry.selection_range(start, end)

    def configure(self, **kwargs):
        entry_keys = {}
        resize = False
        for key in list(kwargs.keys()):
            if key in ("fg", "state", "textvariable", "justify", "show", "font"):
                entry_keys[key] = kwargs.pop(key)
            elif key == "width":
                self._width_chars = kwargs.pop("width")
                resize = True
            elif key in ("bg", "background"):
                kwargs.pop(key)
        if entry_keys:
            self.entry.configure(**entry_keys)
        if kwargs:
            super().configure(**kwargs)
        if resize:
            self._update_width()
        else:
            self._redraw()

    config = configure

    def cget(self, key):
        if key in ("fg", "state", "textvariable", "justify", "show", "font"):
            return self.entry.cget(key)
        return super().cget(key)

    def __getattr__(self, name):
        entry = self.__dict__.get("entry")
        if entry is not None:
            return getattr(entry, name)
        raise AttributeError(name)


class FluentCheckbutton(tk.Canvas):
    """Чекбокс в стиле Windows 11: скруглённый квадрат с галочкой."""

    def __init__(self, parent, text, variable, bg=None, **_kwargs):
        self._bg = bg or _widget_bg(parent)
        super().__init__(parent, bg=self._bg, highlightthickness=0, bd=0, cursor="hand2", height=28)
        self.variable = variable
        self._text = str(text)
        self._font = font(10)
        self._trace_id = None
        try:
            self._trace_id = variable.trace_add("write", lambda *_args: self._redraw())
        except Exception:
            pass
        text_w = tkfont.Font(font=self._font).measure(self._text)
        super().configure(width=int(26 + text_w + 6), height=28)
        self.bind("<Button-1>", self._toggle)
        self.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def _toggle(self, _event=None):
        try:
            self.variable.set(not bool(self.variable.get()))
        except Exception:
            pass

    def _redraw(self):
        try:
            self.delete("all")
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 1:
                w = self.winfo_reqwidth()
            if h <= 1:
                h = 28
            value = bool(self.variable.get())
            box = 18
            x = 2
            y = (h - box) / 2.0
            pts = round_rect_points(x, y, x + box, y + box, 6)
            self.create_polygon(
                pts, smooth=True,
                fill=C.accent if value else C.panel,
                outline=C.accent if value else C.border_light, width=1,
            )
            if value:
                self.create_line(
                    x + 4, y + box / 2.0, x + box / 2.0 - 1, y + box - 4.5, x + box - 4, y + 4.5,
                    fill=C.accent_text, width=2, capstyle="round", joinstyle="round",
                )
            self.create_text(
                x + box + 10, h / 2.0, text=self._text, anchor="w",
                fill=C.text if value else C.muted, font=self._font,
            )
        except tk.TclError:
            pass


class ScrollableFrame(tk.Frame):
    """Вертикально прокручиваемая область. Содержимое кладётся в self.body."""

    def __init__(self, parent, bg=C.bg, **kwargs):
        super().__init__(parent, bg=bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview,
            style="Sunshine.Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y", padx=(4, 0))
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
    """Скруглённая полоса прогресса в стиле Fluent."""

    def __init__(self, parent, height=6, track=C.border, fill=C.accent, **kwargs):
        self._parent_bg = _widget_bg(parent)
        super().__init__(parent, height=height, bg=self._parent_bg, highlightthickness=0, bd=0, **kwargs)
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
                w = max(w, 100)
                h = max(h, 6)
            self.create_polygon(round_rect_points(0, 0, w, h, h / 2.0), smooth=True, fill=self._track, outline="")
            if self._value > 0:
                fw = min(float(w), max(float(h), w * self._value))
                self.create_polygon(round_rect_points(0, 0, fw, h, h / 2.0), smooth=True, fill=self._fill, outline="")
        except tk.TclError:
            pass


class RoundedCard(tk.Canvas):
    """Скруглённая карточка-контейнер: фон рисуется на Canvas, содержимое — в self.body."""

    def __init__(self, parent, bg=None, border=None, radius=None, inset=8,
                 padx=14, pady=12, **kwargs):
        bg = bg or C.card
        border = border or C.border
        if radius is None:
            radius = getattr(C, "radius_card", 20)
        self._parent_bg = _widget_bg(parent)
        super().__init__(parent, bg=self._parent_bg, highlightthickness=0, bd=0, **kwargs)
        self._card_bg = bg
        self._border = border
        self._radius = radius
        self._inset = inset
        self._height = 0
        self.body = tk.Frame(self, bg=bg, padx=padx, pady=pady)
        self._win = self.create_window(inset, inset, anchor="nw", window=self.body)
        self.body.bind("<Configure>", self._on_body_configure, add="+")
        self.bind("<Configure>", self._on_canvas_configure, add="+")
        self._redraw()

    def _on_body_configure(self, _event=None):
        try:
            req_h = self.body.winfo_reqheight() + 2 * self._inset
            if req_h != self._height:
                self._height = req_h
                super().configure(height=req_h)
        except tk.TclError:
            pass
        self._redraw()

    def _on_canvas_configure(self, event=None):
        try:
            w = event.width if event is not None else self.winfo_width()
            if w > 2 * self._inset:
                self.itemconfigure(self._win, width=w - 2 * self._inset)
        except tk.TclError:
            pass
        self._redraw()

    def _redraw(self):
        try:
            self.delete("bgshape")
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 1:
                w = self.winfo_reqwidth()
            if h <= 1:
                h = self._height or self.winfo_reqheight()
            if w <= 2 or h <= 2:
                return
            pts = round_rect_points(1, 1, w - 1, h - 1, self._radius)
            poly = self.create_polygon(
                pts, smooth=True, fill=self._card_bg, outline=self._border,
                width=1, tags="bgshape",
            )
            self.tag_lower(poly)
        except tk.TclError:
            pass


def _button_styles():
    """Цвета кнопок читаются из темы при каждом создании — работает пользовательский CSS."""
    return {
        "primary": (C.accent, C.accent_hover, C.accent_text),
        "secondary": (getattr(C, "button_secondary", "#242428"), getattr(C, "button_secondary_hover", "#303035"), C.text),
        "danger": (getattr(C, "button_danger", "#3a1820"), getattr(C, "button_danger_hover", "#4a1f29"), C.red),
        "success": (getattr(C, "button_success", "#15382a"), getattr(C, "button_success_hover", "#1d4a38"), C.green),
        "blue": (getattr(C, "blue_soft", "#1b294c"), getattr(C, "blue_soft_hover", "#24376a"), C.blue),
        "ghost": (None, C.card_hover, C.muted),
    }


def make_button(parent, text, command, kind="primary", size=10, padx=14, pady=7, **kwargs):
    """Создаёт Fluent-кнопку (скруглённую, с hover-эффектом)."""
    styles = _button_styles()
    bg, hover, fg = styles.get(kind, styles["primary"])
    if bg is None:
        bg = _widget_bg(parent)
    width = kwargs.pop("width", None)
    anchor = kwargs.pop("anchor", "center")
    radius = kwargs.pop("radius", None)
    state = kwargs.pop("state", "normal")
    font_obj = kwargs.pop("font", None)
    if "fg" in kwargs:
        fg = kwargs.pop("fg")
    weight = "bold" if kind == "primary" and font_obj is None else "normal"
    return FluentButton(
        parent, text, command, bg=bg, hover=hover, fg=fg, size=size, weight=weight,
        padx=padx, pady=pady, width=width, radius=radius, anchor=anchor, state=state,
        font_obj=font_obj,
    )


def make_entry(parent, textvariable=None, width=30, **kwargs):
    """Создаёт скруглённое поле ввода в стиле Windows 11."""
    return FluentEntry(parent, textvariable=textvariable, width=width, **kwargs)


def make_checkbutton(parent, text, variable, bg=None, **kwargs):
    """Создаёт Fluent-чекбокс."""
    return FluentCheckbutton(parent, text, variable, bg=bg)
