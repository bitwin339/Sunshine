"""Страница «Каталог»: игры из подключённых Sources с обложками и иконками источников.

Обложка игры берётся из полей cover/image/poster/banner JSON-источника (URL или путь),
затем из обложки библиотеки при совпадении названия, иначе рисуется заглушка с инициалами.
Иконки — из поля icon/logo JSON-источника и цветные монограммы источников.
"""

import os
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
import urllib.request
from tkinter import ttk

from .bigpicture import (
    HAS_PIL,
    build_cover_from_bytes,
    initials_for_title,
    load_rounded_cover,
    make_placeholder_cover,
    normalize_title,
    plural_sources,
    round_rect_points,
    _palette_for,
)
from .cover_service import SteamCoverService, SteamDetailsService
from .game_info import (
    extract_storage_size,
    format_size_gb,
    html_to_lines,
    normalize_requirements,
    normalize_screenshots,
)
from .sources import looks_like_source_feed
from .theme import C, font
from .widgets import ScrollableFrame, make_button, make_entry

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def aggregate_catalog_games(store):
    """Собирает игры из всех подключённых источников, объединяя дубликаты по названию."""
    try:
        library = list(store.library)
    except Exception:
        library = []
    lib_by_title = {}
    for game in library:
        lib_by_title.setdefault(normalize_title(game.get("title")), game)

    groups = {}
    order = []
    try:
        sources = list(store.sources or [])
    except Exception:
        sources = []
    for source in sources:
        sid = source.get("id")
        if not sid:
            continue
        try:
            items = store.load_source_items(sid) or []
        except Exception:
            items = []
        sname = (source.get("name") or "Источник").strip()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = (item.get("title") or "").strip()
            if not title:
                continue
            uris = [uri for uri in (item.get("uris") or []) if uri]
            if not uris:
                continue
            # Записи-агрегаторы со ссылками на другие JSON-фиды — не игры.
            if all(looks_like_source_feed(uri) for uri in uris):
                continue
            key = normalize_title(title)
            if not key:
                continue
            entry = groups.get(key)
            if entry is None:
                entry = {
                    "key": key, "title": title, "description": "", "uris": [],
                    "sources": [], "source_ids": [], "source_count": 0,
                    "file_size": "", "upload_date": "", "cover": "", "icon": "",
                    "screenshots": [], "requirements": {"minimum": [], "recommended": []},
                    "library_game": None, "running": False,
                }
                groups[key] = entry
                order.append(key)
            if not entry["description"]:
                desc = (item.get("description") or "").strip()
                if desc:
                    entry["description"] = desc
            if not entry["file_size"] and item.get("file_size"):
                entry["file_size"] = str(item.get("file_size"))
            if not entry["upload_date"] and item.get("upload_date"):
                entry["upload_date"] = str(item.get("upload_date"))
            if not entry["cover"]:
                for field in ("cover", "image", "poster", "banner"):
                    value = (item.get(field) or "").strip()
                    if value:
                        entry["cover"] = value
                        break
            if not entry["icon"]:
                value = (item.get("icon") or "").strip()
                if value:
                    entry["icon"] = value
            if not entry["screenshots"] and item.get("screenshots"):
                shots = normalize_screenshots(item.get("screenshots"))
                if shots:
                    entry["screenshots"] = shots
            if (not entry["requirements"]["minimum"] and not entry["requirements"]["recommended"]
                    and item.get("requirements")):
                req = normalize_requirements(item.get("requirements"))
                if req["minimum"] or req["recommended"]:
                    entry["requirements"] = req
            for uri in uris:
                if uri not in entry["uris"]:
                    entry["uris"].append(uri)
            if sname not in entry["sources"]:
                entry["sources"].append(sname)
            if sid not in entry["source_ids"]:
                entry["source_ids"].append(sid)
            entry["source_count"] = len(entry["sources"])
    result = []
    for key in order:
        entry = groups[key]
        lib = lib_by_title.get(key)
        entry["library_game"] = lib
        if lib:
            if not entry["description"]:
                entry["description"] = (lib.get("description") or "").strip()
            if not entry["cover"]:
                try:
                    path = store.cover_path(lib)
                    if path and os.path.isfile(path):
                        entry["cover"] = path
                except Exception:
                    pass
        result.append(entry)
    indexed = list(enumerate(result))
    indexed.sort(key=lambda pair: (-pair[1]["source_count"], pair[0]))
    return [entry for _idx, entry in indexed]


