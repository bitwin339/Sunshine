# -*- coding: utf-8 -*-
"""Страница «Hydra»: официальный каталог Hydra Launcher (api.hydralauncher.gg)."""

import tkinter as tk
import tkinter.font as tkfont
import webbrowser

from .bigpicture import initials_for_title, round_rect_points
from .hydra_api import run_async
from .theme import C, font
from .widgets import ScrollableFrame, make_button, make_entry


def _bottom_bar_points(w, h, bar_h, r=12):
    """????? ?????? ? ???????????? ??????? ?????? ??? ??????? ?? ???????."""
    r = max(1.0, min(float(r), w / 2.0, bar_h))
    y = h - bar_h
    return [0, y, w, y, w, h - r, w, h, w - r, h, r, h, 0, h, 0, h - r]


class HydraPage(tk.Frame):
    """Поиск и популярные игры официального каталога Hydra, совместимый с Windows 7."""

    PAGE_SIZE = 30
    CARD_W = 204
    COVER_H = 100
    CELL_W = 220

    def __init__(self, parent, app):
        super().__init__(parent, bg=C.bg)
        self.app = app
        self.query_var = tk.StringVar()
        self.subtitle_var = tk.StringVar(value="Официальный каталог Hydra Launcher")
        self._games = []
        self._count = 0
        self._query = ""
        self._loading = False
        self._loaded = False
        self._error = ""
        self._request_id = 0
        self._cards = []
        self._columns = 0
        self._cover_images = []
        self._footer = None

        header = tk.Frame(self, bg=C.bg)
        header.pack(fill="x", padx=28, pady=(22, 8))
        top = tk.Frame(header, bg=C.bg)
        top.pack(fill="x")
        right = tk.Frame(top, bg=C.bg)
        right.pack(side="right", anchor="n")
        make_button(
            right, "Обновить", lambda: self._load(query=self._query), kind="secondary",
            size=9, padx=12, pady=6,
        ).pack(side="right")
        make_button(
            right, "hydralauncher.gg", lambda: webbrowser.open("https://hydralauncher.gg"),
            kind="secondary", size=9, padx=10, pady=6,
        ).pack(side="right", padx=(0, 8))
        left = tk.Frame(top, bg=C.bg)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(left, text="Hydra", bg=C.bg, fg=C.text, font=font(24, "bold"), anchor="w").pack(anchor="w")
        tk.Label(
            left, textvariable=self.subtitle_var, bg=C.bg, fg=C.muted, font=font(9), anchor="w",
            justify="left", wraplength=520,
        ).pack(anchor="w", pady=(3, 0))

        toolbar = tk.Frame(header, bg=C.bg)
        toolbar.pack(fill="x", pady=(14, 0))
        tk.Label(toolbar, text="Поиск", bg=C.bg, fg=C.dim, font=font(9)).pack(side="left", padx=(0, 8))
        self.search_entry = make_entry(toolbar, self.query_var, width=30)
        self.search_entry.pack(side="left")
        self.search_entry.bind("<Return>", lambda _e: self._search())
        make_button(toolbar, "Найти", self._search, kind="primary", size=9, padx=14, pady=6).pack(
            side="left", padx=(8, 0)
        )
        make_button(toolbar, "Популярное", self._show_popular, kind="secondary", size=9, padx=12, pady=6).pack(
            side="left", padx=(6, 0)
        )
        tk.Label(
            toolbar, text="api.hydralauncher.gg  ·  кэш hydra_cache", bg=C.bg, fg=C.dim, font=font(8),
        ).pack(side="right")

        self.scroll = ScrollableFrame(self, bg=C.bg)
        self.scroll.pack(fill="both", expand=True, padx=(20, 10), pady=(2, 12))
        self.scroll.canvas.bind("<Configure>", self._on_canvas_configure, add="+")

    # ------------------------------------------------------------------ навигация / данные
    def on_show(self):
        if not self._loaded and not self._loading:
            self._load(query="")

    def _search(self):
        self._load(query=self.query_var.get().strip())

    def _show_popular(self):
        self.query_var.set("")
        self._load(query="")

    def _load(self, query="", append=False):
        api = getattr(self.app, "hydra_api", None)
        if api is None:
            self._error = "Hydra API недоступен"
            self._loaded = True
            self._loading = False
            self._render()
            return
        if append and (self._loading or not self._games):
            return
        self._request_id += 1
        request_id = self._request_id
        if not append:
            self._query = query or ""
            self._games = []
            self._count = 0
        self._loading = True
        self._error = ""
        self._render()
        skip = len(self._games) if append else 0
        take = self.PAGE_SIZE
        search_query = (self._query if append else query) or ""

        def work():
            return api.search_catalogue(search_query, take=take, skip=skip)

        def done(result, error):
            if request_id != self._request_id:
                return
            self._loading = False
            self._loaded = True
            if error:
                self._error = str(error)
                self._render()
                return
            games, count = result
            if append:
                existing = {(g.get("shop"), g.get("object_id")) for g in self._games}
                for game in games:
                    key = (game.get("shop"), game.get("object_id"))
                    if key not in existing:
                        self._games.append(game)
                        existing.add(key)
            else:
                self._games = list(games)
            self._count = int(count or 0)
            self._render()

        run_async(self, work, done)

    # ------------------------------------------------------------------ отрисовка
    def _render(self):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        body = self.scroll.body
        try:
            for child in body.winfo_children():
                child.destroy()
        except Exception:
            return
        self._cards = []
        self._cover_images = []
        self._columns = 0
        self._footer = None
        title_text = "Официальный каталог Hydra"
        if self._query:
            title_text += "  ·  поиск: «{}»".format(self._query)
        if self._error:
            title_text += "  ·  ошибка"
        elif self._count:
            title_text += "  ·  игр: {}".format(self._count)
            if self._games and len(self._games) < self._count:
                title_text += "  ·  показано: {}".format(len(self._games))
        elif self._loading:
            title_text = "Загрузка каталога Hydra…"
        self.subtitle_var.set(title_text)

        if self._error and not self._games:
            box = tk.Frame(body, bg=C.bg)
            box.pack(pady=64, padx=20)
            tk.Label(box, text="Не удалось загрузить каталог Hydra", bg=C.bg, fg=C.text, font=font(16, "bold")).pack()
            tk.Label(
                box, text=self._error, bg=C.bg, fg=C.muted, font=font(9),
                justify="center", wraplength=560,
            ).pack(pady=(8, 14))
            make_button(box, "Повторить", lambda: self._load(query=self._query), kind="primary").pack()
            return
        if not self._games:
            if self._loading:
                box = tk.Frame(body, bg=C.bg)
                box.pack(pady=70, padx=20)
                tk.Label(box, text="Загрузка каталога Hydra…", bg=C.bg, fg=C.muted, font=font(12)).pack()
                return
            box = tk.Frame(body, bg=C.bg)
            box.pack(pady=64, padx=20)
            tk.Label(box, text="Ничего не найдено", bg=C.bg, fg=C.text, font=font(16, "bold")).pack()
            tk.Label(
                box, text="Попробуйте изменить запрос или откройте популярные игры Hydra.",
                bg=C.bg, fg=C.muted, font=font(9),
            ).pack(pady=(6, 14))
            make_button(box, "Популярное", self._show_popular, kind="secondary").pack()
            return

        for game in self._games:
            self._cards.append(self._build_card(game))
        width = self.scroll.canvas.winfo_width()
        self._columns = max(1, int((width - 12) // self.CELL_W)) if width > 1 else 3

        if self._loading:
            self._footer = tk.Label(body, text="Загрузка следующей страницы…", bg=C.bg, fg=C.dim, font=font(9))
        elif len(self._games) < self._count:
            self._footer = tk.Frame(body, bg=C.bg)
            make_button(
                self._footer,
                "Показать ещё (осталось {})".format(max(0, self._count - len(self._games))),
                lambda: self._load(query=self._query, append=True),
                kind="secondary", size=9, padx=14, pady=6,
            ).pack()
        self._layout_cards()

    def _on_canvas_configure(self, event):
        cols = max(1, int((event.width - 12) // self.CELL_W))
        if cols != self._columns:
            self._columns = cols
            self._layout_cards()

    def _layout_cards(self):
        cols = max(1, self._columns or 3)
        body = self.scroll.body
        try:
            for col in range(max(cols, 10)):
                if col < cols:
                    body.grid_columnconfigure(col, weight=1, uniform="hydra")
                else:
                    body.grid_columnconfigure(col, weight=0, uniform="")
            for index, card in enumerate(self._cards):
                if card.winfo_exists():
                    card.grid(row=index // cols, column=index % cols, padx=8, pady=8, sticky="n")
            if self._footer is not None and self._footer.winfo_exists():
                rows = (len(self._cards) + cols - 1) // cols if self._cards else 0
                self._footer.grid(row=rows, column=0, columnspan=cols, pady=(6, 14))
        except Exception:
            pass

    def _build_card(self, game):
        card = tk.Frame(self.scroll.body, bg=C.bg, width=self.CARD_W)
        canvas = tk.Canvas(
            card, width=self.CARD_W, height=self.COVER_H, bg=C.bg,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        canvas.pack()
        state = {"photo": None}

        def open_dialog(_event=None):
            try:
                self.app.open_hydra_game(game)
            except Exception:
                pass

        title_text = game.get("title") or "Без названия"
        if len(title_text) > 30:
            title_text = title_text[:29].rstrip() + "…"
        meta_parts = []
        genres = [g for g in (game.get("genres") or []) if g][:2]
        if genres:
            meta_parts.append(", ".join(genres))
        year = game.get("release_year")
        if year:
            meta_parts.append(str(year))
        if not meta_parts:
            meta_parts.append("Hydra")
        meta_text = "  ·  ".join(meta_parts)
        shop = (game.get("shop") or "steam").upper()

        def draw_cover(hover=False):
            try:
                if not canvas.winfo_exists():
                    return
                canvas.delete("all")
                w, h = self.CARD_W, self.COVER_H
                photo = state.get("photo")
                if photo is not None:
                    canvas.create_image(w // 2, h // 2, image=photo)
                else:
                    canvas.create_polygon(
                        round_rect_points(0, 0, w, h, 14), smooth=True, fill=C.card_alt, outline="",
                    )
                    canvas.create_text(
                        w // 2, h // 2 - 10, text=initials_for_title(title_text),
                        fill=C.accent, font=font(26, "bold"),
                    )
                # Затемняющая плашка снизу — как заголовок на карточках Hydra.
                canvas.create_polygon(
                    _bottom_bar_points(w, h, 42, 12), smooth=True, fill="#0c0c0e", outline="",
                )
                canvas.create_text(
                    11, h - 27, text=title_text, anchor="w", fill="#ffffff", font=font(10, "bold"),
                )
                canvas.create_text(
                    11, h - 10, text=meta_text, anchor="w", fill="#aeb0b8", font=font(8),
                )
                try:
                    badge_w = tkfont.Font(font=font(7, "bold")).measure(shop) + 14
                except Exception:
                    badge_w = 44
                canvas.create_polygon(
                    round_rect_points(8, 8, 8 + badge_w, 26, 9), smooth=True,
                    fill="#0c0c0e", outline=C.border,
                )
                canvas.create_text(8 + badge_w / 2.0, 17, text=shop, fill=C.text, font=font(7, "bold"))
                if hover:
                    canvas.create_polygon(
                        round_rect_points(2, 2, w - 2, h - 2, 12), smooth=True,
                        outline=C.accent, width=2, fill="",
                    )
            except tk.TclError:
                pass

        draw_cover(False)
        image_url = (game.get("image") or "").strip()
        if image_url.lower().startswith(("http://", "https://")):
            def on_loaded(loaded):
                if loaded is None:
                    return
                try:
                    if not canvas.winfo_exists():
                        return
                except Exception:
                    return
                self._cover_images.append(loaded)
                state["photo"] = loaded
                draw_cover(False)

            try:
                photo = self.app.catalog_page.request_image(
                    image_url, self.CARD_W, self.COVER_H, 14, on_loaded,
                )
            except Exception:
                photo = None
            if photo is not None:
                self._cover_images.append(photo)
                state["photo"] = photo
                draw_cover(False)

        canvas.bind("<Enter>", lambda _e: draw_cover(True))
        canvas.bind("<Leave>", lambda _e: draw_cover(False))
        canvas.bind("<Button-1>", open_dialog)
        return card
