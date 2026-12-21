"""Режим Big Picture: полноэкранный ТВ-интерфейс с крупными плитками.

Управление: стрелки / WASD (включая русскую раскладку по keycode), Home/End,
Enter или Пробел — запуск выбранной игры, Esc или F11 — выход.
Поддерживается геймпад Xbox/XInput (xinput1_4.dll / xinput1_3.dll / xinput9_1_0.dll):
стик или D-pad — навигация, A / Start — запуск, B — выход.
"""

import ctypes
import math
import os
import re
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes

from .storage import format_playtime
from .theme import C, font

try:
    from PIL import Image, ImageDraw, ImageOps, ImageTk

    HAS_PIL = True
except Exception:
    Image = None
    ImageDraw = None
    ImageOps = None
    ImageTk = None
    HAS_PIL = False


# --------------------------------------------------------------------- вспомогательные функции

def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def round_rect_points(x1, y1, x2, y2, r):
    """Точки для сглаженного скруглённого прямоугольника на Canvas."""
    r = max(1.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def initials_for_title(title):
    words = [w for w in re.split(r"[\s\-_:.!]+", (title or "").strip()) if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _measure_factory(font_spec):
    """Возвращает функцию измерения текста; без Tk-окна — приблизительную оценку."""
    try:
        return tkfont.Font(font=font_spec).measure
    except Exception:
        size = 10
        if isinstance(font_spec, (tuple, list)) and len(font_spec) > 1:
            try:
                size = int(font_spec[1])
            except Exception:
                size = 10
        return lambda text: int(len(text) * size * 0.62)


def wrap_text(text, font_spec, max_width, max_lines=2):
    """Разбивает текст на строки по ширине; лишнее обрезает с многоточием."""
    text = " ".join((text or "").split())
    if not text:
        return []
    measure = _measure_factory(font_spec)
    max_width = max(20, int(max_width))
    lines = []
    current = ""
    words = text.split(" ")
    index = 0
    while index < len(words):
        word = words[index]
        trial = word if not current else current + " " + word
        if measure(trial) <= max_width:
            current = trial
            index += 1
        elif current:
            lines.append(current)
            current = ""
        else:
            cut = word
            while len(cut) > 1 and measure(cut) > max_width:
                cut = cut[:-1]
            lines.append(cut)
            rest = word[len(cut):]
            if rest:
                words[index] = rest
            else:
                index += 1
    if current:
        lines.append(current)
    if len(lines) <= max_lines:
        return lines
    result = lines[:max_lines]
    last = result[-1]
    while len(last) > 1 and measure(last + "…") > max_width:
        last = last[:-1]
    result[-1] = last.rstrip() + "…"
    return result


def navigate_index(index, cols, count, action):
    """Новый индекс плитки при нажатии направления. Чистая функция для тестов."""
    if count <= 0:
        return 0
    index = int(clamp(index, 0, count - 1))
    cols = max(1, int(cols))
    if action == "left":
        return max(0, index - 1)
    if action == "right":
        return min(count - 1, index + 1)
    if action == "up":
        target = index - cols
        return target if target >= 0 else index
    if action == "down":
        target = index + cols
        return target if target < count else index
    if action == "home":
        return 0
    if action == "end":
        return count - 1
    return index


def compute_grid(width, height, scale=1.0):
    """Размеры и раскладка полноэкранной сетки плиток для текущего разрешения."""
    width = max(640, int(width or 640))
    height = max(480, int(height or 480))
    s = clamp(float(scale or 1.0), 0.85, 1.9)
    margin_x = int(round(52 * s))
    gap_x = int(round(24 * s))
    gap_y = int(round(28 * s))
    header_h = int(round(66 * s))
    hero_h = int(round(112 * s))
    footer_h = int(round(50 * s))
    cols = max(2, int(round(width / (285.0 * s))))
    inner_w = width - margin_x * 2
    tile_w = int((inner_w - gap_x * (cols - 1)) // cols)
    tile_w = max(160, min(tile_w, int(round(430 * s))))
    total_w = cols * tile_w + gap_x * (cols - 1)
    start_x = max(margin_x, (width - total_w) // 2)
    cover_h = int(round(tile_w * 4.0 / 3.0))
    title_h = int(round(54 * s))
    pad_top = int(round(14 * s))
    row_h = cover_h + title_h + gap_y
    grid_top = header_h + hero_h
    grid_view_h = max(100, height - grid_top - footer_h)
    return {
        "scale": s,
        "width": width,
        "height": height,
        "margin_x": margin_x,
        "gap_x": gap_x,
        "gap_y": gap_y,
        "header_h": header_h,
        "hero_h": hero_h,
        "footer_h": footer_h,
        "cols": cols,
        "tile_w": tile_w,
        "cover_h": cover_h,
        "title_h": title_h,
        "pad_top": pad_top,
        "row_h": row_h,
        "start_x": start_x,
        "grid_top": grid_top,
        "grid_view_h": grid_view_h,
    }


def max_scroll_for(metrics, count):
    """Максимальная прокрутка: последний ряд можно выровнять по верху сетки."""
    if count <= 0:
        return 0
    cols = max(1, metrics["cols"])
    rows = (count + cols - 1) // cols
    if rows <= 1:
        return 0
    return max(0, int(metrics["pad_top"] + (rows - 1) * metrics["row_h"]))


def scroll_target_for_index(scroll, index, metrics, count):
    """Куда прокрутить сетку, чтобы выбранный ряд встал по верху области плиток."""
    if count <= 0:
        return 0.0
    limit = max_scroll_for(metrics, count)
    cols = max(1, metrics["cols"])
    row = int(clamp(index, 0, count - 1)) // cols
    if row <= 0:
        return 0.0
    pad = round(8 * metrics["scale"])
    target = metrics["pad_top"] + row * metrics["row_h"] - pad
    return float(clamp(int(round(target)), 0, limit))


# --------------------------------------------------------------------- геймпад (XInput)

class _XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", wintypes.BYTE),
        ("bRightTrigger", wintypes.BYTE),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", wintypes.DWORD),
        ("Gamepad", _XINPUT_GAMEPAD),
    ]


class GamepadPoller:
    """Опрос геймпада через XInput с повтором направления при удержании стика."""

    DEADZONE = 0.55
    REPEAT_DELAY = 0.38
    REPEAT_RATE = 0.14

    def __init__(self):
        self.available = False
        self.connected = False
        self._get_state = None
        self._lib = None
        self._prev_buttons = 0
        self._prev_dir = None
        self._repeat_at = 0.0
        self._load()

    def _load(self):
        if os.name != "nt":
            return
        for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
            try:
                lib = ctypes.WinDLL(name)
                get_state = lib.XInputGetState
            except Exception:
                continue
            try:
                get_state.argtypes = [wintypes.DWORD, ctypes.POINTER(_XINPUT_STATE)]
                get_state.restype = wintypes.DWORD
            except Exception:
                pass
            self._lib = lib
            self._get_state = get_state
            self.available = True
            return

    def _read(self):
        """Возвращает (buttons, lx, ly) первого подключённого геймпада или None."""
        if self._get_state is None:
            return None
        for slot in range(4):
            state = _XINPUT_STATE()
            try:
                code = self._get_state(slot, ctypes.byref(state))
            except Exception:
                return None
            if code == 0:
                pad = state.Gamepad
                return (int(pad.wButtons), int(pad.sThumbLX), int(pad.sThumbLY))
        return None

    def poll_actions(self, now=None):
        """Возвращает список действий: left/right/up/down/launch/exit."""
        if now is None:
            now = time.monotonic()
        data = self._read()
        if data is None:
            self.connected = False
            self._prev_buttons = 0
            self._prev_dir = None
            return []
        self.connected = True
        buttons, lx, ly = data
        prev = self._prev_buttons
        actions = []
        if (buttons & 0x1000) and not (prev & 0x1000):   # A
            actions.append("launch")
        if (buttons & 0x2000) and not (prev & 0x2000):   # B
            actions.append("exit")
        if (buttons & 0x0010) and not (prev & 0x0010):   # Start
            actions.append("launch")

        direction = None
        if buttons & 0x0001:        # D-pad up
            direction = "up"
        elif buttons & 0x0002:      # D-pad down
            direction = "down"
        elif buttons & 0x0004:      # D-pad left
            direction = "left"
        elif buttons & 0x0008:      # D-pad right
            direction = "right"
        else:
            dz = self.DEADZONE * 32767.0
            dx = lx if abs(lx) >= dz else 0
            dy = ly if abs(ly) >= dz else 0
            if dx or dy:
                if abs(dx) >= abs(dy):
                    direction = "right" if dx > 0 else "left"
                else:
                    direction = "up" if dy > 0 else "down"

        if direction != self._prev_dir:
            if direction is not None:
                actions.append(direction)
                self._repeat_at = now + self.REPEAT_DELAY
        elif direction is not None and now >= self._repeat_at:
            actions.append(direction)
            self._repeat_at = now + self.REPEAT_RATE

        self._prev_dir = direction
        self._prev_buttons = buttons
        return actions


# --------------------------------------------------------------------- окно Big Picture

class BigPictureWindow(tk.Toplevel):
    """Полноэкранный ТВ-режим с крупными плитками игр."""

    def __init__(self, parent, app, brand_title="SUNSHINE", brand_subtitle="BIG PICTURE", on_close=None):
        super().__init__(parent)
        self.app = app
        self._brand_title = brand_title
        self._brand_subtitle = brand_subtitle
        self._on_close_cb = on_close

        self._closed = False
        self._games = []
        self._index = 0
        self._lib_sig = None
        self._photo_cache = {}
        self._wrap_cache = {}
        self._metrics = None
        self._canvas_w = 1
        self._canvas_h = 1
        self._scroll_y = 0.0
        self._target_scroll = 0.0
        self._scroll_job = None
        self._pulse_job = None
        self._pulse_on = False
        self._pad_job = None
        self._clock_job = None
        self._refresh_job = None
        self._cursor_job = None
        self._toast_job = None
        self._toast_text = ""
        self._toast_until = 0.0
        self._hover_tag = None
        self._cursor_hidden = False
        self._last_activity = time.monotonic()
        self._resize_job = None
        self._pad = GamepadPoller()
        self._clock_text = time.strftime("%H:%M")

        self.title("{} — Big Picture".format(brand_title))
        self.configure(bg=C.bg)
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.attributes("-fullscreen", True)
        except Exception:
            try:
                self.state("zoomed")
            except Exception:
                pass

        self.canvas = tk.Canvas(self, bg=C.bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Motion>", self._on_motion)
        self.bind("<KeyPress>", self._on_key)

        self._apply_games(force=True)
        try:
            parent.withdraw()
        except Exception:
            pass
        self.deiconify()
        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except Exception:
            pass
        self.after(30, self._ready)
        self.canvas.focus_set()

    # ------------------------------------------------------------------ жизненный цикл
    def _ready(self):
        if self._closed:
            return
        try:
            self.focus_force()
            self.canvas.focus_set()
        except Exception:
            pass
        self._on_configure()
        self._schedule_pulse()
        self._schedule_clock()
        self._schedule_refresh()
        self._schedule_cursor()
        self._schedule_gamepad()

    def close(self):
        if self._closed:
            return
        self._closed = True
        for attr in ("_scroll_job", "_pulse_job", "_pad_job", "_clock_job", "_refresh_job",
                     "_cursor_job", "_toast_job", "_resize_job"):
            job = getattr(self, attr, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        if self._on_close_cb is not None:
            try:
                self._on_close_cb(self)
            except Exception:
                pass

    # ------------------------------------------------------------------ геометрия / данные
    def _on_configure(self, _event=None):
        if self._closed:
            return
        try:
            w = int(self.canvas.winfo_width())
            h = int(self.canvas.winfo_height())
        except Exception:
            return
        if w <= 2 or h <= 2:
            return
        old = self._metrics
        if old is not None and old["width"] == w and old["height"] == h:
            return
        self._canvas_w, self._canvas_h = w, h
        scale = min(w / 1366.0, h / 768.0)
        self._metrics = compute_grid(w, h, scale)
        self._wrap_cache = {}
        self._scroll_y = 0.0
        self._target_scroll = scroll_target_for_index(0.0, self._index, self._metrics, len(self._games))
        self._scroll_y = self._target_scroll
        self._draw()

    def _apply_games(self, force=False):
        try:
            games = list(self.app.store.library)
        except Exception:
            games = []
        signature = []
        for game in games:
            gid = game.get("id")
            try:
                running = bool(self.app.is_game_running(gid))
            except Exception:
                running = False
            signature.append((
                gid,
                game.get("title") or "",
                bool(game.get("favorite")),
                game.get("collection") or "",
                running,
                int(game.get("playtime_seconds") or 0),
            ))
        signature = tuple(signature)
        if not force and signature == self._lib_sig:
            return False
        old_id = None
        if self._games and 0 <= self._index < len(self._games):
            old_id = self._games[self._index].get("id")
        self._games = games
        self._lib_sig = signature
        if old_id is not None:
            found = None
            for i, game in enumerate(games):
                if game.get("id") == old_id:
                    found = i
                    break
            if found is not None:
                self._index = found
            else:
                self._index = int(clamp(self._index, 0, max(0, len(games) - 1)))
        else:
            self._index = int(clamp(self._index, 0, max(0, len(games) - 1)))
        if self._metrics is not None:
            self._target_scroll = scroll_target_for_index(
                self._scroll_y, self._index, self._metrics, len(self._games)
            )
            self._scroll_y = self._target_scroll
            self._draw()
        return True

    def _selected_game(self):
        if not self._games or self._index < 0 or self._index >= len(self._games):
            return None
        return self._games[self._index]

    def _wrap(self, text, font_spec, max_width, max_lines=2):
        key = (
            text or "",
            tuple(font_spec) if isinstance(font_spec, (tuple, list)) else str(font_spec),
            int(max_width),
            int(max_lines),
        )
        cached = self._wrap_cache.get(key)
        if cached is None:
            cached = wrap_text(text, font_spec, max_width, max_lines)
            self._wrap_cache[key] = cached
        return cached

    # ------------------------------------------------------------------ обложки
    def _cover_photo(self, game, width, height, radius):
        gid = game.get("id") or game.get("title") or ""
        key = (gid, int(width), int(height))
        if key in self._photo_cache:
            return self._photo_cache[key]
        photo = None
        try:
            path = self.app.store.cover_path(game)
        except Exception:
            path = None
        if path and os.path.isfile(path):
            photo = _load_cover_rounded(path, width, height, radius)
        self._photo_cache[key] = photo
        return photo

    # ------------------------------------------------------------------ отрисовка
    def _draw(self):
        if self._closed:
            return
        try:
            self.canvas.delete("all")
            metrics = self._metrics
            if metrics is None:
                return
            w, h = metrics["width"], metrics["height"]
            self._draw_background(metrics)
            self._draw_grid(metrics)
            self._draw_header(metrics)
            self._draw_hero(metrics)
            self._draw_footer(metrics)
        except tk.TclError:
            pass
        except Exception:
            pass

    def _draw_background(self, m):
        c = self.canvas
        w, h = m["width"], m["height"]
        c.create_rectangle(0, 0, w, h, fill=C.bg, outline="")

    def _draw_header(self, m):
        c = self.canvas
        s = m["scale"]
        w = m["width"]
        header_h = m["header_h"]
        mid_y = header_h / 2.0
        # непрозрачная шапка рисуется поверх сетки, чтобы плитки не заезжали на неё при прокрутке
        c.create_rectangle(0, 0, w, header_h, fill=C.sidebar, outline="")
        c.create_line(0, header_h, w, header_h, fill=C.border)
        title_font = font(max(12, int(round(19 * s))), "bold")
        sub_font = font(max(8, int(round(10 * s))), "bold")
        x = m["margin_x"]
        c.create_text(x, mid_y, text=self._brand_title, anchor="w", fill=C.text, font=title_font)
        title_w = tkfont.Font(font=title_font).measure(self._brand_title)
        c.create_text(
            x + title_w + int(round(16 * s)), mid_y, text=self._brand_subtitle,
            anchor="w", fill=C.accent, font=sub_font,
        )

        # кнопка выхода
        exit_text = "✕  Выйти"
        exit_font = font(max(9, int(round(11 * s))), "bold")
        exit_w = tkfont.Font(font=exit_font).measure(exit_text) + int(round(40 * s))
        exit_h = int(round(38 * s))
        ex2 = w - m["margin_x"]
        ex1 = ex2 - exit_w
        ey1 = mid_y - exit_h / 2.0
        ey2 = mid_y + exit_h / 2.0
        hover = self._hover_tag == "btn_exit"
        c.create_polygon(
            round_rect_points(ex1, ey1, ex2, ey2, exit_h / 2.0), smooth=True,
            fill=C.card_hover if hover else C.card, outline=C.border, width=1,
            tags=("btn_exit", "btn_exit_bg"),
        )
        c.create_text((ex1 + ex2) / 2.0, mid_y, text=exit_text, fill=C.text, font=exit_font,
                      tags=("btn_exit",))

        # часы
        clock_font = font(max(11, int(round(15 * s))), "bold")
        c.create_text(
            ex1 - int(round(24 * s)), mid_y, text=self._clock_text, anchor="e",
            fill=C.text, font=clock_font, tags=("clock",),
        )

    def _draw_hero(self, m):
        c = self.canvas
        s = m["scale"]
        w = m["width"]
        y0 = m["header_h"]
        y1 = m["grid_top"]
        hero_h = y1 - y0
        # непрозрачная плашка героя поверх сетки
        c.create_rectangle(0, y0, w, y1, fill=C.panel, outline="")
        c.create_line(0, y1, w, y1, fill=C.border)
        # акцентная полоска слева
        bar_w = max(3, int(round(5 * s)))
        c.create_polygon(
            round_rect_points(m["margin_x"], y0 + int(round(20 * s)),
                              m["margin_x"] + bar_w, y1 - int(round(20 * s)), bar_w / 2.0),
            smooth=True, fill=C.accent, outline="",
        )
        text_x = m["margin_x"] + bar_w + int(round(18 * s))
        game = self._selected_game()
        if game is None:
            c.create_text(
                text_x, y0 + hero_h / 2.0, text="Библиотека пуста",
                anchor="w", fill=C.muted, font=font(max(12, int(round(18 * s))), "bold"),
            )
            return

        # кнопка «Играть» справа
        accent_text = getattr(C, "accent_text", "#06131c")
        btn_w = int(round(236 * s))
        btn_h = int(round(56 * s))
        bx2 = w - m["margin_x"]
        bx1 = bx2 - btn_w
        by1 = y0 + (hero_h - btn_h) / 2.0 - int(round(8 * s))
        by2 = by1 + btn_h
        hover = self._hover_tag == "btn_play"
        play_font = font(max(11, int(round(15 * s))), "bold")
        c.create_polygon(
            round_rect_points(bx1, by1, bx2, by2, btn_h / 2.0), smooth=True,
            fill=C.accent_hover if hover else C.accent, outline="",
            tags=("btn_play", "btn_play_bg"),
        )
        c.create_text(
            (bx1 + bx2) / 2.0, (by1 + by2) / 2.0, text="▶  Играть",
            fill=accent_text, font=play_font, tags=("btn_play",),
        )
        c.create_text(
            (bx1 + bx2) / 2.0, by2 + int(round(13 * s)), text="Enter  /  A",
            fill=C.dim, font=font(max(7, int(round(8 * s)))), tags=("btn_play",),
        )

        text_w = max(120, bx1 - text_x - int(round(20 * s)))
        running = bool(self.app.is_game_running(game.get("id")))
        title_font = font(max(13, int(round(24 * s))), "bold")
        title_lines = self._wrap(game.get("title") or "Без названия", title_font, text_w, 1)
        c.create_text(
            text_x, y0 + int(round(12 * s)), text=title_lines[0] if title_lines else "",
            anchor="nw", fill=C.text, font=title_font,
        )

        parts = []
        collection = (game.get("collection") or "").strip()
        if collection:
            parts.append(collection)
        if game.get("favorite"):
            parts.append("★ Избранное")
        if running:
            parts.append("Запущена сейчас")
        else:
            playtime = int(game.get("playtime_seconds") or 0)
            if playtime > 0:
                parts.append("Наиграно: {}".format(format_playtime(playtime)))
        meta = "  ·  ".join(parts)
        meta_y = y0 + int(round(48 * s))
        if meta:
            c.create_text(
                text_x, meta_y, text=meta, anchor="nw",
                fill=C.green if running else C.accent,
                font=font(max(8, int(round(10 * s))), "bold"),
            )
        description = (game.get("description") or "").strip()
        if description:
            desc_font = font(max(8, int(round(10 * s))))
            desc_lines = self._wrap(description, desc_font, text_w, 2)
            c.create_text(
                text_x, meta_y + int(round(22 * s)), text="\n".join(desc_lines),
                anchor="nw", fill=C.muted, font=desc_font, width=text_w,
            )

    def _draw_grid(self, m):
        c = self.canvas
        s = m["scale"]
        w, h = m["width"], m["height"]
        grid_top = m["grid_top"]
        footer_y = h - m["footer_h"]
        if not self._games:
            cx, cy = w / 2.0, grid_top + m["grid_view_h"] / 2.0 - int(round(20 * s))
            c.create_text(
                cx, cy - int(round(24 * s)), text="Библиотека пуста",
                fill=C.text, font=font(max(14, int(round(28 * s))), "bold"),
            )
            c.create_text(
                cx, cy + int(round(18 * s)),
                text="Добавьте игры в обычном режиме — они сразу появятся здесь.",
                fill=C.muted, font=font(max(9, int(round(12 * s)))),
            )
            c.create_text(
                cx, cy + int(round(50 * s)), text="F11 / Esc — вернуться в обычный режим",
                fill=C.dim, font=font(max(8, int(round(10 * s)))),
            )
            return

        cols = m["cols"]
        tile_w = m["tile_w"]
        cover_h = m["cover_h"]
        gap_x = m["gap_x"]
        row_h = m["row_h"]
        start_x = m["start_x"]
        pad_top = m["pad_top"]
        scroll_y = self._scroll_y
        radius = int(round(16 * s))
        accent_text = getattr(C, "accent_text", "#06131c")
        badge_font = font(max(8, int(round(9 * s))), "bold")
        title_font_normal = font(max(10, int(round(13 * s))))
        title_font_focus = font(max(10, int(round(13 * s))), "bold")
        title_h = m["title_h"]

        for i, game in enumerate(self._games):
            row = i // cols
            col = i % cols
            x = start_x + col * (tile_w + gap_x)
            y = grid_top + pad_top + row * row_h - scroll_y
            if y + cover_h + title_h < grid_top - 4 or y > footer_y + 4:
                continue
            tag = "tile:{}".format(i)
            focused = (i == self._index)
            photo = self._cover_photo(game, tile_w, cover_h, radius)
            if photo is not None:
                c.create_image(x + tile_w / 2.0, y + cover_h / 2.0, image=photo, tags=(tag,), anchor="center")
            else:
                c.create_polygon(
                    round_rect_points(x, y, x + tile_w, y + cover_h, radius), smooth=True,
                    fill=C.card_alt, outline="", tags=(tag,),
                )
                c.create_oval(
                    x + tile_w - int(round(96 * s)), y - int(round(46 * s)),
                    x + tile_w + int(round(52 * s)), y + int(round(102 * s)),
                    fill=C.accent_soft, outline="", tags=(tag,),
                )
                c.create_oval(
                    x - int(round(50 * s)), y + cover_h - int(round(96 * s)),
                    x + int(round(76 * s)), y + cover_h + int(round(52 * s)),
                    fill=C.accent_soft, outline="", tags=(tag,),
                )
                c.create_text(
                    x + tile_w / 2.0, y + cover_h / 2.0 - int(round(6 * s)),
                    text=initials_for_title(game.get("title", "")),
                    fill=C.accent, font=font(max(16, int(round(44 * s))), "bold"), tags=(tag,),
                )

            # бейдж коллекции
            collection = (game.get("collection") or "").strip()
            if collection:
                text = collection[:16] + ("…" if len(collection) > 16 else "")
                tw = tkfont.Font(font=badge_font).measure(text) + int(round(18 * s))
                bh = int(round(24 * s))
                c.create_polygon(
                    round_rect_points(x + int(round(10 * s)), y + int(round(10 * s)),
                                      x + int(round(10 * s)) + tw, y + int(round(10 * s)) + bh, bh / 2.0),
                    smooth=True, fill=C.accent_soft, outline="", tags=(tag,),
                )
                c.create_text(
                    x + int(round(10 * s)) + tw / 2.0, y + int(round(10 * s)) + bh / 2.0,
                    text=text, fill=C.accent, font=badge_font, tags=(tag,),
                )

            # звёздочка избранного
            if game.get("favorite"):
                cx, cy = x + tile_w - int(round(23 * s)), y + int(round(23 * s))
                rr = int(round(14 * s))
                c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill="#10161d", outline=C.border,
                              width=1, tags=(tag,))
                c.create_text(cx, cy - 1, text="★", fill=C.yellow,
                              font=("Segoe UI Symbol", max(9, int(round(12 * s)))), tags=(tag,))

            # бейдж запущенной игры
            running = bool(self.app.is_game_running(game.get("id")))
            if running:
                run_font = font(max(7, int(round(8 * s))), "bold")
                run_text = "Запущена"
                rw = tkfont.Font(font=run_font).measure(run_text) + int(round(18 * s))
                rh = int(round(24 * s))
                rx = x + int(round(10 * s))
                ry = y + cover_h - int(round(10 * s)) - rh
                c.create_polygon(
                    round_rect_points(rx, ry, rx + rw, ry + rh, rh / 2.0), smooth=True,
                    fill="#163524", outline="", tags=(tag,),
                )
                c.create_text(rx + rw / 2.0, ry + rh / 2.0, text=run_text, fill=C.green,
                              font=run_font, tags=(tag,))

            # круглая кнопка запуска на обложке
            pr = int(round(19 * s))
            px, py = x + tile_w - int(round(14 * s)) - pr, y + cover_h - int(round(14 * s)) - pr
            c.create_oval(
                px - pr, py - pr, px + pr, py + pr,
                fill=C.green if running else C.accent, outline="", tags=(tag,),
            )
            tri = max(5, int(round(8 * s)))
            c.create_polygon(
                px - tri * 0.55, py - tri, px - tri * 0.55, py + tri, px + tri, py,
                fill=accent_text, outline="", tags=(tag,),
            )

            # рамка фокуса
            if focused:
                ring_color = C.accent_hover if self._pulse_on else C.accent
                glow = int(round(7 * s))
                c.create_polygon(
                    round_rect_points(x - glow, y - glow, x + tile_w + glow, y + cover_h + glow, radius + glow),
                    smooth=True, fill="", outline=C.accent_soft, width=max(2, int(round(5 * s))),
                    tags=("focusglow", tag),
                )
                ring = int(round(3 * s))
                c.create_polygon(
                    round_rect_points(x - ring, y - ring, x + tile_w + ring, y + cover_h + ring, radius + ring),
                    smooth=True, fill="", outline=ring_color, width=max(2, int(round(3 * s))),
                    tags=("focusring", tag),
                )

            # название под обложкой
            tfont = title_font_focus if focused else title_font_normal
            lines = self._wrap(game.get("title") or "Без названия", tfont, tile_w, 2)
            c.create_text(
                x + 2, y + cover_h + int(round(9 * s)), text="\n".join(lines),
                anchor="nw", fill=C.text if focused else C.muted, font=tfont, tags=(tag,),
            )

    def _draw_footer(self, m):
        c = self.canvas
        s = m["scale"]
        w, h = m["width"], m["height"]
        y0 = h - m["footer_h"]
        mid_y = y0 + m["footer_h"] / 2.0
        # непрозрачная нижняя панель поверх сетки
        c.create_rectangle(0, y0, w, h, fill=C.sidebar, outline="")
        c.create_line(0, y0, w, y0, fill=C.border)
        key_font = font(max(8, int(round(10 * s))), "bold")
        label_font = font(max(9, int(round(11 * s))))
        x = m["margin_x"]
        hints = [
            ("←↑↓→ / WASD", "выбор"),
            ("Enter / A", "играть"),
            ("Esc / B", "выход"),
        ]
        for key_text, label in hints:
            kw = tkfont.Font(font=key_font).measure(key_text) + int(round(18 * s))
            kh = int(round(30 * s))
            c.create_polygon(
                round_rect_points(x, mid_y - kh / 2.0, x + kw, mid_y + kh / 2.0, int(round(6 * s))),
                smooth=True, fill=C.card, outline=C.border, width=1,
            )
            c.create_text(x + kw / 2.0, mid_y, text=key_text, fill=C.text, font=key_font)
            x += kw + int(round(7 * s))
            lw = tkfont.Font(font=label_font).measure(label)
            c.create_text(x, mid_y, text=label, anchor="w", fill=C.muted, font=label_font)
            x += lw + int(round(22 * s))

        now = time.monotonic()
        if self._toast_text and now < self._toast_until:
            right_text = self._toast_text
            right_color = C.green
        elif self._pad.connected:
            right_text = "● Геймпад подключён   ·   F11 — выйти"
            right_color = C.green
        else:
            right_text = "F11 — выйти из Big Picture"
            right_color = C.muted
        right_font = font(max(9, int(round(11 * s))), "bold" if right_color == C.green else "normal")
        c.create_text(
            w - m["margin_x"], mid_y, text=right_text, anchor="e",
            fill=right_color, font=right_font,
        )

    # ------------------------------------------------------------------ анимация / таймеры
    def _schedule_pulse(self):
        if self._closed:
            return
        self._pulse_job = self.after(450, self._pulse_tick)

    def _pulse_tick(self):
        if self._closed:
            return
        self._pulse_on = not self._pulse_on
        try:
            self.canvas.itemconfigure("focusring", outline=C.accent_hover if self._pulse_on else C.accent)
        except Exception:
            pass
        self._schedule_pulse()

    def _schedule_clock(self):
        if self._closed:
            return
        self._clock_job = self.after(1000, self._clock_tick)

    def _clock_tick(self):
        if self._closed:
            return
        text = time.strftime("%H:%M")
        if text != self._clock_text:
            self._clock_text = text
            try:
                self.canvas.itemconfigure("clock", text=text)
            except Exception:
                pass
        self._schedule_clock()

    def _schedule_refresh(self):
        if self._closed:
            return
        self._refresh_job = self.after(900, self._refresh_tick)

    def _refresh_tick(self):
        if self._closed:
            return
        try:
            self._apply_games(force=False)
        except Exception:
            pass
        self._schedule_refresh()

    def _schedule_cursor(self):
        if self._closed:
            return
        self._cursor_job = self.after(400, self._cursor_tick)

    def _cursor_tick(self):
        if self._closed:
            return
        if (not self._cursor_hidden and self._hover_tag is None
                and time.monotonic() - self._last_activity > 2.5):
            try:
                self.canvas.configure(cursor="none")
                self._cursor_hidden = True
            except Exception:
                pass
        self._schedule_cursor()

    def _mark_activity(self):
        self._last_activity = time.monotonic()
        if self._cursor_hidden:
            self._cursor_hidden = False
            try:
                self.canvas.configure(cursor="")
            except Exception:
                pass

    def _animate_scroll(self):
        self._scroll_job = None
        if self._closed:
            return
        diff = self._target_scroll - self._scroll_y
        if abs(diff) < 0.8:
            self._scroll_y = self._target_scroll
            self._draw()
            return
        self._scroll_y += diff * 0.3
        self._draw()
        self._scroll_job = self.after(16, self._animate_scroll)

    def _scroll_to(self, target, animate=True):
        if self._metrics is None:
            return
        limit = max_scroll_for(self._metrics, len(self._games))
        target = float(clamp(target, 0, limit))
        self._target_scroll = target
        if not animate:
            self._scroll_y = target
            self._draw()
            return
        if abs(target - self._scroll_y) < 0.8:
            self._scroll_y = target
            self._draw()
            if self._scroll_job is not None:
                try:
                    self.after_cancel(self._scroll_job)
                except Exception:
                    pass
                self._scroll_job = None
            return
        if self._scroll_job is None:
            self._scroll_job = self.after(16, self._animate_scroll)

    def _ensure_visible(self, animate=True):
        if self._metrics is None:
            return
        target = scroll_target_for_index(self._scroll_y, self._index, self._metrics, len(self._games))
        if abs(target - self._target_scroll) > 0.5 or not animate:
            self._scroll_to(target, animate=animate)
        elif animate and self._scroll_job is None:
            self._scroll_to(target, animate=True)

    # ------------------------------------------------------------------ ввод
    def _schedule_gamepad(self):
        if self._closed or not self._pad.available:
            return
        delay = 40 if self._pad.connected else 350
        self._pad_job = self.after(delay, self._poll_gamepad)

    def _poll_gamepad(self):
        if self._closed:
            return
        was_connected = self._pad.connected
        try:
            actions = self._pad.poll_actions()
        except Exception:
            actions = []
        if self._pad.connected != was_connected:
            self._draw()
        if "exit" in actions:
            self.close()
            return
        if actions:
            self._mark_activity()
        if "launch" in actions:
            self._launch_selected()
        for action in actions:
            if action in ("left", "right", "up", "down"):
                self._move_focus(action)
        self._schedule_gamepad()

    def _on_key(self, event):
        self._mark_activity()
        key = (event.keysym or "").lower()
        code = int(getattr(event, "keycode", 0) or 0)
        if key in ("escape", "f11"):
            self.close()
            return "break"
        if key in ("return", "kp_enter", "space"):
            self._launch_selected()
            return "break"
        action = None
        if key == "left" or code == 65:
            action = "left"
        elif key == "right" or code == 68:
            action = "right"
        elif key == "up" or code == 87:
            action = "up"
        elif key == "down" or code == 83:
            action = "down"
        elif key == "home":
            action = "home"
        elif key == "end":
            action = "end"
        if action is not None:
            self._move_focus(action)
            return "break"
        return None

    def _move_focus(self, action):
        if not self._games:
            return
        cols = self._metrics["cols"] if self._metrics is not None else 4
        new_index = navigate_index(self._index, cols, len(self._games), action)
        if new_index != self._index:
            self._index = new_index
            self._ensure_visible(True)
            self._draw()

    def _launch_selected(self):
        game = self._selected_game()
        if game is None:
            return
        try:
            launched = bool(self.app.launch_game(game, parent=self))
        except TypeError:
            launched = bool(self.app.launch_game(game))
        except Exception:
            launched = False
        if launched:
            self._toast_text = "Запуск: {}".format(game.get("title") or "")
            self._toast_until = time.monotonic() + 4.0
            if self._toast_job is not None:
                try:
                    self.after_cancel(self._toast_job)
                except Exception:
                    pass
            self._toast_job = self.after(4100, self._clear_toast)
            try:
                self._apply_games(force=False)
            except Exception:
                pass
            # принудительно обновим подпись/статус «Запущена» через мгновение
            self.after(350, self._refresh_after_launch)
        self._draw()

    def _refresh_after_launch(self):
        if self._closed:
            return
        try:
            self._apply_games(force=True)
        except Exception:
            pass
        self._draw()

    def _clear_toast(self):
        self._toast_job = None
        self._toast_text = ""
        if not self._closed:
            self._draw()

    def _click_target(self, x, y):
        metrics = self._metrics
        if metrics is None:
            return None
        try:
            items = self.canvas.find_overlapping(x - 1, y - 1, x + 1, y + 1)
        except Exception:
            return None
        grid_ok = metrics["grid_top"] <= y <= metrics["height"] - metrics["footer_h"]
        for item in reversed(items):
            try:
                tags = self.canvas.gettags(item)
            except Exception:
                continue
            for tag in tags:
                if tag in ("btn_play", "btn_exit"):
                    return tag
                if tag.startswith("tile:") and grid_ok:
                    return tag
        return None

    def _tile_index_from_tag(self, tag):
        if tag and tag.startswith("tile:"):
            try:
                return int(tag.split(":", 1)[1])
            except Exception:
                return None
        return None

    def _on_click(self, event):
        self._mark_activity()
        try:
            self.focus_set()
        except Exception:
            pass
        target = self._click_target(event.x, event.y)
        if target == "btn_exit":
            self.close()
            return "break"
        if target == "btn_play":
            self._launch_selected()
            return "break"
        index = self._tile_index_from_tag(target)
        if index is not None and 0 <= index < len(self._games):
            if index != self._index:
                self._index = index
                self._ensure_visible(True)
                self._draw()
        return "break"

    def _on_double_click(self, event):
        target = self._click_target(event.x, event.y)
        index = self._tile_index_from_tag(target)
        if index is not None and 0 <= index < len(self._games):
            self._index = index
            self._ensure_visible(True)
            self._launch_selected()
        return "break"

    def _on_wheel(self, event):
        self._mark_activity()
        if self._metrics is None or not self._games:
            return "break"
        step = int(round(self._metrics["row_h"] * 0.75))
        delta = -1 if event.delta > 0 else 1
        self._scroll_to(self._target_scroll + delta * step, animate=True)
        return "break"

    def _on_motion(self, event):
        self._mark_activity()
        target = self._click_target(event.x, event.y)
        hover = target if target in ("btn_play", "btn_exit") else None
        if hover != self._hover_tag:
            self._hover_tag = hover
            try:
                self.canvas.configure(cursor="hand2" if target else "")
            except Exception:
                pass
            try:
                self.canvas.itemconfigure("btn_play_bg", fill=C.accent_hover if hover == "btn_play" else C.accent)
                self.canvas.itemconfigure("btn_exit_bg", fill=C.card_hover if hover == "btn_exit" else C.card)
            except Exception:
                pass
        elif target and not self._cursor_hidden:
            try:
                self.canvas.configure(cursor="hand2")
            except Exception:
                pass


def _load_cover_rounded(path, width, height, radius):
    """Загружает обложку, обрезает по размеру плитки и скругляет углы (Pillow)."""
    width = max(16, int(width))
    height = max(16, int(height))
    if HAS_PIL:
        try:
            image = Image.open(path)
            image.load()
            if image.mode not in ("RGB", "RGBA"):
                image = image.convert("RGB")
            resample = getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", 1))
            image = ImageOps.fit(image, (width, height), method=resample, centering=(0.5, 0.5))
            if image.mode == "RGBA":
                base = Image.new("RGB", image.size, C.card_alt)
                base.paste(image, mask=image.split()[3])
                image = base
            mask = Image.new("L", (width, height), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, width - 1, height - 1], radius=radius, fill=255)
            result = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            result.paste(image, (0, 0), mask)
            return ImageTk.PhotoImage(result)
        except Exception:
            pass
    try:
        photo = tk.PhotoImage(file=path)
        w = max(1, photo.width())
        h = max(1, photo.height())
        factor = max(1, int(math.ceil(w / float(width))), int(math.ceil(h / float(height))))
        if factor > 1:
            photo = photo.subsample(factor)
        return photo
    except Exception:
        return None
