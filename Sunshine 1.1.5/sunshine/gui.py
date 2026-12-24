"""Графический интерфейс Sunshine Launcher (Tkinter, совместим с Python 3.8 / Windows 7)."""

import datetime
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
import traceback
import urllib.parse
import uuid
import webbrowser
from pathlib import Path

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__
from .bigpicture import BigPictureWindow, normalize_title, plural_sources
from .catalog_page import CatalogPage
from .cover_service import clean_game_title, score_title
from .game_info import format_size_gb, requirements_preview
from .hydra_api import HydraApi, run_async as run_hydra_async
from .hydra_page import HydraPage
from .theme_css import EXAMPLE_CSS, apply_custom_css_file
from .sources import (
    CloudflareBlockedError,
    classify_link,
    classify_uri,
    decode_json_bytes,
    derive_source_name,
    extract_link,
    fetch_source_bytes,
    is_http_url,
    is_torrent_uri,
    looks_like_source_feed,
    now_text,
    parse_feed,
    parse_source_bytes,
)
from .source_catalog import (
    CATALOG,
    catalog_entry_for_url,
    catalog_installed_ids,
    catalog_source_url,
    canonical_source_url,
)
from .storage import LauncherStore, format_playtime
from .theme import C, font, init_styles
from .torrents import (
    GEOMETRY_RE,
    SourceError,
    TorrentEngine,
    detect_kind,
    display_name_for_source,
    download_torrent_file,
    find_game_executable,
    human_rate,
    human_size,
    open_external,
)
from .widgets import (
    ProgressBar,
    ScrollableFrame,
    make_button,
    make_checkbutton,
    make_entry,
    round_rect_points,
)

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

def log_message(store, text):
    """Пишет одну строку в launcher.log рядом с данными приложения."""
    try:
        path = Path(store.data_dir) / "launcher.log"
        with open(str(path), "a", encoding="utf-8") as fh:
            stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            fh.write("[{}] {}\n".format(stamp, text))
    except Exception:
        pass


def log_error(store, context, exc):
    """Пишет ошибку в launcher.log рядом с данными приложения."""
    try:
        path = Path(store.data_dir) / "launcher.log"
        with open(str(path), "a", encoding="utf-8") as fh:
            stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            fh.write("[{}] {}: {}\n{}\n".format(stamp, context, exc, traceback.format_exc()))
    except Exception:
        pass


def load_photo(path, max_width, max_height):
    """Загружает обложку: через Pillow (если есть) или штатным PhotoImage (PNG/GIF)."""
    if not path or not os.path.isfile(path):
        return None
    if HAS_PIL:
        try:
            image = Image.open(path)
            image.load()
            if image.mode not in ("RGB", "RGBA"):
                image = image.convert("RGB")
            resample = getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", 1))
            image.thumbnail((max_width, max_height), resample)
            return ImageTk.PhotoImage(image)
        except Exception:
            pass
    try:
        photo = tk.PhotoImage(file=path)
        width = max(1, photo.width())
        height = max(1, photo.height())
        factor = max(
            1,
            int(math.ceil(width / float(max_width))),
            int(math.ceil(height / float(max_height))),
        )
        if factor > 1:
            photo = photo.subsample(factor)
        return photo
    except Exception:
        return None


def load_cover_card(path, width, height, radius=18):
    """Обложка для карточки библиотеки: заполняет область и скругляет углы (Pillow)."""
    if not path or not os.path.isfile(path):
        return None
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
    return load_photo(path, width, height)


def shorten_path(path, limit=60):
    path = str(path or "")
    if len(path) <= limit:
        return path
    left = max(4, limit // 2 - 2)
    right = max(4, limit - left - 1)
    return path[:left] + "…" + path[-right:]


def engine_failure_reason(error, limit=0):
    """Короткая понятная причина, по которой libtorrent не загрузился."""
    error = (error or "").strip()
    if not error:
        text = "не найден"
    elif error.startswith("No module named"):
        text = "не установлен (pip install libtorrent)"
    else:
        text = "не загрузился: {}".format(error)
    if limit and len(text) > limit:
        text = text[:max(1, limit - 1)].rstrip() + "…"
    return text


def initials_for_title(title):
    words = [w for w in re.split(r"[\s\-_:.!]+", (title or "").strip()) if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def center_over(win, parent, width, height):
    """Ставит окно по центру родителя с поправкой на границы экрана."""
    try:
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
    except tk.TclError:
        sw, sh = 1366, 768
    width = min(width, max(320, sw - 20))
    height = min(height, max(240, sh - 80))
    try:
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
    except tk.TclError:
        px, py, pw, ph = 0, 0, sw, sh
    if pw <= 1 or ph <= 1:
        px, py, pw, ph = 0, 0, sw, sh
    x = px + (pw - width) // 2
    y = py + (ph - height) // 2
    x = max(0, min(x, sw - width - 8))
    y = max(0, min(y, sh - height - 48))
    win.geometry("{}x{}+{}+{}".format(width, height, x, y))


# --------------------------------------------------------------------- диалоги

class BaseDialog(tk.Toplevel):
    """Базовое модальное окно в стиле лаунчера."""

    def __init__(self, parent, title, min_width=560):
        super().__init__(parent)
        self.parent = parent
        self.result = None
        self.min_width = min_width
        self.title(title)
        self.configure(bg=C.bg)
        self.resizable(False, False)
        self.transient(parent)
        self.withdraw()
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _e: self.cancel())
        self.container = tk.Frame(self, bg=C.bg, padx=24, pady=20)
        self.container.pack(fill="both", expand=True)

    def add_header(self, title, subtitle=""):
        tk.Label(
            self.container, text=title, bg=C.bg, fg=C.text,
            font=font(16, "bold"), anchor="w", justify="left",
        ).pack(fill="x")
        if subtitle:
            tk.Label(
                self.container, text=subtitle, bg=C.bg, fg=C.muted,
                font=font(9), anchor="w", justify="left",
                wraplength=max(320, self.min_width - 56),
            ).pack(fill="x", pady=(5, 14))
        else:
            tk.Frame(self.container, bg=C.bg, height=12).pack()

    def show(self, focus=None):
        self.update_idletasks()
        width = max(self.min_width, self.winfo_reqwidth())
        height = self.winfo_reqheight()
        center_over(self, self.parent, width, height)
        self.deiconify()
        try:
            self.grab_set()
        except tk.TclError:
            pass
        if focus is not None:
            try:
                focus.focus_set()
            except tk.TclError:
                pass
        self.wait_window(self)
        return self.result

    def ok(self, result):
        self.result = result
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()


class AddGameDialog(BaseDialog):
    """Добавление или редактирование игры в библиотеке."""

    def __init__(self, parent, store, game=None):
        super().__init__(parent, "Редактировать игру" if game else "Добавить игру", min_width=640)
        self.store = store
        self.game = game
        self._selected_cover = None
        self._remove_cover = False

        self.add_header(
            "Редактировать игру" if game else "Добавить игру",
            "Укажите название и путь к исполняемому файлу. Остальные поля можно заполнить позже.",
        )

        form = tk.Frame(self.container, bg=C.bg)
        form.pack(fill="x")
        form.grid_columnconfigure(1, weight=1)

        self.title_var = tk.StringVar(value=(game or {}).get("title", ""))
        self.exe_var = tk.StringVar(value=(game or {}).get("exe", ""))
        self.args_var = tk.StringVar(value=(game or {}).get("args", ""))
        self.workdir_var = tk.StringVar(value=(game or {}).get("workdir", ""))
        self.collection_var = tk.StringVar(value=(game or {}).get("collection", ""))
        existing_cover = ""
        if game and game.get("cover"):
            existing_cover = game["cover"]
        self.cover_var = tk.StringVar(value=existing_cover or "не выбрана")

        row = 0
        self._form_label(form, "Название *", row)
        self.title_entry = make_entry(form, self.title_var, width=48)
        self.title_entry.grid(row=row, column=1, sticky="ew", pady=6)
        row += 1

        self._form_label(form, "Исполняемый файл *", row)
        exe_row = tk.Frame(form, bg=C.bg)
        exe_row.grid(row=row, column=1, sticky="ew", pady=6)
        self.exe_entry = make_entry(exe_row, self.exe_var)
        self.exe_entry.pack(side="left", fill="x", expand=True)
        make_button(exe_row, "Обзор…", self._browse_exe, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )
        row += 1

        self._form_label(form, "Аргументы запуска", row)
        self.args_entry = make_entry(form, self.args_var, width=48)
        self.args_entry.grid(row=row, column=1, sticky="ew", pady=6)
        row += 1

        self._form_label(form, "Рабочая папка", row)
        wd_row = tk.Frame(form, bg=C.bg)
        wd_row.grid(row=row, column=1, sticky="ew", pady=6)
        self.workdir_entry = make_entry(wd_row, self.workdir_var)
        self.workdir_entry.pack(side="left", fill="x", expand=True)
        make_button(wd_row, "Обзор…", self._browse_workdir, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )
        row += 1

        self._form_label(form, "Коллекция", row)
        self.collection_combo = ttk.Combobox(
            form, textvariable=self.collection_var, values=self.store.collections(),
            style="Sunshine.TCombobox", font=font(10), width=46,
        )
        self.collection_combo.grid(row=row, column=1, sticky="ew", pady=6)
        row += 1

        self._form_label(form, "Обложка", row)
        cover_row = tk.Frame(form, bg=C.bg)
        cover_row.grid(row=row, column=1, sticky="ew", pady=6)
        self.cover_entry = make_entry(cover_row, self.cover_var)
        self.cover_entry.configure(state="readonly")
        self.cover_entry.pack(side="left", fill="x", expand=True)
        make_button(cover_row, "Убрать", self._clear_cover, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )
        make_button(cover_row, "Выбрать…", self._browse_cover, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(6, 0)
        )
        row += 1

        self._form_label(form, "Описание", row)
        self.desc_text = tk.Text(
            form, height=4, width=48, bg=C.panel, fg=C.text, insertbackground=C.text,
            relief="flat", highlightthickness=1, highlightbackground=C.border,
            highlightcolor=C.accent, wrap="word", font=font(10), padx=8, pady=6,
        )
        self.desc_text.grid(row=row, column=1, sticky="ew", pady=6)
        if game and game.get("description"):
            self.desc_text.insert("1.0", game["description"])
        row += 1

        tk.Label(
            self.container,
            text="Коллекцию можно выбрать из списка или ввести новую. PNG и GIF работают без дополнительных "
                 "библиотек; JPG, BMP и WebP — если установлен Pillow.",
            bg=C.bg, fg=C.dim, font=font(8), anchor="w", justify="left",
            wraplength=max(320, self.min_width - 56),
        ).pack(fill="x", pady=(8, 0))

        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(16, 0))
        make_button(buttons, "Сохранить", self._submit, kind="primary", padx=18).pack(side="right")
        make_button(buttons, "Отмена", self.cancel, kind="secondary", padx=18).pack(side="right", padx=(0, 8))

        for widget in (self.title_entry, self.exe_entry, self.args_entry, self.workdir_entry):
            widget.bind("<Return>", lambda _e: self._submit())

    @staticmethod
    def _form_label(form, text, row):
        tk.Label(
            form, text=text, bg=C.bg, fg=C.muted, font=font(10),
            anchor="w", justify="left",
        ).grid(row=row, column=0, sticky="nw", padx=(0, 14), pady=(12, 6))

    def _browse_exe(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите исполняемый файл игры",
            filetypes=[
                ("Программы", "*.exe *.bat *.cmd *.com *.lnk"),
                ("Все файлы", "*.*"),
            ],
        )
        if not path:
            return
        path = os.path.abspath(path)
        self.exe_var.set(path)
        if not self.title_var.get().strip():
            self.title_var.set(os.path.splitext(os.path.basename(path))[0])

    def _browse_workdir(self):
        path = filedialog.askdirectory(parent=self, title="Выберите рабочую папку игры")
        if path:
            self.workdir_var.set(os.path.abspath(path))

    def _browse_cover(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите обложку игры",
            filetypes=[
                ("Изображения", "*.png *.gif *.jpg *.jpeg *.bmp *.webp"),
                ("Все файлы", "*.*"),
            ],
        )
        if not path:
            return
        self._selected_cover = os.path.abspath(path)
        self._remove_cover = False
        self.cover_var.set(os.path.basename(path))

    def _clear_cover(self):
        self._selected_cover = None
        self._remove_cover = True
        self.cover_var.set("не выбрана")

    def _submit(self):
        title = self.title_var.get().strip()
        if not title:
            messagebox.showerror("Не хватает данных", "Укажите название игры.", parent=self)
            self.title_entry.focus_set()
            return
        exe = self.exe_var.get().strip()
        if not exe:
            messagebox.showerror("Не хватает данных", "Укажите путь к исполняемому файлу игры.", parent=self)
            self.exe_entry.focus_set()
            return
        exe_abs = os.path.abspath(exe)
        same_as_old = bool(self.game and os.path.normcase(exe_abs) == os.path.normcase(self.game.get("exe", "")))
        if not os.path.isfile(exe_abs) and not same_as_old:
            messagebox.showerror(
                "Файл не найден",
                "Исполняемый файл не найден:\n{}\n\nПроверьте путь к игре.".format(exe_abs),
                parent=self,
            )
            self.exe_entry.focus_set()
            return

        workdir = self.workdir_var.get().strip()
        if workdir:
            workdir = os.path.abspath(workdir)
            if not os.path.isdir(workdir):
                messagebox.showerror(
                    "Папка не найдена",
                    "Рабочая папка не найдена:\n{}".format(workdir),
                    parent=self,
                )
                self.workdir_entry.focus_set()
                return

        self.ok({
            "title": title,
            "exe": exe_abs,
            "args": self.args_var.get().strip(),
            "workdir": workdir,
            "collection": self.collection_var.get().strip()[:60],
            "description": self.desc_text.get("1.0", "end-1c").strip(),
            "cover_source": self._selected_cover,
            "remove_cover": self._remove_cover,
        })


class GameDetailsDialog(BaseDialog):
    """Карточка игры в стиле Hydra: большая обложка, описание и действия."""

    def __init__(self, parent, store, game, is_running=False):
        super().__init__(parent, game.get("title", "Игра"), min_width=820)
        self.store = store
        self.game = game
        self._photo = None

        top = tk.Frame(self.container, bg=C.bg)
        top.pack(fill="x")

        cover_box = tk.Frame(top, bg=C.bg, width=200, height=270)
        cover_box.pack(side="left", anchor="n")
        cover_box.pack_propagate(False)
        photo = load_cover_card(store.cover_path(game), 200, 270, 20)
        if photo is not None:
            self._photo = photo
            tk.Label(cover_box, image=photo, bg=C.bg, bd=0).pack(fill="both", expand=True)
        else:
            holder = tk.Canvas(cover_box, width=200, height=270, bg=C.bg, highlightthickness=0, bd=0)
            holder.pack(fill="both", expand=True)
            holder.create_polygon(round_rect_points(0, 0, 200, 270, 20), smooth=True, fill=C.card_alt, outline="")
            holder.create_oval(120, -50, 250, 80, fill=C.accent_soft, outline="")
            holder.create_text(100, 130, text=initials_for_title(game.get("title", "")), fill=C.accent, font=font(48, "bold"))

        info = tk.Frame(top, bg=C.bg)
        info.pack(side="left", fill="both", expand=True, padx=(24, 0))
        tk.Label(
            info, text=game.get("title", "Без названия"), bg=C.bg, fg=C.text,
            font=font(21, "bold"), anchor="w", justify="left", wraplength=520,
        ).pack(anchor="w", fill="x")

        badges = tk.Frame(info, bg=C.bg)
        badges.pack(anchor="w", fill="x", pady=(10, 0))
        collection = (game.get("collection") or "").strip()
        if collection:
            tk.Label(
                badges, text=collection[:40], bg=C.accent_soft, fg=C.accent,
                font=font(9, "bold"), padx=10, pady=3,
            ).pack(side="left", padx=(0, 8))
        if game.get("favorite"):
            tk.Label(
                badges, text="В избранном", bg="#3d3420", fg=C.yellow,
                font=font(9, "bold"), padx=10, pady=3,
            ).pack(side="left", padx=(0, 8))
        if is_running:
            tk.Label(
                badges, text="Запущена сейчас", bg="#243d28", fg=C.green,
                font=font(9, "bold"), padx=10, pady=3,
            ).pack(side="left", padx=(0, 8))
        size_text = format_size_gb(((game.get("catalog_entry") or {}).get("file_size")) or "")
        if size_text:
            tk.Label(
                badges, text="Вес: {}".format(size_text), bg=C.card,
                fg=C.yellow, font=font(9, "bold"), padx=10, pady=3,
            ).pack(side="left", padx=(0, 8))
        playtime = int(game.get("playtime_seconds") or 0)
        if playtime > 0:
            tk.Label(
                badges, text="Наиграно: {}".format(format_playtime(playtime)), bg=C.card,
                fg=C.muted, font=font(9), padx=10, pady=3,
            ).pack(side="left", padx=(0, 8))

        description = (game.get("description") or "").strip() or "Описание не указано."
        tk.Label(
            info, text=description, bg=C.bg, fg=C.muted, font=font(10),
            anchor="w", justify="left", wraplength=540,
        ).pack(anchor="w", fill="x", pady=(16, 12))

        file_text = (
            "Файл: {}".format(shorten_path(game.get("exe", ""), 72))
            if (game.get("exe") or "").strip() else "Файл ещё не скачан — нажмите «Загрузить»"
        )
        tk.Label(
            info, text=file_text, bg=C.bg,
            fg=C.dim, font=font(9), anchor="w", justify="left",
        ).pack(anchor="w", fill="x")
        last_played = (game.get("last_played") or "").strip()
        meta = "Последний запуск: {}".format(last_played[:16]) if last_played else "Игра ещё не запускалась из лаунчера"
        tk.Label(info, text=meta, bg=C.bg, fg=C.dim, font=font(9), anchor="w").pack(anchor="w", fill="x", pady=(4, 0))

        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(22, 0))
        awaiting = not (game.get("exe") or "").strip()
        if awaiting:
            make_button(
                buttons, "↓  Загрузить", lambda: self.ok("download"), kind="primary", padx=28, pady=10, size=11,
            ).pack(side="left")
        else:
            make_button(
                buttons, "Играть", lambda: self.ok("play"), kind="primary", padx=28, pady=10, size=11,
            ).pack(side="left")
        fav_text = "Убрать из избранного" if game.get("favorite") else "В избранное"
        make_button(
            buttons, fav_text, lambda: self.ok("favorite"), kind="secondary", padx=14, pady=10,
        ).pack(side="left", padx=(10, 0))
        make_button(
            buttons, "Удалить", lambda: self.ok("delete"), kind="danger", padx=14, pady=10,
        ).pack(side="right")
        make_button(
            buttons, "Изменить", lambda: self.ok("edit"), kind="secondary", padx=14, pady=10,
        ).pack(side="right", padx=(0, 8))
        if not awaiting:
            make_button(
                buttons, "Папка", lambda: self.ok("folder"), kind="secondary", padx=14, pady=10,
            ).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda _e: self.ok("download" if awaiting else "play"))


class AddTorrentDialog(BaseDialog):
    """Добавление magnet-ссылки, ссылки на .torrent или локального .torrent."""

    def __init__(self, parent, store, engine_available, initial_source="", initial_name=""):
        super().__init__(parent, "Добавить торрент", min_width=660)
        self.store = store
        self.engine_available = engine_available

        self.add_header(
            "Добавить торрент",
            "Вставьте magnet-ссылку или прямую ссылку на .torrent, либо выберите файл .torrent на диске.",
        )

        form = tk.Frame(self.container, bg=C.bg)
        form.pack(fill="x")
        form.grid_columnconfigure(1, weight=1)

        self.link_var = tk.StringVar(value=initial_source or "")
        self.name_var = tk.StringVar(value=initial_name or "")
        self.folder_var = tk.StringVar(value=store.settings.get("download_dir", ""))
        self.auto_add_var = tk.BooleanVar(value=bool(store.settings.get("auto_add_downloads", True)))

        self._label(form, "Ссылка или файл *", 0)
        link_row = tk.Frame(form, bg=C.bg)
        link_row.grid(row=0, column=1, sticky="ew", pady=6)
        self.link_entry = make_entry(link_row, self.link_var)
        self.link_entry.pack(side="left", fill="x", expand=True)
        make_button(link_row, "Выбрать .torrent…", self._browse_torrent, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )

        tk.Label(
            form, text="magnet:?xt=urn:btih:…  ·  https://example.org/game.torrent  ·  D:\\Downloads\\game.torrent",
            bg=C.bg, fg=C.dim, font=font(8), anchor="w", justify="left",
        ).grid(row=1, column=1, sticky="w", pady=(0, 4))

        self._label(form, "Название", 2)
        self.name_entry = make_entry(form, self.name_var, width=48)
        self.name_entry.grid(row=2, column=1, sticky="ew", pady=6)
        tk.Label(
            form, text="Необязательно — если оставить пустым, название возьмётся из ссылки или файла.",
            bg=C.bg, fg=C.dim, font=font(8), anchor="w", justify="left",
        ).grid(row=3, column=1, sticky="w", pady=(0, 4))

        self._label(form, "Папка загрузки *", 4)
        folder_row = tk.Frame(form, bg=C.bg)
        folder_row.grid(row=4, column=1, sticky="ew", pady=6)
        self.folder_entry = make_entry(folder_row, self.folder_var)
        self.folder_entry.pack(side="left", fill="x", expand=True)
        make_button(folder_row, "Обзор…", self._browse_folder, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )

        make_checkbutton(
            self.container,
            "Добавить игру в библиотеку после завершения загрузки",
            self.auto_add_var,
            bg=C.bg,
        ).pack(fill="x", pady=(14, 6))

        if engine_available:
            note = "libtorrent подключён: загрузка пойдёт внутри лаунчера."
            note_color = C.green
        else:
            note = (
                "libtorrent не найден: ссылка откроется во внешнем торрент-клиенте. "
                "После скачивания игру можно импортировать из папки."
            )
            note_color = C.yellow
        tk.Label(
            self.container, text=note, bg=C.bg, fg=note_color, font=font(9),
            anchor="w", justify="left", wraplength=max(320, self.min_width - 56),
        ).pack(fill="x", pady=(2, 0))

        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(16, 0))
        make_button(buttons, "Добавить загрузку", self._submit, kind="primary", padx=18).pack(side="right")
        make_button(buttons, "Отмена", self.cancel, kind="secondary", padx=18).pack(side="right", padx=(0, 8))

        for widget in (self.link_entry, self.name_entry, self.folder_entry):
            widget.bind("<Return>", lambda _e: self._submit())

    @staticmethod
    def _label(form, text, row):
        tk.Label(
            form, text=text, bg=C.bg, fg=C.muted, font=font(10),
            anchor="w", justify="left",
        ).grid(row=row, column=0, sticky="nw", padx=(0, 14), pady=(12, 6))

    def _browse_torrent(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите файл .torrent",
            filetypes=[("Торрент-файлы", "*.torrent"), ("Все файлы", "*.*")],
        )
        if path:
            self.link_var.set(os.path.abspath(path))

    def _browse_folder(self):
        initial = self.folder_var.get().strip()
        if not os.path.isdir(initial):
            initial = os.path.expanduser("~")
        path = filedialog.askdirectory(parent=self, title="Выберите папку для загрузки", initialdir=initial)
        if path:
            self.folder_var.set(os.path.abspath(path))

    def _submit(self):
        source = self.link_var.get().strip()
        kind = detect_kind(source)
        if kind is None:
            messagebox.showerror(
                "Проверьте ссылку",
                "Введите magnet-ссылку, ссылку http(s) на .torrent\nили выберите существующий файл .torrent.",
                parent=self,
            )
            self.link_entry.focus_set()
            return
        if kind == "torrent":
            source = os.path.abspath(source)
        folder = self.folder_var.get().strip()
        if not folder:
            messagebox.showerror("Не указана папка", "Укажите папку для загрузки.", parent=self)
            self.folder_entry.focus_set()
            return
        folder = os.path.abspath(os.path.expanduser(folder))
        name = self.name_var.get().strip() or display_name_for_source(source, kind)
        self.ok({
            "source": source,
            "kind": kind,
            "name": name,
            "save_path": folder,
            "auto_add": bool(self.auto_add_var.get()),
        })