class RemoteImageLoader:
    """Фоновая загрузка картинок по URL из JSON-источников с кэшем."""

    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.pending = {}
        self.failed = set()
        self.queue = queue.Queue()
        self._job = None
        self._closed = False

    def get(self, url, width, height, radius, callback=None):
        url = (url or "").strip()
        if not url or not url.lower().startswith(("http://", "https://")):
            return None
        key = (url, int(width), int(height), int(radius))
        if key in self.cache:
            return self.cache[key]
        if url in self.failed:
            return None
        if key in self.pending:
            if callback is not None:
                self.pending[key].append(callback)
        else:
            self.pending[key] = [callback] if callback is not None else []
            threading.Thread(
                target=self._worker, args=(url, key, int(width), int(height), int(radius)),
                name="catalog-image", daemon=True,
            ).start()
        self._schedule()
        return None

    def _worker(self, url, key, width, height, radius):
        raw = None
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SunshineLauncher/1.0"})
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read(MAX_IMAGE_BYTES + 1)
            if len(raw) > MAX_IMAGE_BYTES:
                raw = None
        except Exception:
            raw = None
        self.queue.put((key, raw, width, height, radius))

    def _schedule(self):
        if self._closed or self._job is not None:
            return
        try:
            self._job = self.root.after(80, self._poll)
        except Exception:
            self._job = None

    def _poll(self):
        self._job = None
        while True:
            try:
                key, raw, width, height, radius = self.queue.get_nowait()
            except queue.Empty:
                break
            callbacks = self.pending.pop(key, [])
            photo = build_cover_from_bytes(raw, width, height, radius) if raw else None
            if photo is not None:
                self.cache[key] = photo
            else:
                self.failed.add(key[0])
            for callback in callbacks:
                try:
                    callback(key, photo)
                except Exception:
                    pass
        if self.pending:
            self._schedule()