class SourceCatalogDialog(BaseDialog):
    """Встроенный каталог публичных источников — как Explore Sources в Hydra Launcher."""

    def __init__(self, parent, store, on_install):
        super().__init__(parent, "Каталог источников", min_width=760)
        self.store = store
        self.on_install = on_install
        self.count_var = tk.StringVar()
        self.add_header(
            "Каталог источников",
            "Публичные JSON-источники Hydra Launcher — подключение в один клик. "
            "Если hydralinks.cloud закрыт Cloudflare, автоматически используется публичное зеркало.",
        )
        tk.Label(
            self.container, textvariable=self.count_var, bg=C.bg, fg=C.muted, font=font(9), anchor="w",
        ).pack(fill="x", pady=(0, 8))
        self.scroll = ScrollableFrame(self.container, bg=C.bg)
        try:
            self.scroll.canvas.configure(height=400)
        except Exception:
            pass
        self.scroll.pack(fill="both", expand=True)
        self._build_rows()
        bottom = tk.Frame(self.container, bg=C.bg)
        bottom.pack(fill="x", pady=(12, 0))
        make_button(bottom, "Закрыть", self.cancel, kind="secondary", padx=18).pack(side="right")
        make_button(
            bottom, "Открыть страницу Sources", self._open_sources, kind="primary", padx=16,
        ).pack(side="right", padx=(0, 8))

    def _open_sources(self):
        self.ok("sources")

    def _build_rows(self):
        for child in self.scroll.body.winfo_children():
            child.destroy()
        installed = catalog_installed_ids(self.store.sources)
        self.count_var.set("Подключено источников: {} из {}".format(len(installed), len(CATALOG)))
        for entry in CATALOG:
            card = tk.Frame(
                self.scroll.body, bg=C.card, highlightthickness=1, highlightbackground=C.border,
                padx=14, pady=10,
            )
            card.pack(fill="x", pady=(0, 8))
            right = tk.Frame(card, bg=C.card)
            right.pack(side="right", padx=(12, 0))
            if entry["id"] in installed:
                tk.Label(
                    right, text="✓ Установлен", bg=C.card, fg=C.green, font=font(9, "bold"),
                ).pack(anchor="e", pady=6)
            else:
                make_button(
                    right, "Установить", lambda e=entry: self._install(e),
                    kind="primary", size=9, padx=16, pady=6,
                ).pack(anchor="e")
            left = tk.Frame(card, bg=C.card)
            left.pack(side="left", fill="x", expand=True)
            tk.Label(
                left, text=entry["name"], bg=C.card, fg=C.text, font=font(11, "bold"), anchor="w",
            ).pack(anchor="w")
            tk.Label(
                left, text=entry["description"], bg=C.card, fg=C.muted, font=font(9),
                anchor="w", justify="left", wraplength=430,
            ).pack(anchor="w", pady=(2, 0))

    def _install(self, entry):
        try:
            source = self.on_install(entry)
        except Exception as exc:
            messagebox.showerror("Не удалось подключить источник", str(exc), parent=self)
            return
        if source is not None:
            self._build_rows()


class AddSourceDialog(BaseDialog):
    """Добавление JSON-источника загрузок (формат Hydra download sources)."""

    def __init__(self, parent, store):
        super().__init__(parent, "Добавить JSON-источник", min_width=680)
        self.store = store
        self.add_header(
            "Добавить JSON-источник",
            "Укажите ссылку http(s) на JSON-файл или выберите JSON-файл на диске. "
            "Формат совместим с Download Sources из Hydra Launcher.",
        )

        form = tk.Frame(self.container, bg=C.bg)
        form.pack(fill="x")
        form.grid_columnconfigure(1, weight=1)

        self.location_var = tk.StringVar()
        self.name_var = tk.StringVar()

        tk.Label(form, text="Ссылка на JSON или файл *", bg=C.bg, fg=C.muted, font=font(10)).grid(
            row=0, column=0, sticky="nw", padx=(0, 14), pady=(12, 6)
        )
        loc_row = tk.Frame(form, bg=C.bg)
        loc_row.grid(row=0, column=1, sticky="ew", pady=6)
        self.location_entry = make_entry(loc_row, self.location_var)
        self.location_entry.pack(side="left", fill="x", expand=True)
        make_button(loc_row, "Выбрать .json…", self._browse_json, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )

        tk.Label(form, text="Название", bg=C.bg, fg=C.muted, font=font(10)).grid(
            row=1, column=0, sticky="w", padx=(0, 14), pady=6
        )
        self.name_entry = make_entry(form, self.name_var, width=48)
        self.name_entry.grid(row=1, column=1, sticky="ew", pady=6)
        tk.Label(
            form, text="Необязательно — если пусто, имя возьмётся из поля \"name\" внутри JSON или из адреса.",
            bg=C.bg, fg=C.dim, font=font(8), anchor="w", justify="left",
        ).grid(row=2, column=1, sticky="w", pady=(0, 6))

        example = (
            "{\n"
            "  \"name\": \"Мой источник\",\n"
            "  \"downloads\": [\n"
            "    { \"title\": \"Название игры\",\n"
            "      \"uris\": [\"magnet:?xt=urn:btih:...\"],\n"
            "      \"uploadDate\": \"2026-01-01T00:00:00.000Z\",\n"
            "      \"fileSize\": \"1.50 GB\" }\n"
            "  ]\n"
            "}"
        )
        tk.Label(
            self.container, text=example, bg=C.panel, fg=C.muted, font=font(8),
            anchor="w", justify="left", padx=12, pady=10,
        ).pack(fill="x", pady=(8, 0))

        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(16, 0))
        make_button(buttons, "Добавить источник", self._submit, kind="primary", padx=18).pack(side="right")
        make_button(buttons, "Отмена", self.cancel, kind="secondary", padx=18).pack(side="right", padx=(0, 8))

        self.location_entry.bind("<Return>", lambda _e: self._submit())
        self.name_entry.bind("<Return>", lambda _e: self._submit())

    def _browse_json(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите JSON-источник",
            filetypes=[("JSON-файлы", "*.json"), ("Все файлы", "*.*")],
        )
        if path:
            self.location_var.set(os.path.abspath(path))

    def _submit(self):
        location = self.location_var.get().strip()
        if not location:
            messagebox.showerror("Не указан источник", "Введите ссылку на JSON или выберите JSON-файл.", parent=self)
            self.location_entry.focus_set()
            return
        if is_http_url(location):
            kind = "url"
        else:
            location = os.path.abspath(os.path.expanduser(location))
            if not os.path.isfile(location):
                messagebox.showerror(
                    "Файл не найден",
                    "Не удалось найти JSON-файл:\n{}\n\nУкажите ссылку http(s)://… или выберите существующий файл.".format(location),
                    parent=self,
                )
                self.location_entry.focus_set()
                return
            kind = "file"
        name = self.name_var.get().strip() or derive_source_name(location, kind)
        self.ok({"location": location, "kind": kind, "name": name})


class GameDetailsSectionsMixin(object):
    """Общие блоки карточки игры: скриншоты геймплея и системные требования."""

    SHOT_W = 134
    SHOT_H = 76
    SHOT_COUNT = 3

    def _init_details_state(self):
        self._details = {}
        self._shot_photos = []
        self._preview_photo = None
        self._shots_frame = None
        self._req_frame = None
        self._description_label = None
        self._description_from_entry = True

    def _build_details_section(self, parent, top_pad=(10, 6)):
        tk.Frame(parent, bg=C.border, height=1).pack(fill="x", pady=top_pad)
        details_box = tk.Frame(parent, bg=C.bg)
        details_box.pack(fill="x")
        shots_col = tk.Frame(details_box, bg=C.bg)
        shots_col.pack(side="left", anchor="n", padx=(0, 18))
        tk.Label(
            shots_col, text="Скриншоты геймплея", bg=C.bg, fg=C.text, font=font(9, "bold"), anchor="w",
        ).pack(anchor="w", fill="x", pady=(0, 4))
        shots_width = self.SHOT_W * self.SHOT_COUNT + 8 * (self.SHOT_COUNT - 1)
        self._shots_frame = tk.Frame(shots_col, bg=C.bg, width=shots_width)
        self._shots_frame.pack(anchor="w")
        req_col = tk.Frame(details_box, bg=C.bg)
        req_col.pack(side="left", fill="both", expand=True)
        tk.Label(
            req_col, text="Системные требования", bg=C.bg, fg=C.text, font=font(9, "bold"), anchor="w",
        ).pack(anchor="w", fill="x", pady=(0, 4))
        self._req_frame = tk.Frame(req_col, bg=C.bg)
        self._req_frame.pack(fill="x", anchor="w")

    def _fit_content(self):
        try:
            if not self.winfo_exists() or not self.winfo_viewable():
                return
            self.update_idletasks()
            width = max(self.min_width, self.winfo_reqwidth())
            height = self.winfo_reqheight()
            center_over(self, self.parent, width, height)
        except Exception:
            pass

    def _apply_details_ui(self):
        if hasattr(self, "_render_size"):
            self._render_size()
        self._render_screenshots()
        self._render_requirements()
        if not self._description_from_entry and self._description_label is not None:
            try:
                if self._description_label.winfo_exists():
                    text = (self._details.get("description") or "").strip()
                    if text:
                        if len(text) > 420:
                            text = text[:417].rstrip() + "…"
                        self._description_label.configure(text=text)
            except Exception:
                pass
        try:
            self.after_idle(self._fit_content)
        except Exception:
            pass

    def _render_screenshots(self):
        frame = self._shots_frame
        if frame is None:
            return
        try:
            if not frame.winfo_exists():
                return
            for child in frame.winfo_children():
                child.destroy()
        except Exception:
            return
        self._shot_photos = []
        details = self._details or {}
        shots = list(details.get("screenshots") or [])
        if not shots:
            text = "Скриншоты не найдены" if details.get("loaded") else "Загрузка скриншотов…"
            tk.Label(frame, text=text, bg=C.bg, fg=C.dim, font=font(9), anchor="w").pack(anchor="w", pady=(4, 0))
            return
        count = min(self.SHOT_COUNT, len(shots))
        for index, shot in enumerate(shots[:count]):
            thumb = (shot.get("thumb") or shot.get("full") or "").strip()
            full = (shot.get("full") or thumb).strip()
            canvas = tk.Canvas(
                frame, width=self.SHOT_W, height=self.SHOT_H, bg=C.bg,
                highlightthickness=0, bd=0, cursor="hand2",
            )
            canvas.pack(side="left", padx=(0, 8 if index < count - 1 else 0))
            self._draw_screenshot(canvas, None)
            if full:
                canvas.bind("<Button-1>", lambda _e, url=full: self._open_screenshot(url))
            self._load_screenshot(canvas, thumb)

    def _draw_screenshot(self, canvas, photo, hover=False):
        try:
            if not canvas.winfo_exists():
                return
            canvas.delete("all")
            w, h = self.SHOT_W, self.SHOT_H
            if photo is not None:
                canvas.create_image(w // 2, h // 2, image=photo)
            else:
                canvas.create_polygon(
                    round_rect_points(0, 0, w, h, 10), smooth=True, fill=C.card_alt, outline="",
                )
                canvas.create_text(w // 2, h // 2, text="…", fill=C.dim, font=font(12, "bold"))
            if hover and photo is not None:
                canvas.create_polygon(
                    round_rect_points(1, 1, w - 1, h - 1, 9), smooth=True, outline=C.accent, width=2, fill="",
                )
        except tk.TclError:
            pass

    def _load_screenshot(self, canvas, url):
        url = (url or "").strip()
        if not url:
            return

        def on_loaded(loaded):
            if loaded is None:
                return
            try:
                if not canvas.winfo_exists():
                    return
            except Exception:
                return
            self._shot_photos.append(loaded)
            self._draw_screenshot(canvas, loaded)
            canvas.bind("<Enter>", lambda _e, c=canvas, ph=loaded: self._draw_screenshot(c, ph, True))
            canvas.bind("<Leave>", lambda _e, c=canvas, ph=loaded: self._draw_screenshot(c, ph, False))

        try:
            photo = self.app.catalog_page.request_image(url, self.SHOT_W, self.SHOT_H, 10, on_loaded)
        except Exception:
            photo = None
        if photo is not None:
            self._shot_photos.append(photo)
            self._draw_screenshot(canvas, photo)
            canvas.bind("<Enter>", lambda _e, c=canvas, ph=photo: self._draw_screenshot(c, ph, True))
            canvas.bind("<Leave>", lambda _e, c=canvas, ph=photo: self._draw_screenshot(c, ph, False))

    def _open_screenshot(self, url):
        try:
            top = tk.Toplevel(self)
        except Exception:
            return
        top.title("Скриншот · {}".format((self.entry or {}).get("title") or "Игра"))
        top.configure(bg=C.bg)
        top.transient(self)
        top.resizable(False, False)
        preview_w, preview_h = 800, 450
        canvas = tk.Canvas(top, width=preview_w, height=preview_h, bg=C.card, highlightthickness=0, bd=0)
        canvas.pack(padx=12, pady=12)
        canvas.create_text(preview_w // 2, preview_h // 2, text="Загрузка…", fill=C.muted, font=font(10))
        top.bind("<Escape>", lambda _e: top.destroy())
        canvas.bind("<Button-1>", lambda _e: top.destroy())

        def show(photo):
            if photo is None:
                return
            try:
                if not canvas.winfo_exists():
                    return
                self._preview_photo = photo
                canvas.delete("all")
                canvas.create_image(preview_w // 2, preview_h // 2, image=photo)
            except Exception:
                pass

        try:
            photo = self.app.catalog_page.request_image(url, preview_w, preview_h, 12, show)
        except Exception:
            photo = None
        if photo is not None:
            show(photo)
        try:
            top.update_idletasks()
            center_over(top, self, preview_w + 24, preview_h + 24)
        except Exception:
            pass
        try:
            top.grab_set()
        except Exception:
            pass

    def _render_requirements(self):
        frame = self._req_frame
        if frame is None:
            return
        try:
            if not frame.winfo_exists():
                return
            for child in frame.winfo_children():
                child.destroy()
        except Exception:
            return
        details = self._details or {}
        req = details.get("requirements") or {}
        minimum = requirements_preview(req, "minimum")
        recommended = requirements_preview(req, "recommended")
        if not minimum and not recommended:
            text = "Системные требования не указаны" if details.get("loaded") else "Загрузка системных требований…"
            tk.Label(frame, text=text, bg=C.bg, fg=C.dim, font=font(9), anchor="w").pack(anchor="w", pady=(4, 0))
            return
        if minimum:
            tk.Label(
                frame, text="Минимальные", bg=C.bg, fg=C.accent, font=font(8, "bold"), anchor="w",
            ).pack(anchor="w", fill="x")
            tk.Label(
                frame, text="\n".join(minimum), bg=C.bg, fg=C.muted, font=font(8),
                anchor="w", justify="left", wraplength=380,
            ).pack(anchor="w", fill="x", pady=(1, 3 if recommended else 0))
        if recommended:
            tk.Label(
                frame, text="Рекомендуемые", bg=C.bg, fg=C.accent, font=font(8, "bold"), anchor="w",
            ).pack(anchor="w", fill="x")
            tk.Label(
                frame, text="\n".join(recommended), bg=C.bg, fg=C.muted, font=font(8),
                anchor="w", justify="left", wraplength=380,
            ).pack(anchor="w", fill="x", pady=(1, 0))


def _format_hydra_count(value):
    try:
        return "{:,}".format(int(value)).replace(",", " ")
    except Exception:
        return str(value or 0)


class CatalogGameDialog(GameDetailsSectionsMixin, BaseDialog):
    """Карточка игры из «Каталога»: обложка, вес, скриншоты, требования и действия."""

    COVER_W = 190
    COVER_H = 280

    def __init__(self, parent, app, entry):
        super().__init__(parent, "Карточка игры", min_width=880)
        self.app = app
        self.entry = entry
        self._photo = None
        self._cover_canvas = None
        self._size_label = None
        self._hydra_row = None
        self._hydra_label = None
        self._hydra_button = None
        self._hydra_req = 0
        self._init_details_state()
        self._build()

    def _library_game(self):
        try:
            return self.app._find_library_game_by_title(self.entry.get("title") or "")
        except Exception:
            return None

    def _build(self):
        for child in self.container.winfo_children():
            child.destroy()
        entry = self.entry
        self._hydra_req = getattr(self, "_hydra_req", 0) + 1
        game = self._library_game()
        installed = bool(game and (game.get("exe") or "").strip() and os.path.isfile(game.get("exe")))
        in_library = game is not None
        sources = entry.get("sources") or []

        subtitle = [plural_sources(entry.get("source_count") or len(sources))]
        if entry.get("file_size"):
            subtitle.append(format_size_gb(entry["file_size"]))
        if entry.get("upload_date"):
            subtitle.append(str(entry["upload_date"])[:10])
        if sources:
            subtitle.append("Источники: " + ", ".join(sources[:4]) + ("…" if len(sources) > 4 else ""))
        self.add_header(entry.get("title") or "Без названия", "  ·  ".join(subtitle))

        body = tk.Frame(self.container, bg=C.bg)
        body.pack(fill="both", expand=True, pady=(8, 0))

        left = tk.Frame(body, bg=C.bg)
        left.pack(side="left", anchor="n", padx=(0, 20))
        self._cover_canvas = tk.Canvas(
            left, width=self.COVER_W, height=self.COVER_H, bg=C.bg, highlightthickness=0, bd=0,
        )
        self._cover_canvas.pack()
        self._photo = None
        self._draw_cover(None)

        def apply_photo(photo):
            if photo is None:
                return
            try:
                if self._cover_canvas is not None and self._cover_canvas.winfo_exists():
                    self._photo = photo
                    self._draw_cover(photo)
            except Exception:
                pass

        photo = None
        try:
            photo = self.app.catalog_page.request_cover(
                entry, self.COVER_W, self.COVER_H, 18, apply_photo,
            )
        except Exception:
            photo = None
        if photo is not None:
            self._photo = photo
            self._draw_cover(photo)

        right = tk.Frame(body, bg=C.bg)
        right.pack(side="left", fill="both", expand=True)

        if installed:
            status_text, status_color = "✓ В библиотеке · игра готова к запуску", C.green
        elif in_library:
            status_text, status_color = "В библиотеке · ожидает загрузки", C.yellow
        else:
            status_text, status_color = (
                "Сначала добавьте игру в библиотеку — после этого откроется скачивание и запуск", C.accent,
            )
        tk.Label(
            right, text=status_text, bg=C.bg, fg=status_color, font=font(10, "bold"),
            anchor="w", justify="left", wraplength=600,
        ).pack(anchor="w", fill="x")

        self._size_label = tk.Label(
            right, text="", bg=C.bg, fg=C.yellow, font=font(9, "bold"),
            anchor="w", justify="left", wraplength=520,
        )
        self._size_label.pack(anchor="w", fill="x", pady=(5, 0))

        # Строка официального каталога Hydra (подгружается в фоне).
        self._hydra_row = tk.Frame(right, bg=C.bg)
        self._hydra_row.pack(anchor="w", fill="x", pady=(4, 0))
        self._hydra_label = tk.Label(
            self._hydra_row, text="Поиск в официальном каталоге Hydra…", bg=C.bg, fg=C.dim,
            font=font(8), anchor="w", justify="left", wraplength=520,
        )
        self._hydra_label.pack(side="left")
        self._hydra_button = None

        description = (entry.get("description") or "").strip()
        if not description and game:
            description = (game.get("description") or "").strip()
        self._description_from_entry = bool(description)
        if not description:
            description = "Описание не указано."
        if len(description) > 420:
            description = description[:417].rstrip() + "…"
        self._description_label = tk.Label(
            right, text=description, bg=C.bg, fg=C.muted, font=font(9),
            anchor="w", justify="left", wraplength=520,
        )
        self._description_label.pack(anchor="w", fill="x", pady=(10, 8))

        info_lines = ["Ссылок для скачивания: {}".format(len(entry.get("uris") or []))]
        if installed:
            info_lines.append("Файл: {}".format(shorten_path(game.get("exe", ""), 70)))
        elif in_library:
            info_lines.append("Нажмите «Скачать», выберите ссылку — после загрузки игра появится в библиотеке и её можно будет запустить.")
        else:
            info_lines.append("Кнопка «Скачать» станет доступна после добавления игры в библиотеку.")
        tk.Label(
            right, text="\n".join(info_lines), bg=C.bg, fg=C.dim, font=font(8),
            anchor="w", justify="left", wraplength=520,
        ).pack(anchor="w", fill="x", pady=(0, 10))

        buttons = tk.Frame(right, bg=C.bg)
        buttons.pack(anchor="w", fill="x", pady=(4, 0))
        if not in_library:
            make_button(
                buttons, "＋  Добавить в библиотеку", self._add_to_library,
                kind="primary", padx=16, pady=8,
            ).pack(side="left")
            make_button(buttons, "Закрыть", self.cancel, kind="secondary", padx=14, pady=8).pack(
                side="left", padx=(8, 0)
            )
        else:
            if installed:
                make_button(buttons, "▶  Играть", self._play, kind="primary", padx=18, pady=8).pack(side="left")
                make_button(
                    buttons, "Скачать ещё раз", self._download, kind="secondary", padx=14, pady=8,
                ).pack(side="left", padx=(8, 0))
            else:
                make_button(buttons, "↓  Скачать", self._download, kind="primary", padx=18, pady=8).pack(side="left")
            make_button(
                buttons, "Показать в библиотеке", self._show_in_library,
                kind="secondary", padx=14, pady=8,
            ).pack(side="left", padx=(8, 0))
            make_button(buttons, "Закрыть", self.cancel, kind="secondary", padx=14, pady=8).pack(
                side="left", padx=(8, 0)
            )

        # Подробности: скриншоты геймплея и системные требования.
        self._build_details_section(self.container)

        self._details = {}
        self._shot_photos = []
        self._render_size()
        self._render_screenshots()
        self._render_requirements()

        def apply_details(details):
            try:
                if not self.winfo_exists():
                    return
            except Exception:
                return
            self._details = details or {}
            self._apply_details_ui()

        try:
            details = self.app.catalog_page.request_details(entry, apply_details)
        except Exception:
            details = None
        if details is not None:
            self._details = details
            self._apply_details_ui()
        self._load_hydra_summary()

    def _load_hydra_summary(self):
        api = getattr(self.app, "hydra_api", None)
        if api is None:
            try:
                self._hydra_row.pack_forget()
            except Exception:
                pass
            return
        self._hydra_req += 1
        req = self._hydra_req
        title = self.entry.get("title") or ""

        def done(result, error):
            self._on_hydra_summary(result, error, req)

        try:
            run_hydra_async(self, lambda: api.find_game(title), done)
        except Exception:
            pass

    def _on_hydra_summary(self, result, error, req):
        if req != getattr(self, "_hydra_req", 0):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        label = self._hydra_label
        if label is None or not label.winfo_exists():
            return
        if error or not result:
            label.configure(text="В официальном каталоге Hydra не найдено", fg=C.dim)
            return
        stats = result.get("stats") or {}
        parts = []
        if stats.get("average_score"):
            parts.append("★ {:.1f}".format(float(stats["average_score"])))
        if stats.get("download_count"):
            parts.append("{} загрузок".format(_format_hydra_count(stats["download_count"])))
        genres = result.get("genres") or []
        if genres:
            parts.append(", ".join(genres[:2]))
        if result.get("release_year"):
            parts.append(str(result["release_year"]))
        text = "В каталоге Hydra" + ("  ·  " + "  ·  ".join(parts) if parts else "")
        label.configure(text=text, fg=C.accent)
        url = result.get("hydra_url") or ""
        if url and self._hydra_button is None:
            try:
                self._hydra_button = make_button(
                    self._hydra_row, "Открыть", lambda u=url: webbrowser.open(u),
                    kind="secondary", size=8, padx=8, pady=3,
                )
                self._hydra_button.pack(side="left", padx=(8, 0))
                self.after_idle(self._fit_content)
            except Exception:
                pass

    def _render_size(self):
        label = self._size_label
        if label is None:
            return
        try:
            if not label.winfo_exists():
                return
        except Exception:
            return
        entry_size = format_size_gb(self.entry.get("file_size") or "")
        steam_size = (self._details or {}).get("storage") or ""
        if entry_size:
            text = "Вес игры: {}".format(entry_size)
        elif steam_size:
            text = "Вес игры: ~{} (по данным Steam)".format(steam_size)
        else:
            text = "Вес игры: не указан"
        try:
            label.configure(text=text, fg=C.yellow if (entry_size or steam_size) else C.dim)
        except Exception:
            pass

    def _draw_cover(self, photo):
        canvas = self._cover_canvas
        if canvas is None:
            return
        try:
            canvas.delete("all")
            w, h = self.COVER_W, self.COVER_H
            if photo is not None:
                canvas.create_image(w // 2, h // 2, image=photo)
            else:
                canvas.create_polygon(
                    round_rect_points(0, 0, w, h, 18), smooth=True, fill=C.card_alt, outline="",
                )
                canvas.create_text(
                    w // 2, h // 2 - 6, text=initials_for_title(self.entry.get("title", "")),
                    fill=C.accent, font=font(42, "bold"),
                )
            count = self.entry.get("source_count") or len(self.entry.get("sources") or [])
            badge = "{} ист.".format(count)
            badge_w = 46 if count < 10 else 56
            canvas.create_polygon(
                round_rect_points(10, 10, 10 + badge_w, 32, 11), smooth=True, fill=C.accent_soft, outline="",
            )
            canvas.create_text(10 + badge_w / 2.0, 21, text=badge, fill=C.accent, font=font(8, "bold"))
            size_text = format_size_gb(self.entry.get("file_size") or "")
            if size_text:
                size_font = font(8, "bold")
                try:
                    text_w = tkfont.Font(font=size_font).measure(size_text)
                except Exception:
                    text_w = 8 * len(size_text)
                size_w = min(w - 20, max(46, text_w + 18))
                y1 = h - 32
                canvas.create_polygon(
                    round_rect_points(10, y1, 10 + size_w, y1 + 22, 11), smooth=True,
                    fill="#10161d", outline=C.border,
                )
                canvas.create_text(
                    10 + size_w / 2.0, y1 + 11, text=size_text, fill=C.yellow, font=size_font,
                )
        except tk.TclError:
            pass

    def _add_to_library(self):
        try:
            self.app.add_catalog_game_to_library(self.entry)
        except Exception as exc:
            messagebox.showerror("Не удалось добавить в библиотеку", str(exc), parent=self)
            return
        self._build()
        try:
            self.after_idle(self._fit_content)
        except Exception:
            pass

    def _download(self):
        self.ok({"action": "download"})

    def _play(self):
        game = self._library_game()
        if game is not None:
            self.ok({"action": "play", "game_id": game["id"]})
        else:
            self._build()

    def _show_in_library(self):
        self.ok({"action": "library"})


class HydraGameDialog(GameDetailsSectionsMixin, BaseDialog):
    """Карточка игры официального каталога Hydra: арты, рейтинг, Sources и Steam-детали."""

    COVER_W = 190
    COVER_H = 280

    def __init__(self, parent, app, game):
        title = (game or {}).get("title") or "Игра"
        super().__init__(parent, title, min_width=880)
        self.app = app
        self.game = dict(game or {})
        self.entry = {
            "title": self.game.get("title") or "",
            "description": "",
            "file_size": "",
            "uris": [],
            "sources": [],
        }
        self._matched_entry = None
        self._library_game = None
        self._cover_canvas = None
        self._photo = None
        self._hydra_details = None
        self._hydra_stats = None
        self._size_label = None
        self._status_label = None
        self._meta_label = None
        self._hydra_req = 0
        self._init_details_state()
        self._build()

    def _build(self):
        for child in self.container.winfo_children():
            child.destroy()
        self._hydra_req = getattr(self, "_hydra_req", 0) + 1
        game = self.game
        title = game.get("title") or "Без названия"
        try:
            self._matched_entry = self.app.find_catalog_entry_by_title(title)
        except Exception:
            self._matched_entry = None
        try:
            self._library_game = self.app._find_library_game_by_title(title)
        except Exception:
            self._library_game = None
        if self._matched_entry:
            if not self.entry.get("file_size"):
                self.entry["file_size"] = self._matched_entry.get("file_size") or ""
            if not self.entry.get("description"):
                self.entry["description"] = self._matched_entry.get("description") or ""
            self.entry["sources"] = list(self._matched_entry.get("sources") or [])
            self.entry["uris"] = list(self._matched_entry.get("uris") or [])
        shop = (game.get("shop") or "steam").strip() or "steam"
        subtitle_parts = ["Официальный каталог Hydra", shop.capitalize()]
        if game.get("release_year"):
            subtitle_parts.append(str(game["release_year"]))
        if self._matched_entry:
            subtitle_parts.append("есть в Sources")
        self.add_header(title, "  ·  ".join(subtitle_parts))

        body = tk.Frame(self.container, bg=C.bg)
        body.pack(fill="both", expand=True, pady=(8, 0))

        left = tk.Frame(body, bg=C.bg)
        left.pack(side="left", anchor="n", padx=(0, 20))
        self._cover_canvas = tk.Canvas(
            left, width=self.COVER_W, height=self.COVER_H, bg=C.bg, highlightthickness=0, bd=0,
        )
        self._cover_canvas.pack()
        self._draw_cover(self._photo)
        if self._hydra_details:
            cover_url = self._hydra_details.get("cover_image") or self._hydra_details.get("library_image") or ""
        else:
            cover_url = game.get("image") or ""
        if cover_url:
            self._load_cover(cover_url)

        right = tk.Frame(body, bg=C.bg)
        right.pack(side="left", fill="both", expand=True)
        self._status_label = tk.Label(
            right, text="", bg=C.bg, fg=C.accent, font=font(10, "bold"),
            anchor="w", justify="left", wraplength=600,
        )
        self._status_label.pack(anchor="w", fill="x")
        self._size_label = tk.Label(
            right, text="", bg=C.bg, fg=C.yellow, font=font(9, "bold"),
            anchor="w", justify="left", wraplength=600,
        )
        self._size_label.pack(anchor="w", fill="x", pady=(5, 0))

        description = (self.entry.get("description") or "").strip()
        if not description and self._library_game:
            description = (self._library_game.get("description") or "").strip()
        self._description_from_entry = bool(description)
        if not description:
            description = "Описание не указано."
        if len(description) > 420:
            description = description[:417].rstrip() + "…"
        self._description_label = tk.Label(
            right, text=description, bg=C.bg, fg=C.muted, font=font(9),
            anchor="w", justify="left", wraplength=520,
        )
        self._description_label.pack(anchor="w", fill="x", pady=(10, 8))

        self._meta_label = tk.Label(
            right, text="", bg=C.bg, fg=C.dim, font=font(8),
            anchor="w", justify="left", wraplength=520,
        )
        self._meta_label.pack(anchor="w", fill="x", pady=(0, 8))

        buttons = tk.Frame(right, bg=C.bg)
        buttons.pack(anchor="w", fill="x", pady=(4, 0))
        self._build_buttons(buttons)

        self._build_details_section(self.container)
        self._details = {}
        self._shot_photos = []
        self._render_size()
        self._render_screenshots()
        self._render_requirements()
        self._update_status()
        self._render_meta()

        def apply_details(details):
            try:
                if not self.winfo_exists():
                    return
            except Exception:
                return
            self._details = details or {}
            self._apply_details_ui()

        try:
            details = self.app.catalog_page.request_details(self.entry, apply_details)
        except Exception:
            details = None
        if details is not None:
            self._details = details
            self._apply_details_ui()

        api = getattr(self.app, "hydra_api", None)
        object_id = game.get("object_id") or ""
        if api is not None and object_id:
            self._hydra_req += 1
            req = self._hydra_req

            def done(result, error):
                self._on_hydra_loaded(result, error, req)

            try:
                run_hydra_async(self, lambda: api.game_summary(shop, object_id), done)
            except Exception:
                pass

    def _build_buttons(self, buttons):
        matched = self._matched_entry
        lib = self._library_game
        installed = bool(lib and (lib.get("exe") or "").strip() and os.path.isfile(lib.get("exe")))
        if matched is None:
            make_button(
                buttons, "Искать в «Каталоге»", self._search_catalog, kind="primary", padx=16, pady=8,
            ).pack(side="left")
        elif lib is None:
            make_button(
                buttons, "＋  Добавить в библиотеку", self._add_to_library, kind="primary", padx=16, pady=8,
            ).pack(side="left")
        elif installed:
            make_button(buttons, "▶  Играть", self._play, kind="primary", padx=18, pady=8).pack(side="left")
            make_button(
                buttons, "Скачать ещё раз", self._download, kind="secondary", padx=14, pady=8,
            ).pack(side="left", padx=(8, 0))
        else:
            make_button(buttons, "↓  Скачать", self._download, kind="primary", padx=18, pady=8).pack(side="left")
        make_button(
            buttons, "Открыть в Hydra", self._open_hydra, kind="secondary", padx=14, pady=8,
        ).pack(side="left", padx=(8, 0))
        make_button(buttons, "Закрыть", self.cancel, kind="secondary", padx=14, pady=8).pack(
            side="left", padx=(8, 0)
        )

    def _load_cover(self, url):
        url = (url or "").strip()
        if not url:
            return

        def on_loaded(loaded):
            if loaded is None:
                return
            try:
                if self._cover_canvas is not None and self._cover_canvas.winfo_exists():
                    self._photo = loaded
                    self._draw_cover(loaded)
            except Exception:
                pass

        try:
            photo = self.app.catalog_page.request_image(url, self.COVER_W, self.COVER_H, 18, on_loaded)
        except Exception:
            photo = None
        if photo is not None:
            self._photo = photo
            self._draw_cover(photo)

    def _draw_cover(self, photo):
        canvas = self._cover_canvas
        if canvas is None:
            return
        try:
            if not canvas.winfo_exists():
                return
            canvas.delete("all")
            w, h = self.COVER_W, self.COVER_H
            if photo is not None:
                canvas.create_image(w // 2, h // 2, image=photo)
            else:
                canvas.create_polygon(
                    round_rect_points(0, 0, w, h, 18), smooth=True, fill=C.card_alt, outline="",
                )
                canvas.create_text(
                    w // 2, h // 2 - 6, text=initials_for_title(self.game.get("title", "")),
                    fill=C.accent, font=font(42, "bold"),
                )
            shop = ((self.game.get("shop") or "steam") or "steam").upper()
            try:
                badge_w = tkfont.Font(font=font(8, "bold")).measure(shop) + 18
            except Exception:
                badge_w = 54
            canvas.create_polygon(
                round_rect_points(10, 10, 10 + badge_w, 32, 11), smooth=True, fill=C.accent_soft, outline="",
            )
            canvas.create_text(10 + badge_w / 2.0, 21, text=shop, fill=C.accent, font=font(8, "bold"))
        except tk.TclError:
            pass

    def _on_hydra_loaded(self, result, error, req):
        if req != getattr(self, "_hydra_req", 0):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        if error or not isinstance(result, dict):
            if self._status_label is not None and self._status_label.winfo_exists():
                self._status_label.configure(text="Официальный каталог Hydra · данные недоступны", fg=C.dim)
            return
        details = result.get("details") or {}
        stats = result.get("stats") or {}
        self._hydra_details = details
        self._hydra_stats = stats
        if details.get("title") and not self.game.get("title"):
            self.game["title"] = details["title"]
        self._update_status()
        self._render_meta()
        self._render_size()
        cover_url = details.get("cover_image") or details.get("library_image") or ""
        if cover_url:
            self._load_cover(cover_url)
        try:
            self.after_idle(self._fit_content)
        except Exception:
            pass

    def _update_status(self):
        label = self._status_label
        if label is None:
            return
        try:
            if not label.winfo_exists():
                return
        except Exception:
            return
        stats = self._hydra_stats or {}
        details = self._hydra_details or {}
        parts = []
        if stats.get("average_score"):
            score = "★ {:.1f}".format(float(stats["average_score"]))
            if stats.get("review_count"):
                score += " ({})".format(_format_hydra_count(stats["review_count"]))
            parts.append(score)
        if stats.get("download_count"):
            parts.append("{} загрузок".format(_format_hydra_count(stats["download_count"])))
        if stats.get("player_count"):
            parts.append("{} сейчас в игре".format(_format_hydra_count(stats["player_count"])))
        if not parts and details.get("install_count"):
            parts.append("{} установок".format(_format_hydra_count(details["install_count"])))
        try:
            if parts:
                label.configure(text="Официальный каталог Hydra  ·  " + "  ·  ".join(parts), fg=C.green)
            elif details or stats:
                label.configure(text="Официальный каталог Hydra  ·  данные получены", fg=C.accent)
            else:
                label.configure(text="Официальный каталог Hydra  ·  загрузка данных…", fg=C.accent)
        except Exception:
            pass

    def _render_meta(self):
        label = self._meta_label
        if label is None:
            return
        try:
            if not label.winfo_exists():
                return
        except Exception:
            return
        details = self._hydra_details or {}
        lines = []
        developer = details.get("developer") or ""
        publisher = details.get("publisher") or ""
        if developer:
            lines.append("Разработчик: {}".format(developer))
        if publisher and publisher != developer:
            lines.append("Издатель: {}".format(publisher))
        genres = details.get("genres") or self.game.get("genres") or []
        if genres:
            lines.append("Жанры: {}".format(", ".join(genres[:4])))
        year = details.get("release_year") or self.game.get("release_year")
        if year:
            lines.append("Год выпуска: {}".format(year))
        if self._matched_entry:
            names = self._matched_entry.get("sources") or []
            if names:
                lines.append("Есть в Sources: {}".format(", ".join(names[:3]) + ("…" if len(names) > 3 else "")))
        try:
            label.configure(text="  ·  ".join(lines[:3]) + (("\n" + "  ·  ".join(lines[3:])) if len(lines) > 3 else ""))
        except Exception:
            pass

    def _render_size(self):
        label = self._size_label
        if label is None:
            return
        try:
            if not label.winfo_exists():
                return
        except Exception:
            return
        entry_size = format_size_gb(self.entry.get("file_size") or "")
        steam_size = (self._details or {}).get("storage") or ""
        if entry_size:
            text = "Вес игры: {}".format(entry_size)
        elif steam_size:
            text = "Вес игры: ~{} (по данным Steam)".format(steam_size)
        else:
            text = "Вес игры: не указан"
        try:
            label.configure(text=text, fg=C.yellow if (entry_size or steam_size) else C.dim)
        except Exception:
            pass

    def _open_hydra(self):
        url = self.game.get("hydra_url") or "https://hydralauncher.gg"
        try:
            webbrowser.open(url)
        except Exception:
            pass

    def _search_catalog(self):
        self.ok({"action": "search_catalog", "title": self.game.get("title") or ""})

    def _add_to_library(self):
        if not self._matched_entry:
            return
        try:
            self.app.add_catalog_game_to_library(self._matched_entry)
        except Exception as exc:
            messagebox.showerror("Не удалось добавить в библиотеку", str(exc), parent=self)
            return
        self._build()
        try:
            self.after_idle(self._fit_content)
        except Exception:
            pass

    def _download(self):
        if self._matched_entry:
            self.ok({"action": "download", "entry": self._matched_entry})

    def _play(self):
        game = self._library_game
        if game is not None:
            self.ok({"action": "play", "game_id": game["id"]})
        else:
            self._build()


class SourceItemDialog(BaseDialog):
    """Диалог выбора ссылки из записи JSON-источника."""

    def __init__(self, parent, source, item):
        super().__init__(parent, "Ссылки на игру", min_width=780)
        self.source = source
        self.item = item
        self.uris = list(item.get("uris") or [])
        self.status_var = tk.StringVar(value="")

        self.add_header(item.get("title") or "Без названия", self._subtitle())
        description = (item.get("description") or "").strip()
        if description:
            if len(description) > 420:
                description = description[:417].rstrip() + "…"
            tk.Label(
                self.container, text=description, bg=C.bg, fg=C.muted, font=font(9),
                anchor="w", justify="left", wraplength=max(360, self.min_width - 56),
            ).pack(fill="x", pady=(0, 10))

        links = tk.Frame(self.container, bg=C.bg)
        links.pack(fill="x")
        if not self.uris:
            tk.Label(links, text="В этой записи нет ссылок.", bg=C.bg, fg=C.muted, font=font(10)).pack(anchor="w")
        for uri in self.uris:
            self._build_link_row(links, uri)

        tk.Label(
            self.container, textvariable=self.status_var, bg=C.bg, fg=C.green, font=font(9),
            anchor="w", justify="left", wraplength=max(360, self.min_width - 56),
        ).pack(fill="x", pady=(6, 0))

        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(12, 0))
        make_button(buttons, "Закрыть", self.cancel, kind="secondary", padx=18).pack(side="right")

    def _subtitle(self):
        parts = []
        source_name = (self.source or {}).get("name")
        if source_name:
            parts.append("Источник: {}".format(source_name))
        if self.item.get("file_size"):
            parts.append("Размер: {}".format(self.item["file_size"]))
        if self.item.get("upload_date"):
            parts.append("Дата: {}".format(self.item["upload_date"][:10]))
        parts.append("Ссылок: {}".format(len(self.uris)))
        return "  ·  ".join(parts)

    def _build_link_row(self, parent, uri):
        kind = classify_uri(uri)
        row = tk.Frame(
            parent, bg=C.card, highlightthickness=1, highlightbackground=C.border,
            padx=12, pady=9,
        )
        row.pack(fill="x", pady=(0, 8))

        right = tk.Frame(row, bg=C.card)
        right.pack(side="right", padx=(10, 0))

        if looks_like_source_feed(uri):
            type_text, type_color = "JSON-источник", C.accent
            make_button(
                right, "Подключить", lambda u=uri: self.ok({"action": "connect_source", "uri": u}),
                kind="primary", size=9, padx=12, pady=5,
            ).pack(side="right")
            make_button(
                right, "Открыть", lambda u=uri: self._open_in_browser(u),
                kind="secondary", size=9, padx=10, pady=5,
            ).pack(side="right", padx=(0, 6))
        elif is_torrent_uri(uri):
            type_text, type_color = ("Magnet", C.accent) if kind == "magnet" else ("Torrent", C.blue)
            if kind == "file":
                type_text = "Файл .torrent"
            make_button(
                right, "Скачать", lambda u=uri: self.ok({"action": "download", "uri": u}),
                kind="primary", size=9, padx=12, pady=5,
            ).pack(side="right")
            make_button(
                right, "Настроить…", lambda u=uri: self.ok({"action": "download_dialog", "uri": u}),
                kind="secondary", size=9, padx=10, pady=5,
            ).pack(side="right", padx=(0, 6))
        elif kind == "http":
            type_text, type_color = "Ссылка", C.yellow
            make_button(
                right, "Открыть", lambda u=uri: self._open_in_browser(u),
                kind="blue", size=9, padx=12, pady=5,
            ).pack(side="right")
        else:
            type_text, type_color = "Другое", C.muted

        make_button(
            right, "Копировать", lambda u=uri: self._copy(u),
            kind="secondary", size=9, padx=10, pady=5,
        ).pack(side="right", padx=(0, 6))

        left = tk.Frame(row, bg=C.card)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=type_text, bg=C.card, fg=type_color, font=font(8, "bold"), anchor="w").pack(anchor="w")
        tk.Label(
            left, text=shorten_path(uri, 82), bg=C.card, fg=C.text, font=font(9),
            anchor="w", justify="left", wraplength=430,
        ).pack(anchor="w", fill="x", pady=(3, 0))
        if looks_like_source_feed(uri):
            tk.Label(
                left, text="«Подключить» — загрузит JSON-источник и добавит его в Sources.",
                bg=C.card, fg=C.dim, font=font(8), anchor="w", justify="left", wraplength=430,
            ).pack(anchor="w", pady=(2, 0))
        elif is_torrent_uri(uri):
            tk.Label(
                left, text="«Скачать» — сразу в загрузки с папкой по умолчанию; «Настроить…» — выбрать папку и название.",
                bg=C.card, fg=C.dim, font=font(8), anchor="w", justify="left", wraplength=430,
            ).pack(anchor="w", pady=(2, 0))
        elif kind == "http":
            tk.Label(
                left, text="Файлообменник или веб-ссылка — откроется в браузере.",
                bg=C.card, fg=C.dim, font=font(8), anchor="w",
            ).pack(anchor="w", pady=(2, 0))

    def _copy(self, uri):
        try:
            self.clipboard_clear()
            self.clipboard_append(uri)
            self.update_idletasks()
            self.status_var.set("Ссылка скопирована в буфер обмена.")
        except tk.TclError:
            self.status_var.set("Не удалось скопировать ссылку.")

    def _open_in_browser(self, uri):
        try:
            webbrowser.open(uri)
            self.status_var.set("Ссылка открыта в браузере.")
        except Exception as exc:
            self.status_var.set("Не удалось открыть ссылку: {}".format(exc))


class HydraGamesDialog(BaseDialog):
    """Список игр, полученный по ссылке Hydra Launcher (без JSON-источников)."""

    MAX_SHOW = 1000

    def __init__(self, parent, source_name, items, feed_url=""):
        super().__init__(parent, "Игры по ссылке Hydra", min_width=780)
        self.source_name = source_name or "Hydra"
        self.items = list(items or [])
        self.feed_url = feed_url or ""
        self._shown = []
        self.query = tk.StringVar()
        self.info_var = tk.StringVar()

        self.add_header(
            "Игры по ссылке Hydra",
            "{}  ·  Найдено игр: {}".format(self.source_name, len(self.items)),
        )

        search_row = tk.Frame(self.container, bg=C.bg)
        search_row.pack(fill="x", pady=(0, 8))
        tk.Label(search_row, text="Поиск:", bg=C.bg, fg=C.muted, font=font(10)).pack(side="left", padx=(0, 8))
        self.search_entry = make_entry(search_row, self.query)
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda _e: self._submit())

        list_frame = tk.Frame(
            self.container, bg=C.bg, highlightthickness=1, highlightbackground=C.border,
        )
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            list_frame, height=16, bg=C.panel, fg=C.text, selectbackground=C.accent,
            selectforeground=C.white, activestyle="none", relief="flat", bd=0,
            highlightthickness=0, font=font(10), exportselection=False,
        )
        scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.listbox.yview,
            style="Sunshine.Vertical.TScrollbar",
        )
        self.listbox.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.listbox.pack(side="left", fill="both", expand=True)
        self.listbox.bind("<Double-Button-1>", lambda _e: self._submit())
        self.listbox.bind("<Return>", lambda _e: self._submit())

        tk.Label(
            self.container, textvariable=self.info_var, bg=C.bg, fg=C.muted, font=font(9),
            anchor="w", justify="left",
        ).pack(fill="x", pady=(6, 0))

        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(12, 0))
        make_button(buttons, "Выбрать ссылку", self._submit, kind="primary", padx=18).pack(side="right")
        make_button(buttons, "Отмена", self.cancel, kind="secondary", padx=18).pack(side="right", padx=(0, 8))

        self.query.trace_add("write", lambda *_args: self._filter())
        self._filter()

    def _filter(self):
        query = self.query.get().strip().casefold()
        if query:
            matched = [
                (index, item) for index, item in enumerate(self.items)
                if query in "{} {}".format(item.get("title") or "", item.get("description") or "").casefold()
            ]
        else:
            matched = list(enumerate(self.items))
        shown = matched[:self.MAX_SHOW]
        self._shown = shown
        self.listbox.delete(0, "end")
        for _index, item in shown:
            title = item.get("title") or "Без названия"
            size = (item.get("file_size") or "").strip()
            self.listbox.insert("end", "{}   [{}]".format(title, size) if size else title)
        total = len(self.items)
        if not matched:
            self.info_var.set("Ничего не найдено по запросу «{}»".format(self.query.get().strip()))
        elif len(matched) > len(shown):
            self.info_var.set(
                "Показано {} из {} найденных (всего игр: {}) — уточните поиск".format(
                    len(shown), len(matched), total
                )
            )
        elif query:
            self.info_var.set("Найдено игр: {} из {}".format(len(matched), total))
        else:
            self.info_var.set("Всего игр: {} — выберите игру и нажмите «Выбрать ссылку» или дважды кликните".format(total))

    def _submit(self):
        selection = self.listbox.curselection()
        if not selection:
            if len(self._shown) == 1:
                self.ok(self._shown[0][1])
                return
            messagebox.showinfo(
                "Выберите игру", "Выберите игру из списка или уточните поиск.", parent=self,
            )
            return
        self.ok(self._shown[selection[0]][1])


class CloudflareHelpDialog(BaseDialog):
    """Помощь, когда сайт с JSON закрыт Cloudflare-проверкой."""

    def __init__(self, parent, url, reason=""):
        super().__init__(parent, "Сайт защищён Cloudflare", min_width=720)
        self.url = url
        self.add_header(
            "Сайт защищён Cloudflare",
            "Ссылка рабочая, но сайт не отдаёт JSON программе напрямую (HTTP 403 / проверка Cloudflare).",
        )
        tk.Label(
            self.container, text=shorten_path(url, 100), bg=C.panel, fg=C.muted, font=font(9),
            anchor="w", justify="left", wraplength=max(320, self.min_width - 56), padx=12, pady=8,
        ).pack(fill="x", pady=(0, 12))
        steps = (
            "Как открыть игры из этой ссылки:\n\n"
            "1. Нажмите «Открыть в браузере» и дождитесь, пока страница покажет JSON "
            "(браузер сам пройдёт проверку Cloudflare).\n"
            "2. На странице нажмите Ctrl+A, затем Ctrl+C — весь JSON скопируется в буфер обмена.\n"
            "3. Вернитесь в лаунчер и нажмите «Вставить» в строке «Ссылка» сверху — "
            "лаунчер сразу покажет список игр.\n\n"
            "Другой способ: сохраните страницу как файл .json и вставьте путь к нему "
            "в строку «Ссылка» (или добавьте файл на странице «Источники»)."
        )
        tk.Label(
            self.container, text=steps, bg=C.card, fg=C.text, font=font(9),
            anchor="w", justify="left", wraplength=max(320, self.min_width - 56), padx=14, pady=12,
        ).pack(fill="x")
        if reason:
            tk.Label(
                self.container, text=reason, bg=C.bg, fg=C.dim, font=font(8),
                anchor="w", justify="left", wraplength=max(320, self.min_width - 56),
            ).pack(fill="x", pady=(8, 0))
        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x", pady=(16, 0))
        make_button(
            buttons, "Открыть в браузере", lambda: self.ok(True), kind="primary", padx=18, pady=9,
        ).pack(side="right")
        make_button(
            buttons, "Отмена", lambda: self.ok(False), kind="secondary", padx=18, pady=9,
        ).pack(side="right", padx=(0, 8))