class CatalogPage(tk.Frame):
    """Страница «Каталог»: игры из подключённых Sources с обложками и иконками."""

    PAGE_SIZE = 40
    CARD_W = 156
    COVER_H = 208
    CELL_W = 180
    ALL_SOURCES = "Все источники"

    def __init__(self, parent, app):
        super().__init__(parent, bg=C.bg)
        self.app = app
        self.query = tk.StringVar()
        self.source_var = tk.StringVar(value=self.ALL_SOURCES)
        self.subtitle_var = tk.StringVar(value="Игры из подключённых Sources")
        self._shown_yet = False
        self._built = False
        self._signature = None
        self._entries = []
        self._cards = []
        self._columns = 0
        self._limit = self.PAGE_SIZE
        self._source_names = []
        self._filter_job = None
        self._photos = {}
        self._cover_photos = {}
        self._images = RemoteImageLoader(self)
        try:
            self._steam = SteamCoverService(self, self.app.store.data_dir)
        except Exception:
            self._steam = None
        try:
            self._steam_details = SteamDetailsService(self, self.app.store.data_dir)
        except Exception:
            self._steam_details = None

        header = tk.Frame(self, bg=C.bg)
        header.pack(fill="x", padx=28, pady=(22, 8))
        top = tk.Frame(header, bg=C.bg)
        top.pack(fill="x")
        right = tk.Frame(top, bg=C.bg)
        right.pack(side="right", anchor="n")
        make_button(
            right, "Каталог источников", self.app.open_source_catalog, kind="primary",
            size=9, padx=12, pady=6,
        ).pack(side="right")
        make_button(
            right, "Обновить все", self.app.sync_all_sources, kind="secondary",
            size=9, padx=10, pady=6,
        ).pack(side="right", padx=(0, 8))
        left = tk.Frame(top, bg=C.bg)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(left, text="Каталог", bg=C.bg, fg=C.text, font=font(24, "bold"), anchor="w").pack(anchor="w")
        tk.Label(
            left, textvariable=self.subtitle_var, bg=C.bg, fg=C.muted, font=font(9), anchor="w",
            justify="left", wraplength=420,
        ).pack(anchor="w", pady=(3, 0))

        toolbar = tk.Frame(header, bg=C.bg)
        toolbar.pack(fill="x", pady=(14, 0))
        tk.Label(toolbar, text="Поиск", bg=C.bg, fg=C.dim, font=font(9)).pack(side="left", padx=(0, 8))
        self.search_entry = make_entry(toolbar, self.query, width=26)
        self.search_entry.pack(side="left")
        tk.Label(toolbar, text="Источник", bg=C.bg, fg=C.dim, font=font(9)).pack(side="left", padx=(16, 8))
        self.source_combo = ttk.Combobox(
            toolbar, textvariable=self.source_var, state="readonly", width=24,
            style="Sunshine.TCombobox", font=font(9),
        )
        self.source_combo.pack(side="left")
        self.source_combo.bind("<<ComboboxSelected>>", lambda _e: self._filters_changed(immediate=True))
        tk.Label(
            toolbar, text="Клик — ссылки для скачивания  ·  обложки подгружаются из Steam",
            bg=C.bg, fg=C.dim, font=font(8),
        ).pack(side="right")
        self.query.trace_add("write", lambda *_a: self._filters_changed(immediate=False))

        self.scroll = ScrollableFrame(self, bg=C.bg)
        self.scroll.pack(fill="both", expand=True, padx=(20, 10), pady=(2, 12))
        self.scroll.canvas.bind("<Configure>", self._on_canvas_configure, add="+")

    # ------------------------------------------------------------------ данные / обновление
    def on_show(self):
        self._shown_yet = True
        self.refresh(force=False)

    def _data_signature(self):
        try:
            sources = tuple(
                (s.get("id"), s.get("status"), int(s.get("count") or 0), s.get("updated_at") or "",
                 s.get("name") or "")
                for s in (self.app.store.sources or [])
            )
        except Exception:
            sources = ()
        try:
            library = tuple(
                (g.get("id"), g.get("title") or "", bool(g.get("favorite")),
                 g.get("cover") or "", g.get("cover_source") or "")
                for g in (self.app.store.library or [])
            )
        except Exception:
            library = ()
        return (sources, library)

    def refresh(self, force=False):
        if not force and not self._shown_yet:
            return
        try:
            sig = self._data_signature()
        except Exception:
            sig = None
        if force or sig != self._signature or not self._built:
            self._signature = sig
            try:
                self._entries = aggregate_catalog_games(self.app.store)
            except Exception:
                self._entries = []
            self._built = True
            self._update_source_filter()
            self._render()

    def _update_source_filter(self):
        names = []
        for entry in self._entries:
            for name in entry.get("sources") or []:
                if name not in names:
                    names.append(name)
        self._source_names = names
        values = [self.ALL_SOURCES] + names
        self.source_combo.configure(values=values)
        if self.source_var.get() not in values:
            self.source_var.set(self.ALL_SOURCES)

    def _filters_changed(self, immediate=False):
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except Exception:
                pass
            self._filter_job = None
        if immediate:
            self._limit = self.PAGE_SIZE
            self._render()
            return
        self._filter_job = self.after(220, self._apply_filter_job)

    def _apply_filter_job(self):
        self._filter_job = None
        self._limit = self.PAGE_SIZE
        self._render()

    # ------------------------------------------------------------------ отрисовка
    def _on_canvas_configure(self, event):
        cols = max(1, int((event.width - 12) // self.CELL_W))
        if cols != self._columns:
            self._columns = cols
            self._layout_cards()

    def _layout_cards(self):
        cols = max(1, self._columns or 4)
        body = self.scroll.body
        for col in range(max(cols, 8)):
            if col < cols:
                body.grid_columnconfigure(col, weight=1, uniform="catalog")
            else:
                body.grid_columnconfigure(col, weight=0, uniform="")
        for index, card in enumerate(self._cards):
            card.grid(row=index // cols, column=index % cols, padx=8, pady=8, sticky="n")

    def _filtered_entries(self):
        query = self.query.get().strip().casefold()
        source_name = self.source_var.get()
        result = []
        for entry in self._entries:
            if source_name and source_name != self.ALL_SOURCES:
                if source_name not in (entry.get("sources") or []):
                    continue
            if query:
                haystack = "{} {} {}".format(
                    entry.get("title") or "",
                    entry.get("description") or "",
                    " ".join(entry.get("sources") or []),
                ).casefold()
                if query not in haystack:
                    continue
            result.append(entry)
        return result

    def _render(self, rebuild_cards=True):
        if not self._built:
            return
        for child in self.scroll.body.winfo_children():
            child.destroy()
        self._cards = []
        entries = self._filtered_entries()
        total = len(self._entries)
        source_count = len(self._source_names)
        subtitle = "Игр из Sources: {}  ·  источников: {}".format(total, source_count)
        if self.query.get().strip() or self.source_var.get() != self.ALL_SOURCES:
            subtitle += "  ·  показано: {}".format(len(entries))
        self.subtitle_var.set(subtitle)

        if not self._entries:
            self._build_empty_state(total)
            return
        if not entries:
            box = tk.Frame(self.scroll.body, bg=C.bg)
            box.pack(pady=60, padx=20)
            tk.Label(box, text="Ничего не найдено", bg=C.bg, fg=C.text, font=font(17, "bold")).pack()
            tk.Label(
                box, text="Попробуйте изменить поиск или выбрать другой источник.",
                bg=C.bg, fg=C.muted, font=font(10),
            ).pack(pady=(6, 14))
            make_button(box, "Сбросить фильтр", self._reset_filters, kind="secondary", padx=16).pack()
            return

        shown = entries[:self._limit]
        for entry in shown:
            self._cards.append(self._build_card(entry))
        width = self.scroll.canvas.winfo_width()
        self._columns = max(1, int((width - 12) // self.CELL_W)) if width > 1 else 4
        self._layout_cards()
        remaining = len(entries) - len(shown)
        if remaining > 0:
            self._show_more_button(remaining)

    def _build_empty_state(self, total):
        box = tk.Frame(self.scroll.body, bg=C.bg)
        box.pack(pady=56, padx=20)
        tk.Label(box, text="Каталог пуст", bg=C.bg, fg=C.text, font=font(18, "bold")).pack()
        tk.Label(
            box,
            text="Подключите источники — игры из них появятся здесь с обложками и иконками. "
                 "Подойдут встроенный каталог источников, вставленная ссылка или свой JSON-фид.",
            bg=C.bg, fg=C.muted, font=font(10), justify="center", wraplength=540,
        ).pack(pady=(6, 16))
        row = tk.Frame(box, bg=C.bg)
        row.pack()
        make_button(row, "Каталог источников", self.app.open_source_catalog, kind="primary", padx=16).pack(
            side="left", padx=(0, 8)
        )
        make_button(row, "+ Добавить источник", self.app.open_add_source, kind="secondary", padx=14).pack(side="left")

    def _show_more_button(self, remaining):
        holder = tk.Frame(self.scroll.body, bg=C.bg)
        holder.grid(row=len(self._cards) // max(1, self._columns) + 1, column=0, columnspan=max(1, self._columns),
                    pady=(6, 18))
        make_button(
            holder, "Показать ещё {} (осталось {})".format(min(self.PAGE_SIZE, remaining), remaining),
            self._show_more, kind="secondary",
        ).pack()

    def _show_more(self):
        self._limit += self.PAGE_SIZE
        self._render()

    def _reset_filters(self):
        self.query.set("")
        self.source_var.set(self.ALL_SOURCES)
        self._limit = self.PAGE_SIZE
        self._render()

    # ------------------------------------------------------------------ обложка для карточки игры
    def request_cover(self, entry, width, height, radius, callback):
        """Возвращает PhotoImage из кэша/локального файла или запускает асинхронную загрузку."""
        cover_path = (entry.get("cover") or "").strip()
        if cover_path and os.path.isfile(cover_path):
            photo = load_rounded_cover(cover_path, width, height, radius)
            if photo is not None:
                return photo
        if cover_path.lower().startswith(("http://", "https://")):
            photo = self._images.get(cover_path, width, height, radius, lambda _k, p: callback(p))
            if photo is not None:
                return photo
            return None
        if self._steam is not None:
            title = entry.get("title") or ""
            raw = self._steam.peek(title)
            if raw:
                photo = build_cover_from_bytes(raw, width, height, radius)
                if photo is not None:
                    return photo

            def on_loaded(_key, loaded_raw):
                if not loaded_raw:
                    return
                loaded = build_cover_from_bytes(loaded_raw, width, height, radius)
                if loaded is not None:
                    callback(loaded)

            self._steam.get(title, on_loaded)
        return None

    def request_image(self, url, width, height, radius, callback):
        """Загружает произвольную картинку по URL (скриншот) со скруглением."""
        return self._images.get(url, width, height, radius, lambda _k, p: callback(p))

    # ------------------------------------------------------------------ подробности игры
    @staticmethod
    def _entry_local_details(entry):
        entry = entry or {}
        shots = normalize_screenshots(entry.get("screenshots") or [])
        req = normalize_requirements(entry.get("requirements"))
        storage = format_size_gb(entry.get("file_size") or "")
        if not storage and (req["minimum"] or req["recommended"]):
            storage = extract_storage_size(req)
        return {"screenshots": shots, "requirements": req, "storage": storage}

    def _merge_details(self, entry, steam, loaded=None):
        local = self._entry_local_details(entry)
        screenshots = []
        requirements = {"minimum": [], "recommended": []}
        storage = ""
        description = ""
        genres = []
        release_date = ""
        has_steam = isinstance(steam, dict)
        if has_steam:
            screenshots = normalize_screenshots(steam.get("screenshots") or [])
            requirements = normalize_requirements(steam.get("requirements"))
            storage = format_size_gb(steam.get("storage") or "")
            description = " ".join(html_to_lines(steam.get("description") or ""))
            genres = [str(g) for g in (steam.get("genres") or []) if g]
            release_date = str(steam.get("release_date") or "")
        if local["screenshots"]:
            screenshots = local["screenshots"]
        if local["requirements"]["minimum"] or local["requirements"]["recommended"]:
            requirements = local["requirements"]
        if not storage:
            storage = local["storage"]
        if not storage and (requirements["minimum"] or requirements["recommended"]):
            storage = extract_storage_size(requirements)
        if not storage:
            storage = format_size_gb((entry or {}).get("file_size") or "")
        if not storage and has_steam:
            storage = format_size_gb(steam.get("storage") or "")
        if loaded is None:
            loaded = has_steam or bool(local["screenshots"]) or bool(
                local["requirements"]["minimum"] or local["requirements"]["recommended"]
            )
        return {
            "screenshots": screenshots,
            "requirements": requirements,
            "storage": storage,
            "description": description,
            "genres": genres,
            "release_date": release_date,
            "loaded": bool(loaded),
            "has_steam": has_steam,
        }

    def peek_details(self, entry):
        """Подробности из JSON-источника/кэша Steam без обращения к сети."""
        steam = None
        if self._steam_details is not None:
            try:
                steam = self._steam_details.peek((entry or {}).get("title") or "")
            except Exception:
                steam = None
        return self._merge_details(entry, steam)

    def request_details(self, entry, callback):
        """Отдаёт подробности из кэша сразу и догружает скриншоты/требования из Steam."""
        initial = self.peek_details(entry)
        local = self._entry_local_details(entry)
        local_complete = bool(local["screenshots"]) and bool(
            local["requirements"]["minimum"] or local["requirements"]["recommended"]
        )
        if initial.get("has_steam") or local_complete:
            initial["loaded"] = True
            return initial
        if self._steam_details is None:
            initial["loaded"] = True
            return initial
        title = (entry or {}).get("title") or ""

        def on_loaded(_key, steam):
            merged = self._merge_details(entry, steam, loaded=True)
            try:
                callback(merged)
            except Exception:
                pass

        try:
            self._steam_details.get(title, on_loaded)
        except Exception:
            pass
        return initial

    # ------------------------------------------------------------------ карточки
    def _build_card(self, entry):
        card = tk.Frame(self.scroll.body, bg=C.bg, width=self.CARD_W)
        cover = tk.Canvas(
            card, width=self.CARD_W, height=self.COVER_H, bg=C.bg,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        cover.pack()
        state = {"photo": None}

        def draw_cover(hover=False):
            self._draw_cover(cover, entry, state.get("photo"), hover)

        cover_path = (entry.get("cover") or "").strip()
        title_for_cover = entry.get("title") or ""
        steam_cache_key = ("steam", normalize_title(title_for_cover), self.CARD_W, self.COVER_H)
        photo = None
        pending_cover = None
        if cover_path:
            if cover_path.lower().startswith(("http://", "https://")):
                cache_key = ("url", cover_path, self.CARD_W, self.COVER_H)
                photo = self._cover_photos.get(cache_key)
                if photo is None:
                    pending_cover = cover_path
            elif os.path.isfile(cover_path):
                cache_key = ("file", cover_path, self.CARD_W, self.COVER_H)
                photo = self._cover_photos.get(cache_key)
                if photo is None:
                    photo = load_rounded_cover(cover_path, self.CARD_W, self.COVER_H, 18)
                    if photo is not None:
                        self._cover_photos[cache_key] = photo
        if photo is None and self._steam is not None:
            # Уже найденная ранее обложка Steam из дискового кэша.
            cached_raw = self._steam.peek(title_for_cover)
            if cached_raw:
                photo = self._cover_photos.get(steam_cache_key)
                if photo is None:
                    photo = build_cover_from_bytes(cached_raw, self.CARD_W, self.COVER_H, 18)
                    if photo is not None:
                        self._cover_photos[steam_cache_key] = photo
        used_placeholder = False
        if photo is None:
            cache_key = ("ph", normalize_title(title_for_cover), self.CARD_W, self.COVER_H)
            photo = self._cover_photos.get(cache_key)
            if photo is None:
                photo = make_placeholder_cover(title_for_cover, self.CARD_W, self.COVER_H, 18)
                if photo is not None:
                    self._cover_photos[cache_key] = photo
            used_placeholder = True
        state["photo"] = photo
        draw_cover(False)

        def on_steam_loaded(_key, raw):
            if not raw:
                return
            loaded = build_cover_from_bytes(raw, self.CARD_W, self.COVER_H, 18)
            if loaded is None:
                return
            self._cover_photos[steam_cache_key] = loaded
            state["photo"] = loaded
            try:
                if cover.winfo_exists():
                    self._draw_cover(cover, entry, loaded, False)
            except Exception:
                pass

        if pending_cover:
            def on_cover_loaded(_key, loaded_photo):
                if loaded_photo is None:
                    # Обложка по URL из JSON не загрузилась — ищем в Steam по названию.
                    if used_placeholder and self._steam is not None:
                        self._steam.get(title_for_cover, on_steam_loaded)
                    return
                self._cover_photos[("url", pending_cover, self.CARD_W, self.COVER_H)] = loaded_photo
                state["photo"] = loaded_photo
                try:
                    if cover.winfo_exists():
                        self._draw_cover(cover, entry, loaded_photo, False)
                except Exception:
                    pass
            self._images.get(pending_cover, self.CARD_W, self.COVER_H, 14, on_cover_loaded)
        elif used_placeholder and self._steam is not None:
            self._steam.get(title_for_cover, on_steam_loaded)

        cover.bind("<Enter>", lambda _e: draw_cover(True))
        cover.bind("<Leave>", lambda _e: draw_cover(False))
        cover.bind("<Button-1>", lambda _e, item=entry: self.app.open_catalog_entry(item))

        title_text = entry.get("title") or "Без названия"
        if len(title_text) > 74:
            title_text = title_text[:71].rstrip() + "…"
        title = tk.Label(
            card, text=title_text, bg=C.bg, fg=C.text, font=font(10, "bold"),
            anchor="w", justify="left", wraplength=self.CARD_W, cursor="hand2",
        )
        title.pack(fill="x", padx=1, pady=(7, 2))
        title.bind("<Button-1>", lambda _e, item=entry: self.app.open_catalog_entry(item))

        strip = tk.Canvas(card, width=self.CARD_W, height=22, bg=C.bg, highlightthickness=0, bd=0)
        strip.pack(fill="x", padx=1)
        icon_state = {"photo": None}

        def draw_strip():
            self._draw_sources_strip(strip, entry, icon_state.get("photo"))

        icon_value = (entry.get("icon") or "").strip()
        if icon_value:
            if icon_value.lower().startswith(("http://", "https://")):
                cache_key = ("url", icon_value, 20, 20)
                icon_photo = self._cover_photos.get(cache_key)
                if icon_photo is None:
                    def on_icon_loaded(_key, loaded_photo):
                        if loaded_photo is None:
                            return
                        self._cover_photos[("url", icon_value, 20, 20)] = loaded_photo
                        icon_state["photo"] = loaded_photo
                        try:
                            if strip.winfo_exists():
                                self._draw_sources_strip(strip, entry, loaded_photo)
                        except Exception:
                            pass
                    self._images.get(icon_value, 20, 20, 10, on_icon_loaded)
                else:
                    icon_state["photo"] = icon_photo
            elif os.path.isfile(icon_value):
                cache_key = ("file", icon_value, 20, 20)
                icon_photo = self._cover_photos.get(cache_key)
                if icon_photo is None:
                    icon_photo = load_rounded_cover(icon_value, 20, 20, 10)
                    if icon_photo is not None:
                        self._cover_photos[cache_key] = icon_photo
                icon_state["photo"] = icon_photo
        draw_strip()

        meta_parts = [plural_sources(entry.get("source_count") or len(entry.get("sources") or []))]
        size_text = format_size_gb(entry.get("file_size") or "")
        if size_text:
            meta_parts.append(size_text)
        meta_color = C.accent if (entry.get("source_count") or 0) > 1 else C.dim
        meta = tk.Label(
            card, text="  ·  ".join(meta_parts), bg=C.bg, fg=meta_color, font=font(8),
            anchor="w", justify="left", wraplength=self.CARD_W,
        )
        meta.pack(fill="x", padx=1, pady=(2, 0))
        meta.bind("<Button-1>", lambda _e, item=entry: self.app.open_catalog_entry(item))
        strip.bind("<Button-1>", lambda _e, item=entry: self.app.open_catalog_entry(item))
        return card

    def _draw_cover(self, canvas, entry, photo, hover):
        try:
            canvas.delete("all")
            w, h = self.CARD_W, self.COVER_H
            if photo is not None:
                canvas.create_image(w // 2, h // 2, image=photo)
            else:
                canvas.create_polygon(
                    round_rect_points(0, 0, w, h, 18), smooth=True, fill=C.card_alt, outline="",
                )
                canvas.create_text(
                    w // 2, h // 2 - 6, text=initials_for_title(entry.get("title", "")),
                    fill=C.accent, font=font(34, "bold"),
                )
            count = entry.get("source_count") or len(entry.get("sources") or [])
            badge = "{} ист.".format(count)
            badge_w = 46 if count < 10 else 56
            canvas.create_polygon(
                round_rect_points(10, 10, 10 + badge_w, 32, 11), smooth=True,
                fill=C.accent_soft, outline="",
            )
            canvas.create_text(10 + badge_w / 2.0, 21, text=badge, fill=C.accent, font=font(8, "bold"))
            size_text = format_size_gb(entry.get("file_size") or "")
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
            lib = entry.get("library_game")
            if lib:
                cx, cy = w - 22, 22
                canvas.create_oval(cx - 14, cy - 14, cx + 14, cy + 14, fill="#10161d", outline=C.border)
                canvas.create_text(
                    cx, cy - 1, text="★" if lib.get("favorite") else "✓",
                    fill=C.yellow if lib.get("favorite") else C.green,
                    font=("Segoe UI Symbol", 12),
                )
            if hover:
                canvas.create_polygon(
                    round_rect_points(2, 2, w - 2, h - 2, 17), smooth=True,
                    outline=C.accent, width=2, fill="",
                )
        except tk.TclError:
            pass

    def _draw_sources_strip(self, canvas, entry, icon_photo=None):
        try:
            canvas.delete("all")
            x = 0
            if icon_photo is not None:
                canvas.create_image(0, 1, image=icon_photo, anchor="nw")
                x = 25
            names = entry.get("sources") or []
            max_icons = max(1, (self.CARD_W - x - 26) // 22)
            for index, name in enumerate(names[:max_icons]):
                rgb = _palette_for(name)[2]
                color = "#%02x%02x%02x" % (rgb[0], rgb[1], rgb[2])
                cx = x + index * 22 + 10
                cy = 11
                canvas.create_oval(cx - 9, cy - 9, cx + 9, cy + 9, fill=color, outline="")
                canvas.create_text(
                    cx, cy - 1, text=initials_for_title(name)[:2], fill="#0b1016", font=font(7, "bold"),
                )
            rest = len(names) - max_icons
            if rest > 0:
                canvas.create_text(
                    x + max_icons * 22 + 2, 11, text="+{}".format(rest), anchor="w",
                    fill=C.muted, font=font(8, "bold"),
                )
            elif names:
                label = names[0][:18] + ("…" if len(names[0]) > 18 else "")
                if len(names) == 1:
                    canvas.create_text(
                        x + 24, 11, text=label, anchor="w", fill=C.dim, font=font(8),
                    )
        except tk.TclError:
            pass