class LinkChoiceDialog(BaseDialog):
    """Уточнение действия для http(s)-ссылки без .torrent/.json на конце."""

    def __init__(self, parent, url):
        super().__init__(parent, "Что сделать со ссылкой?", min_width=620)
        self.add_header(
            "Что сделать со ссылкой?",
            "Ссылка не заканчивается на .torrent. Выберите, как её обработать.",
        )
        tk.Label(
            self.container, text=shorten_path(url, 96), bg=C.panel, fg=C.text, font=font(9),
            anchor="w", justify="left", wraplength=max(320, self.min_width - 56), padx=12, pady=9,
        ).pack(fill="x", pady=(0, 14))
        buttons = tk.Frame(self.container, bg=C.bg)
        buttons.pack(fill="x")
        make_button(
            buttons, "Открыть в браузере", lambda: self.ok({"action": "browser"}),
            kind="secondary", size=9, padx=11, pady=6,
        ).pack(side="left")
        make_button(
            buttons, "Отмена", self.cancel, kind="secondary", size=9, padx=11, pady=6,
        ).pack(side="right")
        make_button(
            buttons, "Как торрент", lambda: self.ok({"action": "torrent"}),
            kind="primary", size=9, padx=11, pady=6,
        ).pack(side="right", padx=(0, 8))


# --------------------------------------------------------------------- страницы

class LibraryPage(tk.Frame):
    """Библиотека в стиле Hydra Launcher: сетка обложек, избранное, фильтры."""

    FILTER_ALL = "Все игры"
    FILTER_FAVORITE = "Избранное"
    FILTER_COLLECTION_PREFIX = "Коллекция: "
    CARD_W = 168
    CARD_H = 224
    CELL_W = 200

    def __init__(self, parent, app):
        super().__init__(parent, bg=C.bg)
        self.app = app
        self.query = tk.StringVar()
        self.filter_var = tk.StringVar(value=self.FILTER_ALL)
        self.subtitle_var = tk.StringVar(value="Игр: 0")
        self._photo_refs = []
        self._cards = []
        self._columns = 0

        header = tk.Frame(self, bg=C.bg)
        header.pack(fill="x", padx=32, pady=(22, 10))
        top = tk.Frame(header, bg=C.bg)
        top.pack(fill="x")
        left = tk.Frame(top, bg=C.bg)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="Библиотека", bg=C.bg, fg=C.text, font=font(26, "bold"), anchor="w").pack(anchor="w")
        tk.Label(left, textvariable=self.subtitle_var, bg=C.bg, fg=C.muted, font=font(9), anchor="w").pack(
            anchor="w", pady=(2, 0)
        )
        right = tk.Frame(top, bg=C.bg)
        right.pack(side="right", anchor="n")
        make_button(
            right, "+ Добавить игру", app.open_add_game, kind="primary", padx=18, pady=9,
        ).pack(side="right")
        make_button(
            right, "+ Добавить торрент", app.open_add_torrent, kind="secondary", padx=14, pady=9,
        ).pack(side="right", padx=(0, 8))

        toolbar = tk.Frame(header, bg=C.bg)
        toolbar.pack(fill="x", pady=(16, 0))
        tk.Label(toolbar, text="Поиск", bg=C.bg, fg=C.dim, font=font(9)).pack(side="left", padx=(0, 8))
        self.search_entry = make_entry(toolbar, self.query, width=28)
        self.search_entry.pack(side="left")
        self.query.trace_add("write", lambda *_args: self.refresh())
        tk.Label(toolbar, text="Фильтр", bg=C.bg, fg=C.dim, font=font(9)).pack(side="left", padx=(18, 8))
        self.filter_combo = ttk.Combobox(
            toolbar, textvariable=self.filter_var, state="readonly", width=22,
            style="Sunshine.TCombobox", font=font(9),
        )
        self.filter_combo.pack(side="left")
        self.filter_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        tk.Label(
            toolbar, text="Клик по обложке — подробнее · ▶ — запуск · ★ — избранное",
            bg=C.bg, fg=C.dim, font=font(8),
        ).pack(side="right")

        self.scroll = ScrollableFrame(self, bg=C.bg)
        self.scroll.pack(fill="both", expand=True, padx=(24, 14), pady=(2, 14))
        self.scroll.canvas.bind("<Configure>", self._on_canvas_configure, add="+")

    def on_show(self):
        self.refresh()

    # ------------------------------------------------------------------ фильтры
    def _update_filter_values(self, games):
        collections = self.app.store.collections()
        values = [self.FILTER_ALL, self.FILTER_FAVORITE] + [
            self.FILTER_COLLECTION_PREFIX + name for name in collections
        ]
        self.filter_combo.configure(values=values)
        if self.filter_var.get() not in values:
            self.filter_var.set(self.FILTER_ALL)

    def _reset_filters(self):
        self.query.set("")
        self.filter_var.set(self.FILTER_ALL)
        self.refresh()

    # ------------------------------------------------------------------ отрисовка
    def _on_canvas_configure(self, event):
        cols = max(1, int((event.width - 12) // self.CELL_W))
        if cols != self._columns:
            self._columns = cols
            self._layout_cards()

    def _layout_cards(self):
        cols = max(1, self._columns or 3)
        body = self.scroll.body
        for col in range(max(cols, 8)):
            if col < cols:
                body.grid_columnconfigure(col, weight=1, uniform="cards")
            else:
                body.grid_columnconfigure(col, weight=0, uniform="")
        for index, card in enumerate(self._cards):
            card.grid(row=index // cols, column=index % cols, padx=8, pady=10, sticky="n")

    def refresh(self):
        self._photo_refs = []
        self._cards = []
        for child in self.scroll.body.winfo_children():
            child.destroy()

        games = list(self.app.store.library)
        self._update_filter_values(games)
        query = self.query.get().strip().casefold()
        mode = self.filter_var.get()

        if mode == self.FILTER_FAVORITE:
            pool = [g for g in games if g.get("favorite")]
        elif mode.startswith(self.FILTER_COLLECTION_PREFIX):
            collection_name = mode[len(self.FILTER_COLLECTION_PREFIX):]
            pool = [g for g in games if (g.get("collection") or "").strip() == collection_name]
        else:
            pool = games

        if query:
            shown = [
                g for g in pool
                if query in (g.get("title") or "").casefold()
                or query in (g.get("description") or "").casefold()
                or query in (g.get("collection") or "").casefold()
            ]
        else:
            shown = pool

        favorite_count = sum(1 for g in games if g.get("favorite"))
        collection_count = len(self.app.store.collections())
        total_playtime = sum(int(g.get("playtime_seconds") or 0) for g in games)
        subtitle = "Игр: {}  ·  избранное: {}  ·  коллекций: {}".format(
            len(games), favorite_count, collection_count
        )
        if total_playtime > 0:
            subtitle += "  ·  всего наиграно: {}".format(format_playtime(total_playtime))
        if query or mode != self.FILTER_ALL:
            subtitle += "  ·  показано: {}".format(len(shown))
        self.subtitle_var.set(subtitle)

        if not games:
            self._build_empty(
                "Библиотека пуста",
                "Добавьте установленную игру или скачайте новую по ссылке — она появится здесь. "
                "Клик по обложке открывает карточку игры, ▶ запускает игру, ★ добавляет в избранное.",
                show_actions=True,
            )
            return
        if not shown:
            if query:
                text = "По запросу «{}» игр нет. Попробуйте изменить поиск или сбросить фильтр.".format(
                    self.query.get().strip()
                )
            elif mode == self.FILTER_FAVORITE:
                text = "В избранном пока пусто. Нажмите ★ на обложке игры, чтобы добавить её сюда."
            else:
                text = "В этой коллекции пока нет игр. Выберите другую коллекцию или отредактируйте игру."
            self._build_empty("Ничего не найдено", text, show_actions=False, reset_filter=True)
            return

        for game in shown:
            self._cards.append(self._build_card(game))

        width = self.scroll.canvas.winfo_width()
        self._columns = max(1, int((width - 12) // self.CELL_W)) if width > 1 else 4
        self._layout_cards()

    def _build_empty(self, title, description, show_actions, reset_filter=False):
        box = tk.Frame(self.scroll.body, bg=C.bg)
        box.pack(pady=70, padx=20)
        badge = tk.Canvas(box, width=76, height=76, bg=C.bg, highlightthickness=0, bd=0)
        badge.pack()
        badge.create_polygon(round_rect_points(4, 4, 72, 72, 20), smooth=True, fill=C.accent_soft, outline="")
        badge.create_oval(24, 24, 52, 52, fill=C.accent, outline="")
        tk.Label(box, text=title, bg=C.bg, fg=C.text, font=font(18, "bold")).pack(pady=(14, 6))
        tk.Label(
            box, text=description, bg=C.bg, fg=C.muted, font=font(10),
            justify="center", wraplength=540,
        ).pack()
        if show_actions:
            row = tk.Frame(box, bg=C.bg)
            row.pack(pady=(20, 0))
            make_button(row, "+ Добавить игру", self.app.open_add_game, kind="primary", padx=18, pady=9).pack(
                side="left", padx=(0, 8)
            )
            make_button(row, "+ Добавить торрент", self.app.open_add_torrent, kind="secondary", padx=14, pady=9).pack(
                side="left"
            )
        elif reset_filter:
            make_button(box, "Показать все игры", self._reset_filters, kind="secondary", padx=16, pady=8).pack(
                pady=(16, 0)
            )

    def _build_card(self, game):
        cover_w, cover_h = self.CARD_W, self.CARD_H
        card = tk.Frame(self.scroll.body, bg=C.bg)
        cover = tk.Canvas(
            card, width=cover_w, height=cover_h, bg=C.bg, highlightthickness=0, bd=0, cursor="hand2",
        )
        cover.pack()
        photo = load_cover_card(self.app.store.cover_path(game), cover_w, cover_h, 18)
        if photo is not None:
            self._photo_refs.append(photo)
            cover._photo = photo
        favorite = bool(game.get("favorite"))
        running = self.app.is_game_running(game["id"])
        self._draw_cover(cover, game, photo, favorite, running, hover=False)
        cover.bind(
            "<Enter>",
            lambda _e, c=cover, g=game, p=photo, f=favorite, r=running: self._draw_cover(c, g, p, f, r, True),
        )
        cover.bind(
            "<Leave>",
            lambda _e, c=cover, g=game, p=photo, f=favorite, r=running: self._draw_cover(c, g, p, f, r, False),
        )
        cover.bind("<Button-1>", lambda e, c=cover, gid=game["id"]: self._on_cover_click(e, c, gid))

        title = tk.Label(
            card, text=game.get("title", "Без названия"), bg=C.bg, fg=C.text,
            font=font(10, "bold"), anchor="w", justify="left", wraplength=cover_w, cursor="hand2",
        )
        title.pack(fill="x", padx=2, pady=(8, 1))

        collection = (game.get("collection") or "").strip()
        playtime = int(game.get("playtime_seconds") or 0)
        awaiting = not (game.get("exe") or "").strip()
        size_text = format_size_gb(((game.get("catalog_entry") or {}).get("file_size")) or "")
        meta_parts = []
        if awaiting and not running:
            meta_parts.append("Ожидает загрузки")
            if size_text:
                meta_parts.append(size_text)
        elif collection:
            meta_parts.append(collection)
        if running:
            meta_parts.append("Запущена")
        elif playtime > 0 and not awaiting:
            meta_parts.append(format_playtime(playtime))
        if not meta_parts:
            meta_parts.append("Без коллекции")
        meta = tk.Label(
            card, text="  ·  ".join(meta_parts), bg=C.bg,
            fg=C.yellow if (awaiting and not running) else (C.green if running else (C.accent if collection else C.dim)),
            font=font(8, "bold" if (running or awaiting) else "normal"), anchor="w", justify="left", wraplength=cover_w,
        )
        meta.pack(fill="x", padx=2)
        if awaiting:
            make_button(
                card, "↓  Загрузить", lambda gid=game["id"]: self.app.download_library_game(gid),
                kind="primary", size=9, padx=10, pady=5,
            ).pack(fill="x", padx=2, pady=(8, 0))

        title.bind("<Button-1>", lambda _e, gid=game["id"]: self.app.open_game_details(gid))
        meta.bind("<Button-1>", lambda _e, gid=game["id"]: self.app.open_game_details(gid))
        return card

    def _draw_cover(self, canvas, game, photo, favorite, running, hover):
        try:
            canvas.delete("all")
            w, h = self.CARD_W, self.CARD_H
            if photo is not None:
                canvas.create_image(w // 2, h // 2, image=photo)
            else:
                canvas.create_polygon(round_rect_points(0, 0, w, h, 18), smooth=True, fill=C.card_alt, outline="")
                canvas.create_oval(w - 84, -42, w + 46, 88, fill=C.accent_soft, outline="")
                canvas.create_oval(-44, h - 86, 70, h + 50, fill=C.accent_soft, outline="")
                canvas.create_text(
                    w // 2, h // 2 - 6, text=initials_for_title(game.get("title", "")),
                    fill=C.accent, font=font(38, "bold"),
                )
            if hover:
                canvas.create_polygon(
                    round_rect_points(2, 2, w - 2, h - 2, 17), smooth=True,
                    outline=C.accent, width=2, fill="",
                )

            collection = (game.get("collection") or "").strip()
            if collection:
                text = collection[:14] + ("…" if len(collection) > 14 else "")
                badge_font = font(8, "bold")
                text_w = tkfont.Font(font=badge_font).measure(text) + 16
                pts = round_rect_points(10, 10, 10 + text_w, 32, 11)
                canvas.create_polygon(pts, smooth=True, fill="#143040", outline="")
                canvas.create_text(10 + text_w / 2.0, 21, text=text, fill=C.accent, font=badge_font)

            cx, cy = w - 22, 22
            canvas.create_oval(cx - 14, cy - 14, cx + 14, cy + 14, fill="#1f1f1f", outline=C.border, width=1)
            canvas.create_text(
                cx, cy - 1, text="★" if favorite else "☆",
                fill=C.yellow if favorite else C.muted, font=("Segoe UI Symbol", 13),
            )

            awaiting = not (game.get("exe") or "").strip()
            px, py = w - 28, h - 28
            canvas.create_oval(
                px - 18, py - 18, px + 18, py + 18,
                fill=C.yellow if awaiting else (C.green if running else C.accent), outline="",
            )
            if awaiting:
                canvas.create_text(px, py - 1, text="↓", fill=C.accent_text, font=font(12, "bold"))
            else:
                canvas.create_polygon(px - 4, py - 8, px - 4, py + 8, px + 8, py, fill=C.accent_text, outline="")
        except tk.TclError:
            pass

    def _on_cover_click(self, event, canvas, game_id):
        x, y = event.x, event.y
        if (x - (self.CARD_W - 22)) ** 2 + (y - 22) ** 2 <= 20 ** 2:
            self.app.toggle_favorite_by_id(game_id)
            return "break"
        if (x - (self.CARD_W - 28)) ** 2 + (y - (self.CARD_H - 28)) ** 2 <= 23 ** 2:
            game = self.app._find_game(game_id)
            if game is not None and not (game.get("exe") or "").strip():
                self.app.download_library_game(game_id)
            else:
                self.app.play_game_by_id(game_id)
            return "break"
        self.app.open_game_details(game_id)
        return "break"


class DownloadsPage(tk.Frame):
    """Страница «Загрузки»."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C.bg)
        self.app = app
        self._signature = None
        self._cards = {}

        header = tk.Frame(self, bg=C.bg)
        header.pack(fill="x", padx=28, pady=(22, 8))
        top = tk.Frame(header, bg=C.bg)
        top.pack(fill="x")
        left = tk.Frame(top, bg=C.bg)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="Загрузки", bg=C.bg, fg=C.text, font=font(24, "bold"), anchor="w").pack(anchor="w")
        tk.Label(
            left, text="Торренты и magnet-ссылки: встроенный движок или внешний клиент",
            bg=C.bg, fg=C.muted, font=font(9), anchor="w",
        ).pack(anchor="w", pady=(3, 0))
        right = tk.Frame(top, bg=C.bg)
        right.pack(side="right", anchor="n")
        make_button(right, "+ Добавить торрент", self.app.open_add_torrent, kind="primary").pack(side="right")
        make_button(
            right, "Папка загрузок", self.app.open_download_folder, kind="secondary",
        ).pack(side="right", padx=(0, 8))

        self.engine_var = tk.StringVar()
        self.engine_label = tk.Label(
            header, textvariable=self.engine_var, bg=C.bg, fg=C.muted, font=font(9),
            anchor="w", justify="left", wraplength=660,
        )
        self.engine_label.pack(fill="x", pady=(10, 0))

        self.scroll = ScrollableFrame(self, bg=C.bg)
        self.scroll.pack(fill="both", expand=True, padx=(28, 12), pady=(4, 14))

    def on_show(self):
        self._update_header()
        self.refresh(force=False)

    def _update_header(self):
        engine = self.app.engine
        folder = self.app.store.settings.get("download_dir", "")
        if engine.available:
            version = " {}".format(engine.version) if engine.version else ""
            self.engine_var.set("Движок: libtorrent{} — загрузки идут внутри лаунчера.  Папка: {}".format(version, folder))
            self.engine_label.configure(fg=C.green)
        else:
            reason = engine_failure_reason(engine.error, limit=180)
            self.engine_var.set(
                "Движок: libtorrent {} — ссылки открываются во внешнем торрент-клиенте.  Папка: {}".format(reason, folder)
            )
            self.engine_label.configure(fg=C.yellow)

    def _signature_now(self, tasks):
        return tuple(
            (
                t.get("id"), t.get("name"), t.get("status"), t.get("mode"),
                bool(t.get("game_id")), t.get("error", ""),
            )
            for t in tasks
        )

    def refresh(self, force=False):
        self._update_header()
        tasks = list(self.app.store.downloads)
        signature = self._signature_now(tasks)
        if force or signature != self._signature:
            self._signature = signature
            self._rebuild(tasks)
        else:
            self._update_dynamic(tasks)

    def _rebuild(self, tasks):
        for child in self.scroll.body.winfo_children():
            child.destroy()
        self._cards = {}
        if not tasks:
            box = tk.Frame(self.scroll.body, bg=C.bg)
            box.pack(pady=70, padx=20)
            tk.Label(box, text="Загрузок пока нет", bg=C.bg, fg=C.text, font=font(18, "bold")).pack()
            tk.Label(
                box,
                text="Нажмите «Добавить торрент» и вставьте magnet-ссылку, ссылку на .torrent или выберите файл.",
                bg=C.bg, fg=C.muted, font=font(10), justify="center", wraplength=520,
            ).pack(pady=(6, 18))
            make_button(box, "+ Добавить торрент", self.app.open_add_torrent, kind="primary").pack()
            return
        for task in tasks:
            self._build_card(task)

    @staticmethod
    def _status_meta(task):
        if task.get("game_id"):
            return "В библиотеке", C.green
        if task.get("mode") == "external":
            if task.get("error"):
                return "Ошибка", C.red
            return "Внешний клиент", C.accent
        status = task.get("status", "")
        mapping = {
            "downloading": ("Загрузка", C.blue),
            "queued": ("В очереди", C.muted),
            "paused": ("Пауза", C.yellow),
            "finished": ("Готово", C.green),
            "error": ("Ошибка", C.red),
        }
        return mapping.get(status, (status or "—", C.muted))

    @staticmethod
    def _stats_text(task):
        if task.get("mode") == "engine":
            status = task.get("status")
            progress = float(task.get("progress") or 0.0)
            total = int(task.get("total_bytes") or 0)
            done = int(task.get("done_bytes") or 0)
            if status in ("downloading", "queued"):
                if total > 0:
                    return "↓ {}   ↑ {}   Пиры: {}   {} из {}".format(
                        human_rate(task.get("download_rate")),
                        human_rate(task.get("upload_rate")),
                        int(task.get("peers") or 0),
                        human_size(done),
                        human_size(total),
                    )
                return "Получение метаданных торрента…   ↓ {}   Пиры: {}".format(
                    human_rate(task.get("download_rate")), int(task.get("peers") or 0)
                )
            if status == "paused":
                return "Приостановлено · {}%".format(int(progress * 100))
            if status == "finished":
                size = total or done
                return "Загрузка завершена" + (" · {}".format(human_size(size)) if size else "")
            if status == "error":
                return "Ошибка: {}".format(task.get("error") or "неизвестная ошибка")
        else:
            if task.get("error"):
                return "Не удалось открыть клиент: {}".format(task["error"])
            if task.get("game_id"):
                return "Игра импортирована в библиотеку."
            return "Ожидает внешний торрент-клиент. После скачивания нажмите «Импортировать из папки»."
        return ""

    def _build_card(self, task):
        task_id = task["id"]
        card = tk.Frame(
            self.scroll.body, bg=C.card, highlightthickness=1, highlightbackground=C.border,
            padx=14, pady=12,
        )
        card.pack(fill="x", pady=(0, 10))
        is_engine = task.get("mode") == "engine"

        top = tk.Frame(card, bg=C.card)
        top.pack(fill="x")
        badge_text, badge_color = self._status_meta(task)
        tk.Label(
            top, text=badge_text, bg=C.card, fg=badge_color, font=font(9, "bold"),
        ).pack(side="right", padx=(10, 0))

        pct_label = None
        if is_engine:
            pct_label = tk.Label(top, text="", bg=C.card, fg=C.muted, font=font(10, "bold"))
            pct_label.pack(side="right")

        tk.Label(
            top, text=task.get("name", "Торрент-загрузка"), bg=C.card, fg=C.text,
            font=font(12, "bold"), anchor="w", justify="left", wraplength=500,
        ).pack(side="left", fill="x", expand=True)

        bar = None
        if is_engine:
            bar = ProgressBar(card, height=8)
            bar.pack(fill="x", pady=(9, 7))

        stats = tk.Label(
            card, text=self._stats_text(task), bg=C.card, fg=C.muted, font=font(9),
            anchor="w", justify="left", wraplength=640,
        )
        stats.pack(fill="x", pady=(4, 0))

        tk.Label(
            card, text="Папка: {}".format(shorten_path(task.get("save_path", ""), 78)),
            bg=C.card, fg=C.dim, font=font(8), anchor="w", justify="left",
        ).pack(fill="x", pady=(4, 8))

        actions = tk.Frame(card, bg=C.card)
        actions.pack(fill="x")

        def add_action(text, command, kind="secondary"):
            make_button(actions, text, command, kind=kind, size=9, padx=11, pady=5).pack(
                side="left", padx=(0, 8)
            )

        has_game = bool(task.get("game_id"))
        if has_game:
            add_action("Играть", lambda tid=task_id: self.app.play_task_game(tid), "primary")
            add_action("Открыть папку", lambda tid=task_id: self.app.open_task_folder(tid))
            add_action("Удалить", lambda tid=task_id: self.app.remove_download(tid), "danger")
        elif is_engine:
            status = task.get("status")
            if status in ("downloading", "queued"):
                add_action("Пауза", lambda tid=task_id: self.app.pause_download(tid))
                add_action("Открыть папку", lambda tid=task_id: self.app.open_task_folder(tid))
                add_action("Удалить", lambda tid=task_id: self.app.remove_download(tid), "danger")
            elif status == "paused":
                add_action("Продолжить", lambda tid=task_id: self.app.resume_download(tid), "primary")
                add_action("Открыть папку", lambda tid=task_id: self.app.open_task_folder(tid))
                add_action("Удалить", lambda tid=task_id: self.app.remove_download(tid), "danger")
            elif status == "finished":
                add_action("Добавить в библиотеку", lambda tid=task_id: self.app.import_finished_task(tid), "primary")
                add_action("Открыть папку", lambda tid=task_id: self.app.open_task_folder(tid))
                add_action("Удалить", lambda tid=task_id: self.app.remove_download(tid), "danger")
            elif status == "error":
                add_action("Повторить", lambda tid=task_id: self.app.retry_download(tid), "primary")
                add_action("Открыть папку", lambda tid=task_id: self.app.open_task_folder(tid))
                add_action("Удалить", lambda tid=task_id: self.app.remove_download(tid), "danger")
        else:
            add_action("Открыть в клиенте", lambda tid=task_id: self.app.handoff_task(tid), "primary")
            add_action("Импортировать из папки", lambda tid=task_id: self.app.import_task_from_folder(tid))
            add_action("Удалить", lambda tid=task_id: self.app.remove_download(tid), "danger")

        self._cards[task_id] = {
            "bar": bar,
            "pct": pct_label,
            "stats": stats,
            "is_engine": is_engine,
        }
        self._update_card_dynamic(task)

    def _update_card_dynamic(self, task):
        widgets = self._cards.get(task.get("id"))
        if not widgets:
            return
        widgets["stats"].configure(text=self._stats_text(task))
        if widgets["is_engine"]:
            progress = float(task.get("progress") or 0.0)
            status = task.get("status", "")
            if status == "finished":
                color = C.green
            elif status == "paused":
                color = C.yellow
            elif status == "error":
                color = C.red
            else:
                color = C.accent
            bar = widgets["bar"]
            if bar is not None:
                bar.set(progress, fill=color)
            pct = widgets["pct"]
            if pct is not None:
                pct.configure(text="{}%".format(int(progress * 100)))

    def _update_dynamic(self, tasks):
        for task in tasks:
            self._update_card_dynamic(task)


class SourcesPage(tk.Frame):
    """Страница «Источники JSON»: фиды Hydra, поиск по одному или всем источникам."""

    PAGE_SIZE = 30
    ALL_SOURCES = "__all__"

    def __init__(self, parent, app):
        super().__init__(parent, bg=C.bg)
        self.app = app
        self.selected_id = None
        self.query = tk.StringVar()
        self._limit = self.PAGE_SIZE
        self._info_var = tk.StringVar(value="")
        self._search_packed = False
        self._items_cache = {}

        header = tk.Frame(self, bg=C.bg)
        header.pack(fill="x", padx=28, pady=(22, 8))
        top = tk.Frame(header, bg=C.bg)
        top.pack(fill="x")
        left = tk.Frame(top, bg=C.bg)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="Sources", bg=C.bg, fg=C.text, font=font(26, "bold"), anchor="w").pack(anchor="w")
        tk.Label(
            left,
            text="Источники игр в формате JSON (Hydra Launcher Download Sources): подключайте ссылки и скачивайте игры",
            bg=C.bg, fg=C.muted, font=font(9), anchor="w", justify="left", wraplength=400,
        ).pack(anchor="w", pady=(3, 0))
        right = tk.Frame(top, bg=C.bg)
        right.pack(side="right", anchor="n")
        make_button(right, "+ Добавить источник", self.app.open_add_source, kind="primary").pack(side="right")
        make_button(
            right, "Каталог источников", self.app.open_source_catalog, kind="secondary",
        ).pack(side="right", padx=(0, 8))
        make_button(right, "Обновить все", self.app.sync_all_sources, kind="secondary").pack(
            side="right", padx=(0, 8)
        )

        self.scroll = ScrollableFrame(self, bg=C.bg)
        self.scroll.pack(fill="both", expand=True, padx=(28, 12), pady=(8, 14))
        self.sources_container = tk.Frame(self.scroll.body, bg=C.bg)
        self.sources_container.pack(fill="x")

        self.search_row = tk.Frame(self.scroll.body, bg=C.bg)
        tk.Label(self.search_row, text="Поиск:", bg=C.bg, fg=C.muted, font=font(10)).pack(
            side="left", padx=(0, 8)
        )
        self.search_entry = make_entry(self.search_row, self.query, width=38)
        self.search_entry.pack(side="left")
        make_button(
            self.search_row, "Сбросить", self._clear_query, kind="secondary", size=9, padx=10, pady=5,
        ).pack(side="left", padx=(8, 0))
        tk.Label(
            self.search_row, textvariable=self._info_var, bg=C.bg, fg=C.muted, font=font(9),
        ).pack(side="right")

        self.items_container = tk.Frame(self.scroll.body, bg=C.bg)
        self.items_container.pack(fill="x")
        self.query.trace_add("write", lambda *_args: self._on_query_changed())

    def on_show(self):
        self.refresh()
        self.scroll.scroll_to_top()

    def _clear_query(self):
        self.query.set("")

    def _on_query_changed(self):
        if not hasattr(self, "items_container"):
            return
        self._limit = self.PAGE_SIZE
        self._render_items()

    def _ensure_selection(self):
        sources = list(self.app.store.sources)
        ids = [s["id"] for s in sources]
        if not sources:
            self.selected_id = None
        elif self.selected_id == self.ALL_SOURCES or self.selected_id in ids:
            pass
        else:
            self.selected_id = ids[0]

    def refresh(self, force=False):
        self._ensure_selection()
        self._render_sources()
        self._render_items()

    def _select_source(self, source_id):
        if self.selected_id == source_id and not self.query.get().strip():
            self._limit = self.PAGE_SIZE
            self._render_items()
            return
        self.selected_id = source_id
        self._limit = self.PAGE_SIZE
        if self.query.get():
            self.query.set("")
        self.refresh()

    def _select_all_sources(self):
        self._select_source(self.ALL_SOURCES)

    def _show_more(self):
        self._limit += self.PAGE_SIZE
        self._render_items()

    def _get_items(self, source_id):
        """Кэш записей источника с проверкой mtime файла кэша."""
        path = self.app.store.source_cache_path(source_id)
        try:
            stat = os.stat(str(path))
            stamp = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            self._items_cache.pop(source_id, None)
            return []
        cached = self._items_cache.get(source_id)
        if cached and cached[0] == stamp:
            return cached[1]
        items = self.app.store.load_source_items(source_id)
        self._items_cache[source_id] = (stamp, items)
        return items

    @staticmethod
    def _source_status(source):
        status = source.get("status")
        if status == "loading":
            return "Загрузка…", C.blue
        if status == "ok":
            return "Загружен", C.green
        if status == "error":
            return "Ошибка", C.red
        return "Не обновлялся", C.muted

    def _render_sources(self):
        for child in self.sources_container.winfo_children():
            child.destroy()
        sources = list(self.app.store.sources)
        if not sources:
            box = tk.Frame(self.sources_container, bg=C.bg)
            box.pack(pady=(38, 24), padx=20)
            tk.Label(box, text="JSON-источники не подключены", bg=C.bg, fg=C.text, font=font(18, "bold")).pack()
            tk.Label(
                box,
                text="Добавьте ссылку на JSON-фид или файл .json — лаунчер покажет записи источника, "
                     "а нужную ссылку можно будет сразу отправить в загрузки. "
                     "Ссылку из Hydra Launcher можно просто вставить в строку «Ссылка» сверху — "
                     "лаунчер сам подключит источник и покажет игры из неё.",
                bg=C.bg, fg=C.muted, font=font(10), justify="center", wraplength=560,
            ).pack(pady=(6, 16))
            buttons = tk.Frame(box, bg=C.bg)
            buttons.pack()
            make_button(
                buttons, "Каталог источников", self.app.open_source_catalog, kind="primary", padx=16,
            ).pack(side="left", padx=(0, 8))
            make_button(
                buttons, "+ Добавить источник", self.app.open_add_source, kind="secondary", padx=14,
            ).pack(side="left")
            self._build_format_hint(self.sources_container)
            return

        head = tk.Frame(self.sources_container, bg=C.bg)
        head.pack(fill="x", pady=(0, 8), padx=(0, 12))
        tk.Label(
            head, text="Подключённые источники · {}".format(len(sources)),
            bg=C.bg, fg=C.muted, font=font(9),
        ).pack(side="left")
        if self.selected_id == self.ALL_SOURCES:
            tk.Label(
                head, text="Режим: поиск по всем источникам", bg=C.bg, fg=C.green, font=font(9, "bold"),
            ).pack(side="left", padx=(14, 0))
        else:
            make_button(
                head, "Искать по всем источникам", self._select_all_sources,
                kind="secondary", size=9, padx=10, pady=4,
            ).pack(side="left", padx=(14, 0))
        for source in sources:
            self._build_source_card(source)

    def _build_format_hint(self, parent):
        hint = tk.Frame(
            parent, bg=C.card, highlightthickness=1, highlightbackground=C.border, padx=16, pady=12,
        )
        hint.pack(fill="x", padx=(0, 12), pady=(0, 10))
        tk.Label(
            hint, text="Формат JSON (как Download Sources в Hydra Launcher):",
            bg=C.card, fg=C.text, font=font(10, "bold"), anchor="w",
        ).pack(anchor="w")
        example = (
            "{\n"
            "  \"name\": \"Мой источник\",\n"
            "  \"downloads\": [\n"
            "    { \"title\": \"Название игры\",\n"
            "      \"uris\": [\"magnet:?xt=urn:btih:...\"],\n"
            "      \"uploadDate\": \"2026-01-01T00:00:00.000Z\",\n"
            "      \"fileSize\": \"1.50 GB\" }\n"
            "  ]\n"
            "}"
        )
        tk.Label(
            hint, text=example, bg=C.panel, fg=C.muted, font=font(8),
            anchor="w", justify="left", padx=12, pady=8,
        ).pack(fill="x", pady=(8, 6))
        tk.Label(
            hint,
            text="Также подойдут массив записей в корне или поля-синонимы (items/games, urls/links, url/magnet). "
                 "Ссылки magnet и .torrent скачиваются сразу, остальные http(s)-ссылки открываются в браузере.",
            bg=C.card, fg=C.dim, font=font(8), anchor="w", justify="left", wraplength=700,
        ).pack(anchor="w")

    def _build_source_card(self, source):
        source_id = source["id"]
        selected = source_id == self.selected_id
        card = tk.Frame(
            self.sources_container, bg=C.card, highlightthickness=1,
            highlightbackground=C.accent if selected else C.border, padx=14, pady=11,
        )
        card.pack(fill="x", padx=(0, 12), pady=(0, 8))

        top = tk.Frame(card, bg=C.card)
        top.pack(fill="x")
        status_text, status_color = self._source_status(source)
        tk.Label(top, text=status_text, bg=C.card, fg=status_color, font=font(9, "bold")).pack(side="right")
        tk.Label(
            top, text=source.get("name") or "JSON-источник", bg=C.card, fg=C.text,
            font=font(12, "bold"), anchor="w", justify="left", wraplength=430,
        ).pack(side="left")
        type_text = "JSON URL" if source.get("kind") == "url" else "JSON файл"
        tk.Label(
            top, text=type_text, bg=C.card_alt, fg=C.muted, font=font(8), padx=8, pady=2,
        ).pack(side="left", padx=(10, 0))

        tk.Label(
            card, text=shorten_path(source.get("url", ""), 96), bg=C.card, fg=C.dim,
            font=font(8), anchor="w", justify="left",
        ).pack(fill="x", pady=(5, 0))

        meta = "Записей: {}  ·  Обновлён: {}".format(
            int(source.get("count") or 0), source.get("updated_at") or "—"
        )
        if source.get("skipped"):
            meta += "  ·  пропущено записей: {}".format(int(source.get("skipped") or 0))
        tk.Label(card, text=meta, bg=C.card, fg=C.muted, font=font(9), anchor="w").pack(fill="x", pady=(5, 0))

        if source.get("error"):
            tk.Label(
                card, text="Ошибка: {}".format(source["error"]), bg=C.card, fg=C.red, font=font(9),
                anchor="w", justify="left", wraplength=660,
            ).pack(fill="x", pady=(4, 0))

        actions = tk.Frame(card, bg=C.card)
        actions.pack(fill="x", pady=(9, 0))
        if selected:
            tk.Label(actions, text="Выбран — записи ниже", bg=C.card, fg=C.green, font=font(9, "bold")).pack(
                side="left", padx=(0, 12)
            )
        else:
            make_button(
                actions, "Открыть записи", lambda sid=source_id: self._select_source(sid),
                kind="secondary", size=9, padx=11, pady=5,
            ).pack(side="left", padx=(0, 8))

        refresh_btn = make_button(
            actions, "Загрузка…" if source.get("status") == "loading" else "Обновить",
            lambda sid=source_id: self.app.sync_source(sid),
            kind="secondary", size=9, padx=11, pady=5,
        )
        if source.get("status") == "loading":
            refresh_btn.configure(state="disabled")
        refresh_btn.pack(side="left", padx=(0, 8))
        make_button(
            actions, "Удалить", lambda sid=source_id: self.app.delete_source_by_id(sid),
            kind="danger", size=9, padx=11, pady=5,
        ).pack(side="left")

    def _render_items(self):
        for child in self.items_container.winfo_children():
            child.destroy()
        sources = list(self.app.store.sources)
        is_all = self.selected_id == self.ALL_SOURCES and bool(sources)
        source = None
        if not is_all and self.selected_id:
            source = self.app.store.get_source(self.selected_id)
        if source is None and not is_all:
            if self._search_packed:
                self.search_row.pack_forget()
                self._search_packed = False
            self._info_var.set("")
            return
        if not self._search_packed:
            self.search_row.pack(fill="x", padx=(0, 12), pady=(8, 10), before=self.items_container)
            self._search_packed = True

        scope_sources = sources if is_all else [source]
        query = self.query.get().strip()
        query_low = query.casefold()
        entries = []
        total = 0
        for sc in scope_sources:
            items = self._get_items(sc["id"])
            total += len(items)
            if query_low:
                source_name = (sc.get("name") or "").casefold()
                for index, item in enumerate(items):
                    haystack = "{} {} {}".format(
                        item.get("title") or "", item.get("description") or "", source_name
                    ).casefold()
                    if query_low in haystack:
                        entries.append((sc["id"], index, item))
            else:
                for index, item in enumerate(items):
                    entries.append((sc["id"], index, item))

        matched = len(entries)
        if total:
            shown_count = min(self._limit, matched)
            if is_all:
                self._info_var.set(
                    "Показано {} из {}  ·  всего в источниках {}".format(shown_count, matched, total)
                )
            else:
                self._info_var.set(
                    "Показано {} из {}  ·  всего в источнике {}".format(shown_count, matched, total)
                )
        else:
            self._info_var.set("")

        if is_all:
            if not entries:
                if query:
                    self._build_message(
                        "По запросу «{}» ничего не найдено во всех источниках.".format(query),
                        C.muted, button_text="Сбросить поиск", command=self._clear_query,
                    )
                elif any(s.get("status") == "loading" for s in sources):
                    self._build_message("Загрузка JSON-источников…", C.blue)
                elif total == 0:
                    self._build_message(
                        "В подключённых источниках пока нет записей. Обновите источники или добавьте новый JSON-фид.",
                        C.muted, button_text="Обновить все", command=self.app.sync_all_sources,
                    )
                else:
                    self._build_message("В подключённых источниках пока нет записей.", C.muted)
                return
        else:
            status = source.get("status")
            if total == 0:
                if status == "loading":
                    self._build_message("Загрузка JSON-источника…", C.blue)
                elif status == "error":
                    self._build_message(
                        "Не удалось загрузить источник:\n{}".format(source.get("error") or "неизвестная ошибка"),
                        C.red, button_text="Повторить", command=lambda sid=source["id"]: self.app.sync_source(sid),
                    )
                elif status == "never":
                    self._build_message(
                        "Источник ещё не загружен. Нажмите «Обновить», чтобы получить список записей.",
                        C.muted, button_text="Загрузить сейчас", command=lambda sid=source["id"]: self.app.sync_source(sid),
                    )
                else:
                    self._build_message("В этом источнике пока нет записей.", C.muted)
                return
            if not entries:
                self._build_message(
                    "По запросу «{}» ничего не найдено.".format(query),
                    C.muted, button_text="Сбросить поиск", command=self._clear_query,
                )
                return

        shown = entries[:self._limit]
        for source_id, index, item in shown:
            self._build_item_card(source_id, index, item, show_source=is_all)

        remaining = matched - len(shown)
        if remaining > 0:
            row = tk.Frame(self.items_container, bg=C.bg)
            row.pack(fill="x", padx=(0, 12), pady=(2, 14))
            make_button(
                row,
                "Показать ещё {} (осталось {})".format(min(self.PAGE_SIZE, remaining), remaining),
                self._show_more, kind="secondary",
            ).pack()

    def _build_message(self, text, color, button_text=None, command=None):
        box = tk.Frame(self.items_container, bg=C.bg)
        box.pack(fill="x", padx=(0, 12), pady=22)
        tk.Label(
            box, text=text, bg=C.bg, fg=color, font=font(10), justify="center", wraplength=640,
        ).pack()
        if button_text and command:
            make_button(box, button_text, command, kind="secondary").pack(pady=(12, 0))

    def _build_item_card(self, source_id, index, item, show_source=False):
        card = tk.Frame(
            self.items_container, bg=C.card, highlightthickness=1, highlightbackground=C.border,
            padx=14, pady=11,
        )
        card.pack(fill="x", padx=(0, 12), pady=(0, 8))

        uris = item.get("uris") or []
        is_feed = bool(uris) and all(looks_like_source_feed(uri) for uri in uris)
        right = tk.Frame(card, bg=C.card)
        right.pack(side="right", padx=(12, 0), anchor="n")
        make_button(
            right, "Подключить" if is_feed else "Скачать",
            lambda sid=source_id, idx=index: self.app.open_source_item(sid, idx),
            kind="primary", size=9, padx=12, pady=6, width=11 if is_feed else 9,
        ).pack()

        left = tk.Frame(card, bg=C.card)
        left.pack(side="left", fill="both", expand=True)
        tk.Label(
            left, text=item.get("title") or "Без названия", bg=C.card, fg=C.text,
            font=font(11, "bold"), anchor="w", justify="left", wraplength=500,
        ).pack(anchor="w", fill="x")

        badges = tk.Frame(left, bg=C.card)
        badges.pack(anchor="w", fill="x", pady=(5, 0))
        if show_source:
            src = self.app.store.get_source(source_id)
            if src:
                self._badge(badges, "Источник: {}".format((src.get("name") or "JSON")[:30]), C.accent, C.accent_soft)
        has_torrent = any(is_torrent_uri(uri) for uri in uris)
        if is_feed:
            self._badge(badges, "JSON-источник", C.accent, C.accent_soft)
        else:
            self._badge(badges, "Торрент" if has_torrent else "Ссылки", C.green if has_torrent else C.yellow, C.card)
        if item.get("file_size"):
            self._badge(badges, "Размер: {}".format(item["file_size"]), C.text, C.card_alt)
        if item.get("upload_date"):
            self._badge(badges, str(item["upload_date"])[:10], C.muted, C.card_alt)
        if len(uris) > 1:
            self._badge(badges, "Ссылок: {}".format(len(uris)), C.muted, C.card_alt)

        description = (item.get("description") or "").strip()
        if description:
            if len(description) > 180:
                description = description[:177].rstrip() + "…"
            tk.Label(
                left, text=description, bg=C.card, fg=C.muted, font=font(9),
                anchor="w", justify="left", wraplength=500,
            ).pack(anchor="w", fill="x", pady=(5, 0))

        if uris:
            preview = shorten_path(uris[0], 76)
            if len(uris) > 1:
                preview += "  (+ ещё {})".format(len(uris) - 1)
            tk.Label(
                left, text=preview, bg=C.card, fg=C.dim, font=font(8), anchor="w", justify="left",
            ).pack(anchor="w", fill="x", pady=(5, 0))

    @staticmethod
    def _badge(parent, text, fg, bg):
        tk.Label(
            parent, text=text, bg=bg, fg=fg, font=font(8), padx=7, pady=2,
        ).pack(side="left", padx=(0, 6))


class SettingsPage(tk.Frame):
    """Страница «Настройки»."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C.bg)
        self.app = app

        header = tk.Frame(self, bg=C.bg)
        header.pack(fill="x", padx=28, pady=(22, 8))
        tk.Label(header, text="Настройки", bg=C.bg, fg=C.text, font=font(24, "bold"), anchor="w").pack(anchor="w")
        tk.Label(
            header, text="Папки загрузок, поведение торрентов, CSS-тема и служебная информация",
            bg=C.bg, fg=C.muted, font=font(9), anchor="w",
        ).pack(anchor="w", pady=(3, 0))

        self.scroll = ScrollableFrame(self, bg=C.bg)
        self.scroll.pack(fill="both", expand=True, padx=(28, 12), pady=(8, 14))
        body = self.scroll.body

        form = tk.Frame(
            body, bg=C.card, highlightthickness=1, highlightbackground=C.border, padx=20, pady=18,
        )
        form.pack(fill="x", padx=(0, 12))
        form.grid_columnconfigure(1, weight=1)

        self.download_var = tk.StringVar()
        self.auto_add_var = tk.BooleanVar()
        self.external_var = tk.BooleanVar()

        tk.Label(form, text="Папка загрузок", bg=C.card, fg=C.muted, font=font(10)).grid(
            row=0, column=0, sticky="w", padx=(0, 14), pady=6
        )
        folder_row = tk.Frame(form, bg=C.card)
        folder_row.grid(row=0, column=1, sticky="ew", pady=6)
        self.download_entry = make_entry(folder_row, self.download_var)
        self.download_entry.pack(side="left", fill="x", expand=True)
        make_button(folder_row, "Обзор…", self._browse_download_dir, kind="secondary", padx=10, pady=5).pack(
            side="left", padx=(8, 0)
        )

        make_checkbutton(
            form, "Автоматически добавлять игру в библиотеку после завершения загрузки",
            self.auto_add_var, bg=C.card,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 2))

        make_checkbutton(
            form, "Автоматически открывать ссылку во внешнем торрент-клиенте, если libtorrent недоступен",
            self.external_var, bg=C.card,
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 8))

        tk.Frame(form, bg=C.border, height=1).grid(row=3, column=0, columnspan=2, sticky="ew", pady=12)

        self.engine_info = tk.Label(
            form, text="", bg=C.card, fg=C.text, font=font(9), anchor="w", justify="left", wraplength=680,
        )
        self.engine_info.grid(row=4, column=0, columnspan=2, sticky="w", pady=3)
        self.pillow_info = tk.Label(form, text="", bg=C.card, fg=C.text, font=font(9), anchor="w", justify="left")
        self.pillow_info.grid(row=5, column=0, columnspan=2, sticky="w", pady=3)
        self.data_info = tk.Label(form, text="", bg=C.card, fg=C.text, font=font(9), anchor="w", justify="left")
        self.data_info.grid(row=6, column=0, columnspan=2, sticky="w", pady=3)

        info_buttons = tk.Frame(form, bg=C.card)
        info_buttons.grid(row=7, column=0, columnspan=2, sticky="w", pady=(12, 0))
        make_button(info_buttons, "Открыть папку данных", self.app.open_data_folder, kind="secondary", size=9, padx=10, pady=5).pack(
            side="left", padx=(0, 8)
        )
        make_button(info_buttons, "Открыть папку загрузок", self.app.open_download_folder, kind="secondary", size=9, padx=10, pady=5).pack(
            side="left"
        )

        backup_card = tk.Frame(
            body, bg=C.card, highlightthickness=1, highlightbackground=C.border, padx=20, pady=16,
        )
        backup_card.pack(fill="x", padx=(0, 12), pady=(12, 0))
        tk.Label(
            backup_card, text="Библиотека и резервные копии", bg=C.card, fg=C.text,
            font=font(11, "bold"), anchor="w",
        ).pack(anchor="w")
        tk.Label(
            backup_card,
            text="Экспорт сохраняет игры, коллекции, избранное, наигранное время и обложки в один JSON-файл. "
                 "Импорт добавляет игры из такого файла или простого списка (title + exe), пропуская дубликаты по пути к exe.",
            bg=C.card, fg=C.muted, font=font(9), anchor="w", justify="left", wraplength=660,
        ).pack(anchor="w", pady=(5, 10))
        backup_buttons = tk.Frame(backup_card, bg=C.card)
        backup_buttons.pack(anchor="w")
        make_button(
            backup_buttons, "Экспортировать библиотеку…", self.app.export_library_dialog,
            kind="secondary", size=9, padx=10, pady=5,
        ).pack(side="left", padx=(0, 8))
        make_button(
            backup_buttons, "Импортировать библиотеку…", self.app.import_library_dialog,
            kind="secondary", size=9, padx=10, pady=5,
        ).pack(side="left")

        css_card = tk.Frame(
            body, bg=C.card, highlightthickness=1, highlightbackground=C.border, padx=20, pady=16,
        )
        css_card.pack(fill="x", padx=(0, 12), pady=(12, 0))
        tk.Label(
            css_card, text="Пользовательский CSS — тема в стиле Hydra", bg=C.card, fg=C.text,
            font=font(11, "bold"), anchor="w",
        ).pack(anchor="w")
        tk.Label(
            css_card,
            text=(
                "Напишите CSS как для Hydra — цвета, фон, шрифт и радиусы применятся сразу после «Применить CSS». "
                "Поддерживаются :root-переменные (--bg, --sidebar, --panel, --card, --card-alt, --card-hover, --border, "
                "--accent, --accent-hover, --accent-soft, --accent-text, --text, --muted, --dim, --green, --red, --yellow, "
                "--blue, --radius-button, --radius-input, --radius-card, --font-family) и Hydra-селекторы "
                "(body, .sidebar, .sidebar__menu-item--active, .title-bar, .header__search, "
                ".text-field-container__text-field--dark, .container__content, .button--primary, .button--outline, "
                ".button--dark, .button--danger, .game-card, .game-item, .library-game-card__wrapper, .modal, .toast). "
                "Свойства: background/background-color, color, border-color, border-radius, font-family. "
                "Градиенты, url(), blur и анимации в Tk не поддерживаются. Файл сохраняется в custom.css в папке данных."
            ),
            bg=C.card, fg=C.muted, font=font(9), anchor="w", justify="left", wraplength=700,
        ).pack(anchor="w", pady=(5, 8))
        self.css_enabled_var = tk.BooleanVar(value=True)
        make_checkbutton(
            css_card, "Включить пользовательский CSS", self.css_enabled_var, bg=C.card,
        ).pack(anchor="w", pady=(0, 8))
        css_editor = tk.Frame(css_card, bg=C.bg, highlightthickness=1, highlightbackground=C.border)
        css_editor.pack(fill="x")
        self.css_text = tk.Text(
            css_editor, height=11, bg=C.panel, fg=C.text, insertbackground=C.text,
            relief="flat", bd=0, highlightthickness=0, wrap="none", undo=True,
            selectbackground=C.accent, selectforeground=C.accent_text, font=("Consolas", 9),
            padx=10, pady=8,
        )
        self.css_text.pack(side="left", fill="both", expand=True)
        css_scroll = ttk.Scrollbar(
            css_editor, orient="vertical", command=self.css_text.yview,
            style="Sunshine.Vertical.TScrollbar",
        )
        css_scroll.pack(side="right", fill="y")
        self.css_text.configure(yscrollcommand=css_scroll.set)
        self.css_status = tk.Label(
            css_card, text="", bg=C.card, fg=C.muted, font=font(8),
            anchor="w", justify="left", wraplength=700,
        )
        self.css_status.pack(anchor="w", fill="x", pady=(6, 8))
        css_buttons = tk.Frame(css_card, bg=C.card)
        css_buttons.pack(anchor="w")
        make_button(
            css_buttons, "Применить CSS", self._apply_css, kind="primary", size=9, padx=12, pady=6,
        ).pack(side="left")
        make_button(
            css_buttons, "Сбросить к стандартной теме", self._reset_css,
            kind="secondary", size=9, padx=10, pady=6,
        ).pack(side="left", padx=(8, 0))
        make_button(
            css_buttons, "Вставить пример Hydra", self._fill_css_example,
            kind="secondary", size=9, padx=10, pady=6,
        ).pack(side="left", padx=(8, 0))


        tk.Label(
            body,
            text=(
                "Необязательные компоненты (устанавливаются вручную):\n"
                "  pip install libtorrent   — встроенный торрент-движок;\n"
                "  pip install Pillow       — обложки JPG/BMP/WebP (PNG и GIF работают без неё).\n"
                "Без libtorrent лаунчер передаёт magnet и .torrent внешнему торрент-клиенту Windows."
            ),
            bg=C.bg, fg=C.dim, font=font(9), anchor="w", justify="left", wraplength=660,
        ).pack(fill="x", padx=(0, 12), pady=(14, 8))

        save_row = tk.Frame(body, bg=C.bg)
        save_row.pack(fill="x", padx=(0, 12), pady=(2, 10))
        make_button(save_row, "Сохранить настройки", self._save, kind="primary", padx=18).pack(side="left")

    def on_show(self):
        settings = self.app.store.settings
        self.download_var.set(settings.get("download_dir", ""))
        self.auto_add_var.set(bool(settings.get("auto_add_downloads", True)))
        self.external_var.set(bool(settings.get("external_fallback", True)))
        self._update_info()
        self.css_enabled_var.set(bool(settings.get("custom_css_enabled", True)))
        self.css_text.delete("1.0", "end")
        self.css_text.insert("1.0", self.app.store.load_custom_css())
        self._update_css_info()
        self.scroll.scroll_to_top()

    def _update_info(self):
        engine = self.app.engine
        if engine.available:
            version = " {}".format(engine.version) if engine.version else ""
            self.engine_info.configure(text="libtorrent: подключён{}".format(version), fg=C.green)
        else:
            self.engine_info.configure(
                text="libtorrent: {} — используется внешний торрент-клиент.  Подробности: %APPDATA%\\SunshineLauncher\\launcher.log".format(
                    engine_failure_reason(engine.error, limit=320)
                ),
                fg=C.yellow,
            )
        if HAS_PIL:
            self.pillow_info.configure(text="Pillow: установлен — поддерживаются JPG, BMP, WebP", fg=C.green)
        else:
            self.pillow_info.configure(text="Pillow: не установлен — обложки PNG и GIF", fg=C.muted)
        self.data_info.configure(text="Папка данных: {}".format(self.app.store.data_dir), fg=C.muted)

    def _browse_download_dir(self):
        initial = self.download_var.get().strip()
        if not os.path.isdir(initial):
            initial = os.path.expanduser("~")
        path = filedialog.askdirectory(parent=self, title="Выберите папку загрузок", initialdir=initial)
        if path:
            self.download_var.set(os.path.abspath(path))

    def _update_css_info(self):
        result = getattr(self.app, "last_theme_result", None) or {}
        ok = result.get("ok", True)
        message = result.get("message") or "Стандартная тема Hydra"
        try:
            code = self.css_text.get("1.0", "end-1c")
        except Exception:
            code = ""
        lines = len([line for line in code.splitlines() if line.strip()]) if code.strip() else 0
        prefix = "Строк CSS: {}  ·  ".format(lines) if lines else ""
        color = C.red if not ok else (C.green if result.get("applied") else C.muted)
        try:
            self.css_status.configure(text=prefix + message, fg=color)
        except Exception:
            pass

    def _apply_css(self):
        code = self.css_text.get("1.0", "end-1c")
        enabled = bool(self.css_enabled_var.get())
        result = self.app.save_custom_css(code, enabled)
        try:
            self.app.set_status("CSS применён: {}".format(result.get("message", "")), temp=True)
        except Exception:
            pass

    def _reset_css(self):
        self.css_text.delete("1.0", "end")
        self.css_enabled_var.set(True)
        self.app.save_custom_css("", True)
        try:
            self.app.set_status("Стандартная тема Hydra восстановлена", temp=True)
        except Exception:
            pass

    def _fill_css_example(self):
        self.css_text.delete("1.0", "end")
        self.css_text.insert("1.0", EXAMPLE_CSS)
        try:
            self.css_status.configure(
                text="Пример вставлен — нажмите «Применить CSS»", fg=C.accent,
            )
        except Exception:
            pass

    def _save(self):
        folder = self.download_var.get().strip()
        if not folder:
            messagebox.showerror("Не указана папка", "Укажите папку загрузок.", parent=self.app.root)
            return
        folder = os.path.abspath(os.path.expanduser(folder))
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("Не удалось создать папку", "{}\n\n{}".format(folder, exc), parent=self.app.root)
            return
        self.download_var.set(folder)
        self.app.store.save_settings({
            "download_dir": folder,
            "auto_add_downloads": bool(self.auto_add_var.get()),
            "external_fallback": bool(self.external_var.get()),
        })
        self.app.set_status("Настройки сохранены", temp=True)
        self._update_info()


# --------------------------------------------------------------------- приложение

class LauncherApp:
    """Главное окно и связка UI <-> хранилище <-> торрент-движок."""

    QUICK_PLACEHOLDER = (
        "magnet:…  |  https://…/file.torrent  |  hydralauncher://…  |  ссылка Hydra Launcher"
    )

    def __init__(self, root, store=None):
        self.root = root
        self.store = store or LauncherStore()
        self.engine = TorrentEngine()
        if not self.engine.available:
            log_message(
                self.store,
                "libtorrent недоступен, используется внешний торрент-клиент. Причина: {}".format(
                    self.engine.error or "неизвестная ошибка"
                ),
            )
        self._closing = False
        self._tick_job = None
        self._status_job = None
        self._page = None
        self._pages = {}
        self._nav = {}
        self._nav_downloads_text = ""
        self._icon = None
        self._source_queue = queue.Queue()
        self._running_processes = []
        self._quick_placeholder_active = True
        self._hydra_cache = {}
        self._hydra_loading = set()
        self._hydra_queue = queue.Queue()
        self._big_picture = None
        try:
            self.hydra_api = HydraApi(self.store.data_dir)
        except Exception:
            self.hydra_api = None
        self.last_theme_result = None
        try:
            self.last_theme_result = apply_custom_css_file(self.store)
        except Exception as exc:
            log_error(self.store, "apply_custom_theme", exc)

        init_styles(self.root)
        self._build_window()
        self._build_sidebar()
        self._build_main()
        self._bind_shortcuts()

        self._restore_engine_tasks()
        self.show_page("library")
        self._update_nav_badges()
        self._tick()

    # ------------------------------------------------------------------ окно
    def _build_window(self):
        self.root.title(APP_NAME)
        self.root.configure(bg=C.bg)
        self.root.minsize(960, 600)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        try:
            self._icon = self._make_icon()
            self.root.iconphoto(True, self._icon)
        except Exception:
            self._icon = None
        self._apply_geometry(self.store.settings.get("geometry") or "1120x680")

    def _make_icon(self):
        icon = tk.PhotoImage(width=32, height=32)
        icon.put(C.accent, to=(0, 0, 32, 32))
        icon.put(C.accent_soft, to=(5, 5, 27, 27))
        icon.put(C.yellow, to=(11, 11, 21, 21))
        return icon

    def _apply_geometry(self, geometry):
        width, height, x, y = 1120, 680, None, None
        if geometry and GEOMETRY_RE.match(geometry):
            try:
                size_part = geometry.split("+")[0].split("-")[0]
                width, height = [int(v) for v in size_part.lower().split("x")]
                offsets = re.findall(r"[+-]\d+", geometry[len(size_part):])
                if len(offsets) == 2:
                    x, y = int(offsets[0]), int(offsets[1])
            except Exception:
                width, height, x, y = 1120, 680, None, None
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        width = max(960, min(width, sw - 20))
        height = max(600, min(height, sh - 80))
        if x is None or y is None:
            x = max(0, (sw - width) // 2)
            y = max(0, (sh - height) // 2 - 20)
        x = max(0, min(x, sw - width - 8))
        y = max(0, min(y, sh - height - 48))
        self.root.geometry("{}x{}+{}+{}".format(width, height, x, y))

    def _build_sidebar(self):
        sidebar = tk.Frame(self.root, bg=C.sidebar, width=216)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        self.sidebar = sidebar

        brand = tk.Frame(sidebar, bg=C.sidebar)
        brand.pack(fill="x", padx=20, pady=(22, 16))
        tk.Label(brand, text="SUNSHINE", bg=C.sidebar, fg=C.text, font=font(17, "bold"), anchor="w").pack(anchor="w")
        tk.Label(brand, text="LAUNCHER · 1.1.5", bg=C.sidebar, fg=C.accent, font=font(8, "bold"), anchor="w").pack(
            anchor="w", pady=(2, 0)
        )
        tk.Frame(sidebar, bg=C.border, height=1).pack(fill="x", padx=16, pady=(0, 12))

        nav_items = [
            ("library", "▦  Библиотека"),
            ("catalog", "▣  Каталог"),
            ("hydra", "◆  Hydra"),
            ("downloads", "↓  Загрузки"),
            ("sources", "⇄  Sources"),
            ("settings", "⚙  Настройки"),
        ]
        for key, title in nav_items:
            item = tk.Frame(sidebar, bg=C.sidebar)
            item.pack(fill="x", padx=10, pady=2)
            bar = tk.Frame(item, width=3, bg=C.sidebar)
            bar.pack(side="left", fill="y", pady=6)
            btn = make_button(
                item, title, lambda k=key: self.show_page(k), kind="ghost", size=11,
                padx=12, pady=9, anchor="w",
            )
            btn.pack(side="left", fill="x", expand=True, padx=(4, 0))
            btn.bind("<Enter>", lambda _e, k=key: self._nav_hover(k, True))
            btn.bind("<Leave>", lambda _e, k=key: self._nav_hover(k, False))
            self._nav[key] = (item, bar, btn)

        bottom = tk.Frame(sidebar, bg=C.sidebar)
        bottom.pack(side="bottom", fill="x", padx=18, pady=16)
        tk.Frame(bottom, bg=C.border, height=1).pack(fill="x", pady=(0, 12))
        if self.engine.available:
            version = " {}".format(self.engine.version) if self.engine.version else ""
            engine_text = "Движок: libtorrent{}".format(version)
            engine_color = C.green
        else:
            engine_text = "Движок: внешний торрент-клиент"
            engine_color = C.yellow
        tk.Label(
            bottom, text=engine_text, bg=C.sidebar, fg=engine_color, font=font(9, "bold"),
            anchor="w", justify="left", wraplength=180,
        ).pack(anchor="w")
        if not self.engine.available:
            tk.Label(
                bottom,
                text="libtorrent: {}".format(engine_failure_reason(self.engine.error, limit=110)),
                bg=C.sidebar, fg=C.dim, font=font(8), anchor="w", justify="left", wraplength=180,
            ).pack(anchor="w", pady=(3, 0))
        tk.Label(
            bottom, text="Версия {} · Python 3.8 / Windows 7+".format(__version__),
            bg=C.sidebar, fg=C.dim, font=font(8), anchor="w", justify="left", wraplength=180,
        ).pack(anchor="w", pady=(6, 0))

    def _nav_hover(self, key, entering):
        if key == self._page:
            return
        _item, _bar, btn = self._nav[key]
        btn.configure(fg=C.text if entering else C.muted)

    def _build_main(self):
        main = tk.Frame(self.root, bg=C.bg)
        main.pack(side="left", fill="both", expand=True)
        main.grid_rowconfigure(1, weight=1)
        main.grid_columnconfigure(0, weight=1)

        # Глобальная строка быстрой вставки ссылки (Fluent command bar).
        titlebar_bg = getattr(C, "titlebar", C.sidebar)
        quick = tk.Frame(main, bg=titlebar_bg)
        quick.grid(row=0, column=0, sticky="ew")
        quick_inner = tk.Frame(quick, bg=titlebar_bg)
        quick_inner.pack(fill="x", padx=24, pady=(10, 8))
        tk.Label(
            quick_inner, text="Ссылка", bg=titlebar_bg, fg=C.muted, font=font(9, "bold"),
        ).pack(side="left", padx=(0, 10))
        self.quick_entry = make_entry(quick_inner, width=40)
        self.quick_entry.configure(fg=C.dim)
        self.quick_entry.insert(0, self.QUICK_PLACEHOLDER)
        self.quick_entry.pack(side="left", fill="x", expand=True)
        self.quick_entry.bind("<FocusIn>", self._quick_focus_in)
        self.quick_entry.bind("<FocusOut>", self._quick_focus_out)
        self.quick_entry.bind("<Return>", lambda _e: self._open_quick_link())
        make_button(
            quick_inner, "Вставить", self._paste_quick_link, kind="secondary", size=9, padx=12, pady=6,
        ).pack(side="left", padx=(8, 0))
        make_button(
            quick_inner, "Открыть", self._open_quick_link, kind="primary", size=9, padx=16, pady=6,
        ).pack(side="left", padx=(6, 0))
        make_button(
            quick_inner, "Big Picture", self.open_big_picture, kind="secondary", size=9, padx=12, pady=6,
        ).pack(side="left", padx=(6, 0))
        tk.Frame(main, bg=C.border, height=1).grid(row=0, column=0, sticky="sew")

        self.page_container = tk.Frame(main, bg=C.bg)
        self.page_container.grid(row=1, column=0, sticky="nsew")
        self.page_container.grid_rowconfigure(0, weight=1)
        self.page_container.grid_columnconfigure(0, weight=1)

        self.status_var = tk.StringVar(value="Готово")
        status = tk.Label(
            main, textvariable=self.status_var, bg=C.sidebar, fg=C.muted,
            font=font(9), anchor="w", padx=16, pady=5,
        )
        status.grid(row=2, column=0, sticky="ew")

        self.library_page = LibraryPage(self.page_container, self)
        self.catalog_page = CatalogPage(self.page_container, self)
        self.hydra_page = HydraPage(self.page_container, self)
        self.downloads_page = DownloadsPage(self.page_container, self)
        self.sources_page = SourcesPage(self.page_container, self)
        self.settings_page = SettingsPage(self.page_container, self)
        self._pages = {
            "library": self.library_page,
            "catalog": self.catalog_page,
            "hydra": self.hydra_page,
            "downloads": self.downloads_page,
            "sources": self.sources_page,
            "settings": self.settings_page,
        }
        for page in self._pages.values():
            page.grid(row=0, column=0, sticky="nsew")

    def _bind_shortcuts(self):
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        self.root.bind("<Control-t>", lambda _e: self.open_add_torrent())
        self.root.bind("<Control-n>", lambda _e: self.open_add_game())
        self.root.bind("<Control-j>", lambda _e: self.open_add_source())
        self.root.bind("<F5>", lambda _e: self._refresh_current_page())
        self.root.bind("<F11>", lambda _e: self._toggle_big_picture())

    def open_big_picture(self):
        """Открывает полноэкранный ТВ-режим Big Picture (кнопка в шапке или F11)."""
        if self._big_picture is not None:
            try:
                self._big_picture.focus_force()
            except Exception:
                pass
            return
        try:
            self._big_picture = BigPictureWindow(
                self.root, self,
                brand_title="SUNSHINE",
                brand_subtitle="BIG PICTURE  ·  1.1.5",
                on_close=self._on_big_picture_closed,
            )
        except Exception as exc:
            log_error(self.store, "big_picture", exc)
            self._big_picture = None
            messagebox.showerror(
                "Big Picture",
                "Не удалось открыть режим Big Picture:\n{}".format(exc),
                parent=self.root,
            )

    def _toggle_big_picture(self):
        if self._big_picture is not None:
            self._big_picture.close()
        else:
            self.open_big_picture()

    def _on_big_picture_closed(self, window):
        if self._big_picture is window:
            self._big_picture = None
        if self._closing:
            return
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _refresh_current_page(self):
        page = self._pages.get(self._page)
        if page is not None and hasattr(page, "on_show"):
            page.on_show()

    def _on_mousewheel(self, event):
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return
        while widget is not None:
            if isinstance(widget, ScrollableFrame):
                widget.scroll(event.delta)
                return
            try:
                widget = widget.master
            except Exception:
                return

    # ------------------------------------------------------------------ навигация / статус
    def show_page(self, name):
        page = self._pages.get(name)
        if page is None:
            return
        self._page = name
        for key, (_item, bar, btn) in self._nav.items():
            bar.configure(bg=C.sidebar)
            if key == name:
                btn.configure(bg=C.card_hover, hover=C.card_hover, fg=C.text)
            else:
                btn.configure(bg=C.sidebar, hover=C.card, fg=C.muted)
        page.tkraise()
        if hasattr(page, "on_show"):
            page.on_show()

    def set_status(self, text, temp=False):
        self.status_var.set(text)
        if self._status_job is not None:
            try:
                self.root.after_cancel(self._status_job)
            except Exception:
                pass
            self._status_job = None
        if temp:
            self._status_job = self.root.after(6000, self._reset_status)

    def _reset_status(self):
        self._status_job = None
        self.status_var.set("Готово")

    def _update_nav_badges(self):
        count = 0
        for task in self.store.downloads:
            if task.get("game_id"):
                continue
            if task.get("status") in ("downloading", "queued", "paused"):
                count += 1
            elif task.get("mode") == "external" and task.get("status") == "external":
                count += 1
        text = "↓  Загрузки  ·  {}".format(count) if count else "↓  Загрузки"
        if text != self._nav_downloads_text:
            self._nav_downloads_text = text
            entry = self._nav.get("downloads")
            if entry:
                entry[2].configure(text=text)

    # ------------------------------------------------------------------ библиотека
    def _find_game(self, game_id):
        return self.store.get_game(game_id)

    def open_add_game(self):
        dialog = AddGameDialog(self.root, self.store)
        data = dialog.show(focus=dialog.title_entry)
        if not data:
            return
        try:
            game = self.store.add_game(
                title=data["title"], exe=data["exe"], args=data["args"], workdir=data["workdir"],
                description=data["description"], cover_source=data["cover_source"], source="manual",
                collection=data.get("collection", ""),
            )
        except Exception as exc:
            messagebox.showerror("Не удалось добавить игру", str(exc), parent=self.root)
            return
        self.library_page.refresh()
        self.set_status("Игра «{}» добавлена в библиотеку".format(game["title"]), temp=True)

    def toggle_favorite_by_id(self, game_id):
        game = self.store.toggle_favorite(game_id)
        if game is None:
            self.library_page.refresh()
            return
        self.library_page.refresh()
        if game.get("favorite"):
            self.set_status("«{}» добавлена в избранное".format(game.get("title", "")), temp=True)
        else:
            self.set_status("«{}» убрана из избранного".format(game.get("title", "")), temp=True)

    def export_library_dialog(self):
        if not self.store.library:
            messagebox.showinfo("Библиотека пуста", "В библиотеке нет игр для экспорта.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Экспорт библиотеки в JSON",
            defaultextension=".json",
            initialfile="sunshine2-library.json",
            filetypes=[("JSON-файлы", "*.json"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        try:
            count = self.store.export_library(path)
        except Exception as exc:
            messagebox.showerror("Не удалось экспортировать библиотеку", str(exc), parent=self.root)
            return
        self.set_status("Библиотека экспортирована: {} игр".format(count), temp=True)
        messagebox.showinfo(
            "Экспорт завершён",
            "Сохранено игр: {}\n\nФайл:\n{}".format(count, path),
            parent=self.root,
        )

    def import_library_dialog(self):
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Импорт библиотеки из JSON",
            filetypes=[("JSON-файлы", "*.json"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        try:
            result = self.store.import_library(path)
        except Exception as exc:
            messagebox.showerror("Не удалось импортировать библиотеку", str(exc), parent=self.root)
            return
        self.library_page.refresh()
        self.set_status("Импорт библиотеки: добавлено игр: {}".format(result["added"]), temp=True)
        messagebox.showinfo(
            "Импорт завершён",
            "Добавлено игр: {}\nПропущено (дубликаты или нет названия/exe): {}".format(
                result["added"], result["skipped"]
            ),
            parent=self.root,
        )

    def edit_game_by_id(self, game_id):
        game = self._find_game(game_id)
        if game is None:
            self.library_page.refresh()
            return
        dialog = AddGameDialog(self.root, self.store, game=game)
        data = dialog.show(focus=dialog.title_entry)
        if not data:
            return
        try:
            updated = self.store.update_game(
                game_id, data, cover_source=data.get("cover_source"),
                remove_cover=bool(data.get("remove_cover")),
            )
        except Exception as exc:
            messagebox.showerror("Не удалось сохранить игру", str(exc), parent=self.root)
            return
        self.library_page.refresh()
        self.set_status("Игра «{}» обновлена".format(updated["title"]), temp=True)

    def delete_game_by_id(self, game_id):
        game = self._find_game(game_id)
        if game is None:
            return
        if not messagebox.askyesno(
            "Удалить игру",
            "Удалить «{}» из библиотеки?\n\nФайлы игры на диске останутся.".format(game["title"]),
            parent=self.root,
        ):
            return
        self.store.delete_game(game_id)
        self.library_page.refresh()
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()
        self.set_status("Игра «{}» удалена из библиотеки".format(game["title"]), temp=True)

    def open_game_folder(self, game_id):
        game = self._find_game(game_id)
        if game is None:
            return
        folder = os.path.dirname(game.get("exe", ""))
        self._open_folder(folder)

    def launch_game(self, game, parent=None):
        dlg_parent = parent or self.root
        exe = game.get("exe", "")
        if not exe or not os.path.isfile(exe):
            if not (exe or "").strip():
                messagebox.showinfo(
                    "Игра ещё не скачана",
                    "Игра «{}» добавлена в библиотеку, но файл ещё не указан.\n\n"
                    "Откройте «Каталог», нажмите на игру и выберите «Скачать» — после загрузки игра "
                    "появится в библиотеке и её можно будет запустить. Или укажите путь к .exe "
                    "в настройках игры.".format(game.get("title", "")),
                    parent=dlg_parent,
                )
            else:
                messagebox.showerror(
                    "Игра не найдена",
                    "Не удалось найти файл:\n{}\n\nВозможно, игра перемещена или удалена. Измените путь в настройках игры.".format(exe),
                    parent=dlg_parent,
                )
            return False
        workdir = game.get("workdir") or os.path.dirname(exe)
        if not os.path.isdir(workdir):
            workdir = os.path.dirname(exe)
        args = (game.get("args") or "").strip()
        ext = os.path.splitext(exe)[1].lower()
        process = None
        try:
            if ext in (".exe", ".com"):
                command = '"{}" {}'.format(exe, args) if args else '"{}"'.format(exe)
                process = subprocess.Popen(command, cwd=workdir, close_fds=True)
            elif hasattr(os, "startfile"):
                os.startfile(exe)
            else:
                subprocess.Popen([exe], cwd=workdir)
        except Exception as exc:
            log_error(self.store, "launch_game", exc)
            messagebox.showerror(
                "Не удалось запустить игру",
                "{}\n\nФайл: {}".format(exc, exe),
                parent=dlg_parent,
            )
            return False
        if process is not None:
            self._running_processes.append({
                "game_id": game["id"],
                "proc": process,
                "start": time.monotonic(),
                "title": game.get("title", ""),
            })
        self.store.touch_game(game["id"])
        self.set_status("Запуск: {}".format(game.get("title", "")), temp=True)
        return True

    def is_game_running(self, game_id):
        for entry in self._running_processes:
            if entry["game_id"] == game_id:
                try:
                    if entry["proc"].poll() is None:
                        return True
                except Exception:
                    pass
        return False

    def _poll_running_processes(self, final=False):
        """Начисляет наигранное время завершившимся (или всем при final=True) процессам."""
        if not self._running_processes:
            return False
        changed = False
        remaining = []
        for entry in self._running_processes:
            try:
                finished = final or entry["proc"].poll() is not None
            except Exception:
                finished = True
            if finished:
                elapsed = time.monotonic() - entry["start"]
                self.store.add_playtime(entry["game_id"], elapsed)
                changed = True
            else:
                remaining.append(entry)
        self._running_processes = remaining
        return changed

    def play_game_by_id(self, game_id):
        game = self._find_game(game_id)
        if game is None:
            return
        if self.launch_game(game):
            self.library_page.refresh()

    def open_game_details(self, game_id):
        game = self._find_game(game_id)
        if game is None:
            self.library_page.refresh()
            return
        dialog = GameDetailsDialog(
            self.root, self.store, game, is_running=self.is_game_running(game_id),
        )
        action = dialog.show()
        if action == "play":
            self.play_game_by_id(game_id)
        elif action == "download":
            self.download_library_game(game_id)
        elif action == "favorite":
            self.toggle_favorite_by_id(game_id)
        elif action == "folder":
            self.open_game_folder(game_id)
        elif action == "edit":
            self.edit_game_by_id(game_id)
        elif action == "delete":
            self.delete_game_by_id(game_id)

    # ------------------------------------------------------------------ быстрая ссылка
    def _quick_focus_in(self, _event=None):
        if self._quick_placeholder_active:
            self.quick_entry.delete(0, "end")
            self.quick_entry.configure(fg=C.text)
            self._quick_placeholder_active = False

    def _quick_focus_out(self, _event=None):
        if not self._quick_placeholder_active and not self.quick_entry.get().strip():
            self.quick_entry.delete(0, "end")
            self.quick_entry.insert(0, self.QUICK_PLACEHOLDER)
            self.quick_entry.configure(fg=C.dim)
            self._quick_placeholder_active = True

    def _quick_text(self):
        if self._quick_placeholder_active:
            return ""
        return self.quick_entry.get().strip()

    def _set_quick_text(self, text):
        text = text or ""
        self.quick_entry.delete(0, "end")
        if not text:
            self.quick_entry.insert(0, self.QUICK_PLACEHOLDER)
            self.quick_entry.configure(fg=C.dim)
            self._quick_placeholder_active = True
            try:
                self.root.focus_set()
            except tk.TclError:
                pass
            return
        self.quick_entry.configure(fg=C.text)
        self._quick_placeholder_active = False
        self.quick_entry.insert(0, text)
        self.quick_entry.icursor("end")
        self.quick_entry.focus_set()

    def _paste_quick_link(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            self.set_status("Буфер обмена пуст", temp=True)
            return
        text = (text or "").lstrip("\ufeff").strip()
        if not text:
            self.set_status("Буфер обмена пуст", temp=True)
            return
        if text[0] in "{[":
            self.set_status("Вставлена ссылка Hydra — обрабатываю…", temp=True)
            self._handle_quick_text(text)
            return
        self._set_quick_text(text)
        self.set_status("Ссылка вставлена — нажмите «Открыть» или Enter", temp=True)

    def _link_kind(self, link):
        """Тип ссылки: magnet / torrent / json / http / other."""
        return classify_link(link)

    def _extract_link(self, text):
        """Достаёт ссылку из текста, включая hydralauncher://install-source?urls=..."""
        return extract_link(text)

    def _root_quick_text(self, text):
        text = (text or "").strip()
        if not text:
            messagebox.showinfo(
                "Нет ссылки",
                "Вставьте magnet-ссылку, ссылку на .torrent или ссылку из Hydra Launcher (hydralauncher://…).",
                parent=self.root,
            )
            return
        if text[0] in "{[":
            self._add_pasted_link_data(text)
            return
        lowered = text.lower()
        if lowered.startswith(("hydralauncher://run", "hydra://run", "sunshine://run")):
            parsed = urllib.parse.urlparse(text)
            params = urllib.parse.parse_qs(parsed.query)
            shop = (params.get("shop") or ["steam"])[0]
            object_id = (params.get("objectId") or params.get("object_id") or params.get("id") or [""])[0]
            if object_id and self.open_hydra_game_by_shop(shop, object_id):
                self._set_quick_text("")
                return
            messagebox.showinfo(
                "Ссылка Hydra Launcher",
                "В ссылке hydralauncher://run не указан objectId игры.",
                parent=self.root,
            )
            return
        link, kind = self._extract_link(text)
        if not link:
            if text.lower().startswith(("hydralauncher://", "hydra://", "sunshine://")):
                messagebox.showinfo(
                    "Ссылка Hydra Launcher",
                    "В этой ссылке Hydra нет ссылки на игру или торрент.\n\n"
                    "Лаунчер понимает ссылки вида:\n"
                    "hydralauncher://install-source?urls=<ссылка> — покажет игры из ссылки;\n"
                    "hydralauncher://run?shop=steam&objectId=<id> — откроет игру из каталога Hydra;\n"
                    "hydralauncher://…?url=<ссылка> / ?magnet=<magnet>;\n"
                    "а также обычные magnet и .torrent-ссылки.",
                    parent=self.root,
                )
            else:
                messagebox.showerror(
                    "Не удалось распознать ссылку",
                    "Вставьте magnet-ссылку, ссылку на .torrent или ссылку из Hydra Launcher (hydralauncher://…).",
                    parent=self.root,
                )
            return
        if kind in ("magnet", "torrent"):
            self._quick_torrent(link)
        elif kind == "json":
            self._quick_json_source(link)
        else:
            dialog = LinkChoiceDialog(self.root, link)
            choice = dialog.show()
            if not choice:
                return
            action = choice.get("action")
            if action == "browser":
                webbrowser.open(link)
                self.set_status("Ссылка открыта в браузере", temp=True)
            elif action == "torrent":
                self._quick_torrent(link)

    def _handle_quick_text(self, text):
        self._root_quick_text(text)

    def _open_quick_link(self):
        self._root_quick_text(self._quick_text())

    def _quick_torrent(self, link):
        kind = detect_kind(link)
        if kind is None:
            if is_http_url(link):
                kind = "url"
            else:
                messagebox.showerror("Неподдерживаемая ссылка", "Не удалось распознать торрент-ссылку:\n{}".format(link), parent=self.root)
                return
        name = display_name_for_source(link, kind)
        folder = self.store.settings.get("download_dir") or str(Path.home() / "Downloads" / "SunshineGames")
        self.set_status("Добавляю загрузку: {}".format(name), temp=True)
        self._add_torrent({
            "source": link,
            "kind": kind,
            "name": name,
            "save_path": folder,
            "auto_add": bool(self.store.settings.get("auto_add_downloads", True)),
        })
        self._set_quick_text("")

    def _quick_json_source(self, link):
        """Загружает JSON-источник, сам добавляет его в Sources и открывает игры."""
        is_url = is_http_url(link)
        if not is_url:
            link = os.path.abspath(os.path.expanduser(link))
            if not os.path.isfile(link):
                messagebox.showerror(
                    "Файл не найден", "Не удалось найти файл по ссылке:\n{}".format(link), parent=self.root,
                )
                return
        self._set_quick_text("")
        self._open_hydra_feed(link, "url" if is_url else "file", save_source=True)

    def _add_pasted_link_data(self, text):
        """Показывает игры из вставленного JSON-текста и сохраняет его как источник Sources."""
        text = (text or "").lstrip("\ufeff").strip()
        try:
            data = decode_json_bytes(text)
            parsed = parse_feed(data, "Ссылка Hydra")
        except Exception as exc:
            messagebox.showerror("Не удалось разобрать ссылку Hydra", str(exc), parent=self.root)
            return
        self._set_quick_text("")
        items = parsed["items"]
        skipped = int(parsed.get("skipped") or 0)
        try:
            folder = Path(self.store.data_dir) / "pasted_sources"
            folder.mkdir(parents=True, exist_ok=True)
            saved_path = folder / (uuid.uuid4().hex + ".json")
            with open(str(saved_path), "w", encoding="utf-8") as fh:
                fh.write(text)
            source = self.store.add_source(parsed["name"], str(saved_path), "file")
            self.store.save_source_items(source["id"], items)
            self.store.update_source(
                source["id"], status="ok", error="", count=len(items), skipped=skipped,
                updated_at=now_text(),
            )
            try:
                self.sources_page.selected_id = source["id"]
                if self.sources_page.query.get():
                    self.sources_page.query.set("")
                self.sources_page.refresh(force=True)
            except Exception:
                pass
            self.set_status(
                "JSON сохранён как источник «{}» · игр: {}".format(parsed["name"], len(items)), temp=True,
            )
        except Exception as exc:
            log_error(self.store, "save_pasted_source", exc)
        self._show_hydra_games(parsed["name"], items, "", skipped)

    def _open_hydra_feed(self, location, kind, display_name=None, save_source=False):
        """Загружает фид по ссылке Hydra в фоне; при save_source сам добавляет его в Sources."""
        key = (location, kind)
        cached = self._hydra_cache.get(key)
        if cached is not None:
            name, items, skipped = cached
            if save_source:
                saved = self._save_source_from_result(location, kind, name, items, skipped)
                if saved is not None:
                    self.set_status(
                        "Источник «{}» подключён · игр: {}".format(saved.get("name", ""), len(items)), temp=True,
                    )
            self._show_hydra_games(name, items, location, skipped)
            return
        if key in self._hydra_loading:
            self.set_status("Ссылка Hydra уже загружается…", temp=True)
            return
        self._hydra_loading.add(key)
        if save_source:
            entry = catalog_entry_for_url(location)
            hint = " (каталог: {})".format(entry["name"]) if entry else ""
            self.set_status("Загружаю JSON и подключаю источник{}…".format(hint), temp=True)
        else:
            self.set_status("Загружаю игры по ссылке Hydra…", temp=True)

        def worker():
            try:
                raw = fetch_source_bytes(location, kind)
                parsed = parse_source_bytes(
                    {"url": location, "kind": kind}, raw,
                    fallback_name=display_name or derive_source_name(location, kind),
                )
                self._hydra_queue.put({
                    "key": key,
                    "ok": True,
                    "name": parsed["name"],
                    "items": parsed["items"],
                    "skipped": int(parsed.get("skipped") or 0),
                    "location": location,
                    "kind": kind,
                    "save_source": bool(save_source),
                })
            except CloudflareBlockedError as exc:
                self._hydra_queue.put({
                    "key": key, "ok": False, "cloudflare": True,
                    "url": location, "error": str(exc) or exc.__class__.__name__,
                })
            except Exception as exc:
                self._hydra_queue.put({
                    "key": key, "ok": False, "url": location,
                    "error": str(exc) or exc.__class__.__name__,
                })

        threading.Thread(target=worker, name="hydra-link", daemon=True).start()

    def _process_hydra_results(self):
        while True:
            try:
                result = self._hydra_queue.get_nowait()
            except queue.Empty:
                break
            key = result.get("key")
            self._hydra_loading.discard(key)
            if result.get("ok"):
                self._hydra_cache[key] = (result["name"], result["items"], result.get("skipped", 0))
                if result.get("save_source"):
                    saved = self._save_source_from_result(
                        result.get("location") or key[0],
                        result.get("kind") or key[1],
                        result["name"], result["items"], result.get("skipped", 0),
                    )
                    if saved is not None:
                        self.set_status(
                            "Источник «{}» подключён · игр: {}".format(saved.get("name", ""), len(result["items"])),
                            temp=True,
                        )
                else:
                    self.set_status(
                        "Ссылка Hydra «{}»: {} игр".format(result["name"], len(result["items"])), temp=True,
                    )
                self._show_hydra_games(
                    result["name"], result["items"], key[0], result.get("skipped", 0),
                )
            elif result.get("cloudflare"):
                url = result.get("url", "")
                dialog = CloudflareHelpDialog(self.root, url, result.get("error", ""))
                if dialog.show():
                    if url:
                        webbrowser.open(url)
                    self.set_status(
                        "Открыл ссылку в браузере. Скопируйте JSON (Ctrl+A, Ctrl+C) и нажмите «Вставить» в строке «Ссылка».",
                        temp=False,
                    )
                else:
                    self.set_status(
                        "Ссылка защищена Cloudflare: скопируйте JSON из браузера и вставьте в строку «Ссылка».",
                        temp=False,
                    )
            else:
                self.set_status("Не удалось загрузить ссылку Hydra", temp=True)
                err_text = "{}".format(result.get("error") or "Неизвестная ошибка")
                url_text = result.get("url") or key[0]
                if url_text:
                    err_text += "\n\nСсылка: {}\nПроверьте, что ссылка в JSON-источнике актуальна и доступна.".format(
                        shorten_path(str(url_text), 110)
                    )
                messagebox.showerror(
                    "Не удалось открыть ссылку Hydra",
                    err_text,
                    parent=self.root,
                )

    def _show_hydra_games(self, name, items, feed_url="", skipped=0):
        if not items:
            messagebox.showinfo(
                "В ссылке Hydra нет игр",
                "По этой ссылке Hydra не найдено игр со ссылками на скачивание.",
                parent=self.root,
            )
            return
        if len(items) == 1:
            self._open_hydra_item(name, items[0], feed_url)
            return
        dialog = HydraGamesDialog(self.root, name, items, feed_url)
        item = dialog.show(focus=dialog.search_entry)
        if item is not None:
            self._open_hydra_item(name, item, feed_url)

    def _download_from_source_item(self, item, result):
        uri = result.get("uri", "")
        action = result.get("action")
        if action == "download":
            kind = detect_kind(uri)
            if kind is None:
                kind = "url" if is_http_url(uri) else "magnet"
            folder = self.store.settings.get("download_dir") or str(Path.home() / "Downloads" / "SunshineGames")
            self._add_torrent({
                "source": uri,
                "kind": kind,
                "name": item.get("title") or display_name_for_source(uri, kind),
                "save_path": folder,
                "auto_add": bool(self.store.settings.get("auto_add_downloads", True)),
            })
        elif action == "download_dialog":
            self.open_add_torrent(initial_source=uri, initial_name=item.get("title", ""))
        elif action == "connect_source":
            self.connect_source_uri(uri, item.get("title"), open_games=True)

    def _open_hydra_item(self, source_name, item, feed_url="", parent=None):
        dialog = SourceItemDialog(parent or self.root, {"name": source_name or "Hydra", "url": feed_url}, item)
        result = dialog.show()
        if result:
            self._download_from_source_item(item, result)

    # ------------------------------------------------------------------ загрузки: добавление
    def open_add_torrent(self, initial_source="", initial_name=""):
        dialog = AddTorrentDialog(
            self.root, self.store, self.engine.available,
            initial_source=initial_source, initial_name=initial_name,
        )
        data = dialog.show(focus=dialog.link_entry)
        if not data:
            return
        self._add_torrent(data)

    # ------------------------------------------------------------------ JSON-источники
    def _find_source_by_location(self, location):
        canon = canonical_source_url(location)
        if not canon:
            return None
        for source in self.store.sources:
            if canonical_source_url(source.get("url", "")) == canon:
                return source
        return None

    def _ensure_source_for_link(self, location, kind, name=None):
        """Возвращает существующий источник для ссылки или создаёт новый в Sources."""
        existing = self._find_source_by_location(location)
        if existing is not None:
            return existing
        entry = catalog_entry_for_url(location)
        display = name or (entry["name"] if entry else derive_source_name(location, kind))
        source = self.store.add_source(display, location, kind)
        try:
            self.sources_page.selected_id = source["id"]
            if self.sources_page.query.get():
                self.sources_page.query.set("")
            self.sources_page.refresh(force=True)
        except Exception:
            pass
        return source

    def _save_source_from_result(self, location, kind, name, items, skipped=0):
        """Сохраняет загруженный по ссылке JSON как подключённый источник Sources."""
        try:
            source = self._ensure_source_for_link(location, kind, name)
            self.store.save_source_items(source["id"], items)
            updated = self.store.update_source(
                source["id"], name=name or source.get("name") or "JSON-источник",
                status="ok", error="", count=len(items), skipped=int(skipped or 0),
                updated_at=now_text(),
            )
        except Exception as exc:
            log_error(self.store, "save_source_from_result", exc)
            return None
        try:
            self.sources_page.selected_id = source["id"]
            self.sources_page.refresh(force=True)
        except Exception:
            pass
        return updated or source

    def install_catalog_source(self, entry):
        """Подключает источник из встроенного каталога и запускает его загрузку."""
        url = catalog_source_url(entry)
        existing = self._find_source_by_location(url)
        if existing is not None:
            return existing
        source = self.store.add_source(entry["name"], url, "url")
        try:
            self.sources_page.selected_id = source["id"]
            if self.sources_page.query.get():
                self.sources_page.query.set("")
            self.sources_page.refresh(force=True)
        except Exception:
            pass
        self.set_status("Источник «{}» подключён, загружаю JSON…".format(entry["name"]), temp=True)
        self.sync_source(source["id"], announce=False)
        return source

    def connect_source_uri(self, uri, display_name=None, open_games=True):
        """Подключает JSON-источник по ссылке (в т.ч. вложенной из другого источника)."""
        uri = (uri or "").strip()
        if not uri:
            return False
        if open_games:
            self._open_hydra_feed(uri, "url", display_name=display_name, save_source=True)
            return True
        entry = catalog_entry_for_url(uri)
        name = display_name or (entry["name"] if entry else derive_source_name(uri, "url"))
        source = self._ensure_source_for_link(uri, "url", name)
        self.set_status("Подключаю источник «{}»…".format(name), temp=True)
        self.sync_source(source["id"], announce=False)
        return True

    def open_source_catalog(self, parent=None):
        """Открывает встроенный каталог публичных источников Hydra."""
        dialog = SourceCatalogDialog(parent or self.root, self.store, self.install_catalog_source)
        result = dialog.show()
        if result == "sources":
            if self._big_picture is not None:
                try:
                    self._big_picture.close()
                except Exception:
                    pass
            self.show_page("sources")

    def open_add_source(self):
        dialog = AddSourceDialog(self.root, self.store)
        data = dialog.show(focus=dialog.location_entry)
        if not data:
            return
        try:
            source = self.store.add_source(data["name"], data["location"], data["kind"])
        except Exception as exc:
            messagebox.showerror("Не удалось добавить источник", str(exc), parent=self.root)
            return
        self.sources_page.selected_id = source["id"]
        if self.sources_page.query.get():
            self.sources_page.query.set("")
        self.show_page("sources")
        self.set_status("Источник «{}» добавлен, загружаю JSON…".format(source["name"]), temp=True)
        self.sync_source(source["id"])

    def sync_source(self, source_id, announce=True):
        source = self.store.get_source(source_id)
        if source is None:
            return
        if source.get("status") == "loading":
            return
        location = source.get("url", "")
        kind = source.get("kind") or ("url" if is_http_url(location) else "file")
        fallback_name = source.get("name") or derive_source_name(location, kind)
        self.store.update_source(source_id, status="loading", error="")
        self.sources_page.refresh(force=True)
        if announce:
            self.set_status("Загрузка источника «{}»…".format(fallback_name), temp=True)

        def worker():
            try:
                raw = fetch_source_bytes(location, kind)
                parsed = parse_source_bytes(
                    {"url": location, "kind": kind}, raw, fallback_name=fallback_name
                )
                result = {
                    "id": source_id,
                    "ok": True,
                    "name": parsed["name"],
                    "items": parsed["items"],
                    "skipped": parsed["skipped"],
                }
            except Exception as exc:
                result = {
                    "id": source_id,
                    "ok": False,
                    "error": str(exc) or exc.__class__.__name__,
                }
            self._source_queue.put(result)

        thread = threading.Thread(target=worker, name="source-sync", daemon=True)
        thread.start()

    def sync_all_sources(self):
        sources = list(self.store.sources)
        if not sources:
            self.set_status("Нет подключённых JSON-источников", temp=True)
            return
        started = 0
        for source in sources:
            if source.get("status") != "loading":
                self.sync_source(source["id"], announce=False)
                started += 1
        if started:
            self.set_status("Обновление JSON-источников запущено: {}".format(started), temp=True)
        else:
            self.set_status("Все источники уже обновляются", temp=True)

    def _process_source_results(self):
        changed = False
        while True:
            try:
                result = self._source_queue.get_nowait()
            except queue.Empty:
                break
            source_id = result.get("id")
            source = self.store.get_source(source_id)
            if source is None:
                continue
            if result.get("ok"):
                items = result.get("items") or []
                self.store.save_source_items(source_id, items)
                updated = self.store.update_source(
                    source_id,
                    name=result.get("name") or source.get("name") or "JSON-источник",
                    status="ok",
                    error="",
                    count=len(items),
                    skipped=int(result.get("skipped") or 0),
                    updated_at=now_text(),
                )
                self.set_status(
                    "Источник «{}»: {} записей".format((updated or source).get("name", ""), len(items)),
                    temp=True,
                )
            else:
                error_text = result.get("error") or "Неизвестная ошибка"
                self.store.update_source(source_id, status="error", error=error_text)
                self.set_status(
                    "Ошибка источника «{}»: {}".format(source.get("name", ""), error_text), temp=True
                )
            changed = True
        if changed:
            self.sources_page.refresh(force=True)

    def delete_source_by_id(self, source_id):
        source = self.store.get_source(source_id)
        if source is None:
            return
        if not messagebox.askyesno(
            "Удалить источник",
            "Удалить JSON-источник «{}»?\n\nСохранённый список записей этого источника будет удалён.".format(
                source.get("name", "")
            ),
            parent=self.root,
        ):
            return
        source_url = source.get("url", "")
        self.store.delete_source(source_id)
        # Удаляем и локальный файл, если источник был вставлен как JSON-текст.
        try:
            pasted_root = (self.store.data_dir / "pasted_sources").resolve()
            candidate = Path(source_url).resolve()
            if pasted_root in candidate.parents and candidate.is_file():
                candidate.unlink()
        except Exception:
            pass
        self.sources_page._items_cache.pop(source_id, None)
        if self.sources_page.selected_id == source_id:
            self.sources_page.selected_id = None
        self.sources_page.refresh(force=True)
        self.set_status("Источник «{}» удалён".format(source.get("name", "")), temp=True)

    def _find_library_game_by_title(self, title):
        key = normalize_title(title)
        clean_key = normalize_title(clean_game_title(title))
        if not key and not clean_key:
            return None
        for game in self.store.library:
            game_key = normalize_title(game.get("title"))
            game_clean = normalize_title(clean_game_title(game.get("title")))
            if key and key == game_key:
                return game
            if clean_key and clean_key in (game_key, game_clean):
                return game
        return None

    def add_catalog_game_to_library(self, entry):
        """Добавляет игру из каталога в библиотеку (пока без .exe — ожидает загрузки)."""
        title = (entry.get("title") or "").strip()
        if not title:
            raise ValueError("У игры нет названия")
        existing = self._find_library_game_by_title(title)
        if existing is not None:
            return existing
        cover_source = None
        cover_path = (entry.get("cover") or "").strip()
        if cover_path and os.path.isfile(cover_path):
            cover_source = cover_path
        elif getattr(self, "catalog_page", None) is not None and getattr(self.catalog_page, "_steam", None) is not None:
            raw = None
            try:
                raw = self.catalog_page._steam.peek(title)
            except Exception:
                raw = None
            if raw:
                tmp_path = None
                try:
                    tmp_dir = Path(self.store.data_dir) / "tmp_covers"
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    tmp_path = tmp_dir / (uuid.uuid4().hex + ".jpg")
                    with open(str(tmp_path), "wb") as fh:
                        fh.write(raw)
                    cover_source = str(tmp_path)
                except Exception:
                    cover_source = None
        description = (entry.get("description") or "").strip() or "Добавлено из каталога Sources."
        game = self.store.add_game(
            title=title,
            exe="",
            description=description,
            source="catalog",
            cover_source=cover_source,
            allow_missing_exe=True,
            catalog_entry=entry,
        )
        if cover_source:
            try:
                if str(cover_source).startswith(str(Path(self.store.data_dir) / "tmp_covers")):
                    os.remove(cover_source)
            except Exception:
                pass
        try:
            self.library_page.refresh()
            self.catalog_page.refresh(force=True)
        except Exception:
            pass
        self.set_status("Игра «{}» добавлена в библиотеку — теперь её можно скачать".format(title), temp=True)
        return game

    def _open_catalog_entry_links(self, entry, parent=None):
        uris = list(entry.get("uris") or [])
        if not uris:
            return
        item = {
            "title": entry.get("title") or "Без названия",
            "description": entry.get("description") or "",
            "file_size": entry.get("file_size") or "",
            "upload_date": entry.get("upload_date") or "",
            "uris": uris,
        }
        names = entry.get("sources") or []
        source_name = ", ".join(names[:3]) + ("…" if len(names) > 3 else "")
        self._open_hydra_item(
            "Sources: " + source_name if source_name else "Sources", item, "", parent=parent,
        )

    def download_library_game(self, game_id, parent=None):
        """Открывает ссылки для скачивания игры из библиотеки (кнопка «Загрузить»)."""
        game = self.store.get_game(game_id)
        if game is None:
            return False
        if (game.get("exe") or "").strip():
            self.play_game_by_id(game_id)
            return True
        links = list((game.get("catalog_entry") or {}).get("uris") or [])
        sources = list((game.get("catalog_entry") or {}).get("sources") or [])
        if not links:
            # Старая запись без сохранённых ссылок — ищем игру в «Каталоге» по названию.
            try:
                self.catalog_page.refresh(force=True)
                target = normalize_title(game.get("title"))
                for entry in self.catalog_page._entries:
                    if normalize_title(entry.get("title")) == target and entry.get("uris"):
                        links = list(entry.get("uris") or [])
                        sources = list(entry.get("sources") or [])
                        try:
                            game["catalog_entry"] = {
                                "uris": links, "sources": sources,
                                "file_size": str(entry.get("file_size") or ""),
                                "upload_date": str(entry.get("upload_date") or ""),
                            }
                            self.store.save_library()
                        except Exception:
                            pass
                        break
            except Exception:
                links = []
        if not links:
            messagebox.showinfo(
                "Ссылки не найдены",
                "Для игры «{}» не сохранены ссылки для скачивания.\n\n"
                "Откройте «Каталог», найдите игру и нажмите «Скачать» — после загрузки игра "
                "автоматически привяжется к этой записи в библиотеке.".format(game.get("title", "")),
                parent=parent or self.root,
            )
            return False
        entry = {
            "title": game.get("title") or "Без названия",
            "description": game.get("description") or "",
            "uris": links,
            "sources": sources,
            "file_size": (game.get("catalog_entry") or {}).get("file_size") or "",
            "upload_date": (game.get("catalog_entry") or {}).get("upload_date") or "",
        }
        self._open_catalog_entry_links(entry, parent=parent)
        return True

    def open_catalog_entry(self, entry):
        """Открывает карточку игры из «Каталога»: добавить в библиотеку → скачать → играть."""
        uris = list(entry.get("uris") or [])
        if not uris:
            return
        dialog = CatalogGameDialog(self.root, self, entry)
        result = dialog.show()
        if not result:
            return
        action = result.get("action")
        if action == "play":
            self.play_game_by_id(result.get("game_id"))
        elif action == "download":
            game = self._find_library_game_by_title(entry.get("title") or "")
            if game is None:
                try:
                    self.add_catalog_game_to_library(entry)
                except Exception as exc:
                    log_error(self.store, "add_catalog_game", exc)
                    return
            self._open_catalog_entry_links(entry)
        elif action == "library":
            self.show_page("library")

    def find_catalog_entry_by_title(self, title):
        """Ищет запись в «Каталоге» (Sources) по названию игры."""
        key = normalize_title(title)
        clean_key = normalize_title(clean_game_title(title))
        if not key and not clean_key:
            return None
        try:
            self.catalog_page.refresh(force=True)
        except Exception:
            pass
        try:
            entries = list(self.catalog_page._entries or [])
        except Exception:
            entries = []
        best = None
        best_score = 0.0
        for entry in entries:
            if not (entry.get("uris") or []):
                continue
            name = entry.get("title") or ""
            entry_key = normalize_title(name)
            entry_clean = normalize_title(clean_game_title(name))
            if (key and key == entry_key) or (clean_key and clean_key in (entry_key, entry_clean)):
                return entry
            score = score_title(title, name)
            if score >= 0.8 and score > best_score:
                best = entry
                best_score = score
        return best

    def open_hydra_game(self, game):
        """Открывает карточку игры официального каталога Hydra."""
        if not game:
            return
        dialog = HydraGameDialog(self.root, self, game)
        result = dialog.show()
        if not result:
            return
        action = result.get("action")
        if action == "play":
            self.play_game_by_id(result.get("game_id"))
        elif action == "download":
            entry = result.get("entry")
            if not entry:
                return
            game_rec = self._find_library_game_by_title(entry.get("title") or "")
            if game_rec is None:
                try:
                    self.add_catalog_game_to_library(entry)
                except Exception as exc:
                    log_error(self.store, "add_catalog_game", exc)
                    return
            self._open_catalog_entry_links(entry)
        elif action == "search_catalog":
            self.show_page("catalog")
            try:
                self.catalog_page.query.set(result.get("title") or "")
            except Exception:
                pass

    def open_hydra_game_by_shop(self, shop, object_id):
        """Открывает игру официального каталога Hydra по shop + objectId (hydralauncher://run)."""
        shop = (shop or "steam").strip() or "steam"
        object_id = (object_id or "").strip()
        if not object_id:
            return False
        api = getattr(self, "hydra_api", None)
        if api is None:
            return False
        self.set_status("Загружаю игру из официального каталога Hydra…", temp=True)

        def work():
            details = api.game_details(shop, object_id)
            try:
                stats = api.game_stats(shop, object_id)
            except Exception:
                stats = {}
            return {"details": details, "stats": stats}

        def done(result, error):
            if error or not isinstance(result, dict):
                self.set_status("Не удалось получить игру из Hydra: {}".format(error or "нет данных"), temp=True)
                return
            details = result.get("details") or {}
            game = {
                "shop": details.get("shop") or shop,
                "object_id": details.get("object_id") or object_id,
                "title": details.get("title") or "",
                "genres": details.get("genres") or [],
                "release_year": details.get("release_year"),
                "image": details.get("library_image") or details.get("cover_image") or "",
                "hydra_id": "",
                "hydra_url": "https://hydralauncher.gg",
            }
            self.set_status("Готово", temp=True)
            self.open_hydra_game(game)

        try:
            run_hydra_async(self.root, work, done)
        except Exception:
            return False
        return True

    def save_custom_css(self, code, enabled=True):
        """Сохраняет пользовательский CSS, применяет тему и перестраивает интерфейс."""
        try:
            self.store.save_custom_css(code, enabled)
        except Exception as exc:
            log_error(self.store, "save_custom_css", exc)
        try:
            self.last_theme_result = apply_custom_css_file(self.store)
        except Exception as exc:
            log_error(self.store, "apply_custom_theme", exc)
            self.last_theme_result = {
                "ok": False, "applied": 0, "ignored": 0, "errors": [str(exc)],
                "message": "Ошибка CSS: {}".format(exc),
            }
        self.reload_theme()
        return self.last_theme_result

    def reload_theme(self):
        """Пересобирает интерфейс после смены CSS-темы (страница и данные сохраняются)."""
        current_page = self._page or "library"
        try:
            if self._big_picture is not None:
                self._big_picture.close()
        except Exception:
            pass
        self._big_picture = None
        try:
            if self._tick_job is not None:
                self.root.after_cancel(self._tick_job)
                self._tick_job = None
        except Exception:
            pass
        try:
            self.root.configure(bg=C.bg)
            init_styles(self.root)
            for child in self.root.winfo_children():
                child.destroy()
            self._nav = {}
            self._pages = {}
            self._page = None
            self._quick_placeholder_active = True
            self._nav_downloads_text = ""
            self._build_sidebar()
            self._build_main()
            self._update_nav_badges()
            self.show_page(current_page)
            self._tick()
        except Exception as exc:
            log_error(self.store, "reload_theme", exc)

    def open_source_item(self, source_id, index):
        source = self.store.get_source(source_id)
        if source is None:
            return
        items = self.store.load_source_items(source_id)
        if not (0 <= index < len(items)):
            self.sources_page.refresh(force=True)
            return
        item = items[index]
        uris = item.get("uris") or []
        if uris and all(looks_like_source_feed(uri) for uri in uris):
            # Запись-агрегатор: внутри ссылки на другие JSON-источники (например, 2.json).
            if len(uris) == 1:
                self.connect_source_uri(uris[0], item.get("title"), open_games=True)
            else:
                self._open_hydra_item(source.get("name") or "Источник", item, source.get("url", ""))
            return
        self._open_hydra_item(source.get("name") or "Источник", item, source.get("url", ""))

    def _add_torrent(self, data):
        task_id = uuid.uuid4().hex
        name = data["name"]
        save_path = data["save_path"]
        try:
            os.makedirs(save_path, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(
                "Не удалось создать папку загрузки",
                "{}\n\n{}".format(save_path, exc),
                parent=self.root,
            )
            return
        auto_add = bool(data.get("auto_add", True))
        opened_externally = False

        if self.engine.available:
            self.store.add_download(
                task_id=task_id, name=name, source=data["source"], kind=data["kind"],
                save_path=save_path, status="downloading", mode="engine", auto_add=auto_add,
            )
            ok = self._start_engine_task(task_id)
            self.show_page("downloads")
            self.downloads_page.refresh(force=True)
            self._update_nav_badges()
            if ok:
                self.set_status("Загрузка добавлена: {}".format(name), temp=True)
            else:
                task = self.store.get_download(task_id)
                messagebox.showerror(
                    "Не удалось начать загрузку",
                    (task or {}).get("error") or "Неизвестная ошибка",
                    parent=self.root,
                )
            return

        task = self.store.add_download(
            task_id=task_id, name=name, source=data["source"], kind=data["kind"],
            save_path=save_path, status="external", mode="external", auto_add=auto_add,
        )
        if self.store.settings.get("external_fallback", True):
            try:
                self._handoff_to_external(task)
                opened_externally = True
            except Exception as exc:
                self.store.update_download(task_id, error=str(exc))
                messagebox.showerror(
                    "Не удалось открыть торрент-клиент",
                    "{}\n\nЗадача сохранена — попробуйте кнопку «Открыть в клиенте».".format(exc),
                    parent=self.root,
                )
        self.show_page("downloads")
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()
        if opened_externally:
            self.set_status("Ссылка передана во внешний торрент-клиент", temp=True)
        else:
            self.set_status("Задача добавлена в список загрузок", temp=True)

    def _handoff_to_external(self, task):
        open_external(task["source"], task["kind"], str(self.store.torrents_dir), task["id"])
        self.store.update_download(task["id"], status="external", mode="external", error="")

    def _start_engine_task(self, task_id):
        task = self.store.get_download(task_id)
        if task is None:
            return False
        if not self.engine.available:
            self.store.update_download(task_id, status="error", error="libtorrent не установлен")
            return False
        save_path = task["save_path"]
        try:
            os.makedirs(save_path, exist_ok=True)
        except OSError as exc:
            self.store.update_download(task_id, status="error", error="Не удалось создать папку: {}".format(exc))
            return False

        kind = task.get("kind")
        if kind == "url":
            torrent_path = task.get("torrent_path") or ""
            if not torrent_path or not os.path.isfile(torrent_path):
                dest = self.store.torrents_dir / (task["id"] + ".torrent")
                try:
                    torrent_path = download_torrent_file(task["source"], str(dest))
                except SourceError as exc:
                    self.store.update_download(task_id, status="error", error=str(exc))
                    return False
                self.store.update_download(task_id, persist=False, torrent_path=torrent_path)
        elif kind == "torrent":
            source = task.get("source") or ""
            if not os.path.isfile(source):
                self.store.update_download(task_id, status="error", error="Файл .torrent не найден")
                return False

        task = self.store.get_download(task_id)
        try:
            self.engine.add(task)
        except Exception as exc:
            log_error(self.store, "engine.add", exc)
            self.store.update_download(task_id, status="error", error=str(exc))
            return False
        return True

    def _restore_engine_tasks(self):
        if not self.engine.available:
            return
        for task in list(self.store.downloads):
            if task.get("mode") == "engine" and task.get("status") in ("downloading", "queued", "paused"):
                self._start_engine_task(task["id"])

    # ------------------------------------------------------------------ загрузки: управление
    def _task_or_none(self, task_id):
        task = self.store.get_download(task_id)
        if task is None:
            self.downloads_page.refresh(force=True)
        return task

    def pause_download(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        try:
            if not self.engine.has(task_id):
                raise RuntimeError("Загрузка не активна")
            self.engine.pause(task_id)
        except Exception as exc:
            self.set_status("Не удалось поставить на паузу: {}".format(exc), temp=True)
            return
        self.store.update_download(task_id, status="paused")
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()

    def resume_download(self, task_id):
        task = self._task_or_none(task_id)
        if task is None or not self.engine.available:
            return
        try:
            if self.engine.has(task_id):
                self.engine.resume(task_id)
            else:
                self.store.update_download(task_id, status="downloading")
                if not self._start_engine_task(task_id):
                    self.downloads_page.refresh(force=True)
                    return
        except Exception as exc:
            self.set_status("Не удалось продолжить загрузку: {}".format(exc), temp=True)
            return
        self.store.update_download(task_id, status="downloading", error="")
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()

    def retry_download(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        if task.get("mode") == "engine" and self.engine.available:
            self.engine.remove(task_id, delete_files=False)
            self.store.update_download(task_id, status="downloading", error="")
            ok = self._start_engine_task(task_id)
            self.downloads_page.refresh(force=True)
            self._update_nav_badges()
            if not ok:
                fresh = self.store.get_download(task_id)
                messagebox.showerror(
                    "Не удалось повторить загрузку",
                    (fresh or {}).get("error") or "Неизвестная ошибка",
                    parent=self.root,
                )
        else:
            self.handoff_task(task_id)

    def handoff_task(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        try:
            self._handoff_to_external(task)
        except Exception as exc:
            self.store.update_download(task_id, error=str(exc))
            self.downloads_page.refresh(force=True)
            messagebox.showerror(
                "Не удалось открыть торрент-клиент",
                "{}\n\nУбедитесь, что в Windows установлен и настроен торрент-клиент (например, qBittorrent).".format(exc),
                parent=self.root,
            )
            return
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()
        self.set_status("Ссылка передана во внешний торрент-клиент", temp=True)

    def remove_download(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        is_engine = task.get("mode") == "engine"
        active = is_engine and task.get("status") in ("downloading", "queued", "paused")
        delete_files = False
        if active:
            answer = messagebox.askyesnocancel(
                "Удалить загрузку",
                "Удалить загрузку «{}»?\n\nДа — удалить также скачанные файлы\nНет — оставить файлы на диске\nОтмена — ничего не делать".format(task.get("name", "")),
                parent=self.root,
            )
            if answer is None:
                return
            delete_files = bool(answer)
        else:
            if not messagebox.askyesno(
                "Удалить задачу",
                "Убрать «{}» из списка загрузок?\n\nСкачанные файлы и добавленная в библиотеку игра останутся.".format(task.get("name", "")),
                parent=self.root,
            ):
                return
        if is_engine:
            try:
                self.engine.remove(task_id, delete_files=delete_files)
            except Exception as exc:
                log_error(self.store, "engine.remove", exc)
        self.store.delete_download(task_id)
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()
        self.set_status("Задача загрузки удалена", temp=True)

    def _auto_import_finished(self, task):
        exe = find_game_executable(task.get("save_path", ""))
        if not exe:
            return None
        title = task.get("name") or "Скачанная игра"
        existing = self._find_library_game_by_title(title)
        try:
            if existing is not None:
                # Игра уже добавлена из каталога (без .exe) — привязываем скачанный файл.
                game = self.store.update_game(existing["id"], {"exe": exe, "workdir": ""})
            else:
                game = self.store.add_game(
                    title=title,
                    exe=exe,
                    description="Загружено через торрент.",
                    source="torrent",
                )
        except Exception as exc:
            log_error(self.store, "auto_import", exc)
            return None
        self.store.update_download(task["id"], game_id=game["id"])
        self.library_page.refresh()
        try:
            self.catalog_page.refresh(force=True)
        except Exception:
            pass
        self.set_status("Игра «{}» скачана и готова к запуску".format(game["title"]), temp=True)
        return game

    def import_finished_task(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        game = self._auto_import_finished(task)
        if game is None:
            messagebox.showinfo(
                "Не удалось найти игру автоматически",
                "В папке загрузки не найден исполняемый файл игры.\nВыберите папку с игрой вручную в следующем окне.",
                parent=self.root,
            )
            self.import_task_from_folder(task_id)
            return
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()

    def import_task_from_folder(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        initial = task.get("save_path") or ""
        if not os.path.isdir(initial):
            initial = self.store.settings.get("download_dir", "")
            if not os.path.isdir(initial):
                initial = os.path.expanduser("~")
        folder = filedialog.askdirectory(
            parent=self.root, title="Выберите папку со скачанной игрой", initialdir=initial
        )
        if not folder:
            return
        exe = find_game_executable(folder)
        if not exe:
            messagebox.showerror(
                "Игра не найдена",
                "В выбранной папке не найден исполняемый файл игры (.exe).\n\n"
                "Попробуйте выбрать папку глубже или добавьте игру вручную через «Добавить игру».",
                parent=self.root,
            )
            return
        title = task.get("name") or "Скачанная игра"
        existing = self._find_library_game_by_title(title)
        try:
            if existing is not None:
                game = self.store.update_game(existing["id"], {"exe": exe, "workdir": ""})
            else:
                game = self.store.add_game(
                    title=title,
                    exe=exe,
                    description="Загружено через торрент.",
                    source="torrent",
                )
        except Exception as exc:
            messagebox.showerror("Не удалось добавить игру", str(exc), parent=self.root)
            return
        self.store.update_download(task_id, game_id=game["id"])
        self.library_page.refresh()
        try:
            self.catalog_page.refresh(force=True)
        except Exception:
            pass
        self.downloads_page.refresh(force=True)
        self._update_nav_badges()
        self.set_status("Игра «{}» скачана и готова к запуску".format(game["title"]), temp=True)

    def play_task_game(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        game = self.store.get_game(task.get("game_id") or "")
        if game is None:
            self.store.update_download(task_id, game_id=None)
            self.downloads_page.refresh(force=True)
            self._update_nav_badges()
            messagebox.showinfo(
                "Игра не найдена",
                "Эта игра была удалена из библиотеки. Добавьте её снова из папки загрузки.",
                parent=self.root,
            )
            return
        if self.launch_game(game):
            self.downloads_page.refresh(force=True)
            self.library_page.refresh()

    def open_task_folder(self, task_id):
        task = self._task_or_none(task_id)
        if task is None:
            return
        folder = task.get("save_path", "")
        if not folder:
            return
        if not os.path.isdir(folder):
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as exc:
                messagebox.showerror("Папка не найдена", "{}\n\n{}".format(folder, exc), parent=self.root)
                return
        self._open_folder(folder)

    def open_download_folder(self):
        folder = self.store.settings.get("download_dir", "")
        if not folder:
            return
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("Не удалось открыть папку", "{}\n\n{}".format(folder, exc), parent=self.root)
            return
        self._open_folder(folder)

    def open_data_folder(self):
        self._open_folder(str(self.store.data_dir))

    def _open_folder(self, folder):
        if not folder:
            return
        if not os.path.isdir(folder):
            messagebox.showinfo("Папка не найдена", "Папка не существует:\n{}".format(folder), parent=self.root)
            return
        try:
            if hasattr(os, "startfile"):
                os.startfile(folder)
            else:
                webbrowser.open("file://" + folder)
        except Exception as exc:
            messagebox.showerror("Не удалось открыть папку", "{}\n\n{}".format(folder, exc), parent=self.root)

    # ------------------------------------------------------------------ фоновое обновление
    def _tick(self):
        if self._closing:
            return
        try:
            self._sync_engine()
            self._process_source_results()
            self._process_hydra_results()
            if self._poll_running_processes():
                self.library_page.refresh()
                self.set_status("Игра завершена — наигранное время сохранено", temp=True)
            self.downloads_page.refresh(force=False)
            self.catalog_page.refresh(force=False)
            self._update_nav_badges()
        except Exception as exc:
            log_error(self.store, "tick", exc)
        if not self._closing:
            self._tick_job = self.root.after(700, self._tick)

    def _sync_engine(self):
        if not self.engine.available:
            return
        statuses = self.engine.poll()
        if not statuses:
            return
        for task_id, state in statuses.items():
            task = self.store.get_download(task_id)
            if task is None:
                continue
            if task.get("status") in ("finished", "error"):
                continue
            if task.get("status") == "paused" and not state.get("error"):
                self.store.update_download(
                    task_id, persist=False,
                    progress=state["progress"], total_bytes=state["total_bytes"],
                    done_bytes=state["done_bytes"], peers=state["peers"],
                )
                continue

            if state.get("error"):
                self.store.update_download(
                    task_id, status="error", error=state["error"],
                    download_rate=0, upload_rate=0, persist=True,
                )
                self.downloads_page.refresh(force=True)
                self._update_nav_badges()
                self.set_status("Ошибка загрузки: {}".format(task.get("name", "")), temp=True)
                continue

            updates = {
                "progress": state["progress"],
                "total_bytes": state["total_bytes"],
                "done_bytes": state["done_bytes"],
                "download_rate": state["download_rate"],
                "upload_rate": state["upload_rate"],
                "peers": state["peers"],
            }
            if state.get("name"):
                updates["name"] = state["name"]

            if state.get("finished"):
                updates.update(status="finished", progress=1.0, download_rate=0, upload_rate=0, error="")
                self.store.update_download(task_id, persist=True, **updates)
                fresh = self.store.get_download(task_id)
                if fresh and fresh.get("auto_add", True) and not fresh.get("game_id"):
                    game = self._auto_import_finished(fresh)
                    if game is None:
                        self.set_status(
                            "Загрузка завершена: {} (игра не найдена автоматически — нажмите «Добавить в библиотеку»)".format(
                                fresh.get("name", "")
                            ),
                            temp=True,
                        )
                else:
                    self.set_status("Загрузка завершена: {}".format((fresh or {}).get("name", "")), temp=True)
                self.downloads_page.refresh(force=True)
                self._update_nav_badges()
            else:
                self.store.update_download(task_id, persist=False, **updates)

    # ------------------------------------------------------------------ закрытие
    def _on_close(self):
        if self._closing:
            return
        active = [
            t for t in self.store.downloads
            if t.get("mode") == "engine" and t.get("status") in ("downloading", "queued")
        ]
        if active:
            if not messagebox.askyesno(
                "Выход",
                "Есть активные загрузки ({}). Закрыть лаунчер?\n\n"
                "При следующем запуске незавершённые загрузки продолжатся.".format(len(active)),
                parent=self.root,
            ):
                return
        self._closing = True
        if self._tick_job is not None:
            try:
                self.root.after_cancel(self._tick_job)
            except Exception:
                pass
        if self._big_picture is not None:
            try:
                self._big_picture.close()
            except Exception:
                pass
            self._big_picture = None
        try:
            # Сохраняем наигранное время для ещё запущенных игр (сами игры не закрываем).
            self._poll_running_processes(final=True)
            self.store.save_settings({"geometry": self.root.geometry()})
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
