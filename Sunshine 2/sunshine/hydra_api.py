# -*- coding: utf-8 -*-
"""Клиент публичного API официального Hydra Launcher (api.hydralauncher.gg).

Используются только публичные эндпоинты без авторизации:
  POST /catalogue/search               — поиск по официальному каталогу Hydra;
  GET  /catalogue/search/suggestions   — подсказки поиска;
  GET  /games/{shop}/{objectId}        — карточка игры;
  GET  /games/{shop}/{objectId}/stats  — статистика (рейтинг, загрузки, игроки);
  GET  /games/{shop}/{objectId}/assets — официальные обложки и арты.

Модуль работает на Python 3.8 / Windows 7 и использует только стандартную библиотеку.
"""

import hashlib
import json
import os
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .cover_service import clean_game_title, score_title

API_BASE = "https://api.hydralauncher.gg"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 SunshineLauncher"
)
DEFAULT_TIMEOUT = 20
SEARCH_TTL = 30 * 60
DETAILS_TTL = 7 * 24 * 3600
STATS_TTL = 60 * 60
ASSETS_TTL = 7 * 24 * 3600
MIN_TAKE = 5


class HydraApiError(Exception):
    """Ошибка обращения к публичному API Hydra."""


def hydra_game_url(hydra_id=""):
    hid = str(hydra_id or "").strip()
    if hid:
        return "https://hydra.la/game/{}".format(urllib.parse.quote(hid))
    return "https://hydralauncher.gg"


def _as_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def _as_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def _string_list(value):
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value if isinstance(item, str) and item.strip()]


def _stores(value):
    result = []
    for store in value or []:
        if not isinstance(store, dict):
            continue
        shop = str(store.get("shop") or "").strip()
        object_id = str(store.get("objectId") or store.get("object_id") or "").strip()
        if shop and object_id:
            result.append({"shop": shop, "object_id": object_id})
    return result


def normalize_search_edge(edge):
    """Приводит запись из ответа POST /catalogue/search к словарю приложения."""
    if not isinstance(edge, dict):
        return None
    shop = str(edge.get("shop") or "steam").strip() or "steam"
    object_id = str(edge.get("objectId") or edge.get("object_id") or "").strip()
    title = str(edge.get("title") or "").strip()
    if not title:
        return None
    hydra_id = str(edge.get("id") or "").strip()
    release_year = edge.get("releaseYear")
    if release_year is None:
        release_year = edge.get("release_year")
    return {
        "shop": shop,
        "object_id": object_id,
        "title": title,
        "genres": _string_list(edge.get("genres")),
        "release_year": release_year,
        "image": str(edge.get("libraryImageUrl") or edge.get("image") or "").strip(),
        "stores": _stores(edge.get("stores")),
        "hydra_id": hydra_id,
        "hydra_url": hydra_game_url(hydra_id),
        "deck": str(edge.get("deckCompatibility") or "").strip(),
        "tier": str(edge.get("tier") or "").strip(),
        "download_sources": _string_list(edge.get("downloadSources") or edge.get("download_sources")),
    }


def normalize_game_details(data):
    """Приводит ответ GET /games/{shop}/{objectId} к словарю приложения."""
    if not isinstance(data, dict):
        return None
    title = str(data.get("title") or "").strip()
    object_id = str(data.get("objectId") or data.get("object_id") or "").strip()
    shop = str(data.get("shop") or "steam").strip() or "steam"
    if not title and not object_id:
        return None
    release_date = str(data.get("releaseDate") or data.get("release_date") or "")
    release_year = data.get("releaseYear")
    if release_year is None and len(release_date) >= 4 and release_date[:4].isdigit():
        release_year = int(release_date[:4])
    return {
        "shop": shop,
        "object_id": object_id,
        "title": title,
        "developer": str(data.get("developer") or "").strip(),
        "publisher": str(data.get("publisher") or "").strip(),
        "genres": _string_list(data.get("genres")),
        "tags": [str(t) for t in (data.get("tags") or []) if isinstance(t, (str, int))],
        "release_year": release_year,
        "release_date": release_date,
        "cover_image": str(data.get("coverImageUrl") or "").strip(),
        "library_image": str(data.get("libraryImageUrl") or "").strip(),
        "hero_image": str(data.get("libraryHeroImageUrl") or "").strip(),
        "logo_image": str(data.get("logoImageUrl") or "").strip(),
        "icon": str(data.get("iconUrl") or "").strip(),
        "install_count": _as_int(data.get("installCount")),
        "achievement_count": _as_int(data.get("achievementCount")),
        "achievements_points": _as_int(data.get("achievementsPointsTotal")),
        "average_score": _as_float(data.get("averageReviewScore") or 0.0),
        "review_count": _as_int(data.get("reviewCount")),
        "available_shops": _string_list(data.get("availableShops") or data.get("available_shops")),
        "stores": _stores(data.get("stores")),
    }


def normalize_game_stats(data):
    """Приводит ответ GET /games/{shop}/{objectId}/stats к словарю приложения."""
    if not isinstance(data, dict):
        data = {}
    return {
        "player_count": _as_int(data.get("playerCount") or data.get("player_count")),
        "download_count": _as_int(data.get("downloadCount") or data.get("download_count")),
        "average_score": _as_float(data.get("averageScore") or data.get("average_score"), 0.0),
        "review_count": _as_int(data.get("reviewCount") or data.get("review_count")),
    }


def normalize_game_assets(data):
    """Приводит ответ GET /games/{shop}/{objectId}/assets к словарю приложения."""
    if not isinstance(data, dict):
        return {}
    images = data.get("images")
    return {
        "object_id": str(data.get("objectId") or ""),
        "shop": str(data.get("shop") or "steam"),
        "title": str(data.get("title") or ""),
        "icon": str(data.get("iconUrl") or ""),
        "hero_image": str(data.get("libraryHeroImageUrl") or ""),
        "library_image": str(data.get("libraryImageUrl") or ""),
        "logo_image": str(data.get("logoImageUrl") or ""),
        "short_url": str(data.get("shortUrl") or ""),
        "slug": str(data.get("slug") or ""),
        "images": images if isinstance(images, dict) else {},
    }


def pick_best_catalogue_game(title, games):
    """Выбирает наиболее подходящую игру официального каталога по названию."""
    best = None
    best_score = 0.0
    for game in games or []:
        if not isinstance(game, dict):
            continue
        name = game.get("title") or ""
        score = score_title(title, name)
        if score > best_score:
            best_score = score
            best = game
    if best is not None and best_score >= 0.55:
        return best
    return None


def run_async(widget, fn, callback, poll_ms=60):
    """Выполняет fn() в фоновом потоке и вызывает callback(result, error) в UI-потоке.

    Все обращения к Tk (widget.after) выполняются только из главного потока:
    рабочий поток кладёт результат в queue, а главный поток опрашивает её.
    """
    result_queue = queue.Queue()

    def worker():
        result = None
        error = None
        try:
            result = fn()
        except Exception as exc:
            error = str(exc) or exc.__class__.__name__
        result_queue.put((result, error))

    def poll():
        try:
            payload = result_queue.get_nowait()
        except queue.Empty:
            try:
                widget.after(poll_ms, poll)
            except Exception:
                pass
            return
        result, error = payload
        try:
            callback(result, error)
        except Exception:
            pass

    try:
        widget.after(poll_ms, poll)
    except Exception:
        return
    threading.Thread(target=worker, name="hydra-api", daemon=True).start()


class HydraApi:
    """Публичный API Hydra с дисковым и оперативным кэшем."""

    def __init__(self, data_dir=None, base_url=API_BASE, timeout=DEFAULT_TIMEOUT):
        self.base_url = (base_url or API_BASE).rstrip("/")
        self.timeout = timeout
        self.cache_dir = Path(data_dir) / "hydra_cache" if data_dir else None
        self._mem = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ HTTP / кэш
    def _http_json(self, method, path, body=None):
        url = self.base_url + path
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(4 * 1024 * 1024)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read(300).decode("utf-8", "replace")
            except Exception:
                pass
            raise HydraApiError("Hydra API HTTP {}{}".format(exc.code, (": " + detail[:160]) if detail else ""))
        except HydraApiError:
            raise
        except Exception as exc:
            raise HydraApiError("Не удалось подключиться к Hydra API: {}".format(exc))
        try:
            return json.loads(raw.decode("utf-8-sig"))
        except Exception as exc:
            raise HydraApiError("Hydra API вернул некорректный JSON: {}".format(exc))

    def _cache_file(self, key):
        if self.cache_dir is None:
            return None
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return self.cache_dir / (digest + ".json")

    def _cached(self, key, ttl, loader, memory_ttl=None):
        now = time.time()
        if memory_ttl is not None:
            with self._lock:
                entry = self._mem.get(key)
                if entry and now - entry[0] < memory_ttl:
                    return entry[1]
        path = self._cache_file(key)
        if path is not None:
            try:
                if path.is_file() and now - path.stat().st_mtime < ttl:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    with self._lock:
                        self._mem[key] = (now, data)
                    return data
            except Exception:
                pass
        data = loader()
        with self._lock:
            self._mem[key] = (now, data)
        if path is not None:
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                os.replace(str(tmp), str(path))
            except Exception:
                pass
        return data

    # ------------------------------------------------------------------ каталог
    def search_catalogue(self, title="", take=30, skip=0, sort_by="popularity", sort_order="desc",
                         genres=None, developers=None, publishers=None, tags=None):
        """POST /catalogue/search → (список игр, всего найдено)."""
        take = max(MIN_TAKE, _as_int(take, 30))
        skip = max(0, _as_int(skip, 0))
        body = {
            "title": (title or "").strip(),
            "sortBy": sort_by or "popularity",
            "sortOrder": sort_order or "desc",
            "tags": list(tags or []),
            "publishers": list(publishers or []),
            "genres": list(genres or []),
            "developers": list(developers or []),
            "protondbSupportBadges": [],
            "deckCompatibility": [],
            "take": take,
            "skip": skip,
        }
        key = "search:" + json.dumps(body, sort_keys=True, ensure_ascii=False)

        def load():
            data = self._http_json("POST", "/catalogue/search", body)
            if not isinstance(data, dict):
                raise HydraApiError("Hydra API вернул неожиданный ответ каталога")
            games = []
            for edge in data.get("edges") or []:
                normalized = normalize_search_edge(edge)
                if normalized:
                    games.append(normalized)
            return {"games": games, "count": _as_int(data.get("count"), len(games))}

        data = self._cached(key, SEARCH_TTL, load, memory_ttl=120)
        return list(data.get("games") or []), _as_int(data.get("count"), 0)

    def suggestions(self, query, limit=5, shop="steam"):
        """GET /catalogue/search/suggestions → подсказки по названию."""
        query = (query or "").strip()
        if not query:
            return []
        limit = max(1, min(10, _as_int(limit, 5)))
        path = "/catalogue/search/suggestions?" + urllib.parse.urlencode({
            "query": query, "limit": str(limit), "shop": shop or "steam",
        })
        data = self._cached("suggest:" + path, 600, lambda: self._http_json("GET", path), memory_ttl=60)
        result = []
        for item in data if isinstance(data, list) else []:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            result.append({
                "title": title,
                "shop": str(item.get("shop") or "steam"),
                "object_id": str(item.get("objectId") or ""),
                "icon": str(item.get("iconUrl") or ""),
            })
        return result

    # ------------------------------------------------------------------ игры
    def game_details(self, shop, object_id):
        """GET /games/{shop}/{objectId} → карточка игры в официальном каталоге Hydra."""
        shop = str(shop or "steam").strip() or "steam"
        object_id = str(object_id or "").strip()
        if not object_id:
            raise HydraApiError("Не указан objectId игры")

        def load():
            data = self._http_json(
                "GET", "/games/{}/{}".format(urllib.parse.quote(shop), urllib.parse.quote(object_id))
            )
            normalized = normalize_game_details(data)
            if normalized is None:
                raise HydraApiError("Hydra API вернул пустую карточку игры")
            return normalized

        return self._cached("game:{}:{}".format(shop, object_id), DETAILS_TTL, load, memory_ttl=600)

    def game_stats(self, shop, object_id):
        """GET /games/{shop}/{objectId}/stats → рейтинг, загрузки, игроки."""
        shop = str(shop or "steam").strip() or "steam"
        object_id = str(object_id or "").strip()
        if not object_id:
            return normalize_game_stats({})

        def load():
            return normalize_game_stats(self._http_json(
                "GET", "/games/{}/{}/stats".format(urllib.parse.quote(shop), urllib.parse.quote(object_id))
            ))

        return self._cached("stats:{}:{}".format(shop, object_id), STATS_TTL, load, memory_ttl=300)

    def game_assets(self, shop, object_id):
        """GET /games/{shop}/{objectId}/assets → официальные обложки, герой и логотип."""
        shop = str(shop or "steam").strip() or "steam"
        object_id = str(object_id or "").strip()
        if not object_id:
            return {}

        def load():
            return normalize_game_assets(self._http_json(
                "GET", "/games/{}/{}/assets".format(urllib.parse.quote(shop), urllib.parse.quote(object_id))
            ))

        return self._cached("assets:{}:{}".format(shop, object_id), ASSETS_TTL, load, memory_ttl=600)

    def find_game(self, title):
        """Ищет игру в официальном каталоге Hydra по названию; None, если не найдено."""
        query = (clean_game_title(title) or title or "").strip()
        if not query:
            return None
        try:
            games, _count = self.search_catalogue(query, take=MIN_TAKE)
        except Exception:
            return None
        game = pick_best_catalogue_game(query, games)
        if game is None:
            return None
        result = dict(game)
        try:
            result["stats"] = self.game_stats(game.get("shop") or "steam", game.get("object_id") or "")
        except Exception:
            result["stats"] = normalize_game_stats({})
        return result

    def game_summary(self, shop, object_id):
        """Карточка + статистика одним вызовом (для Hydra-диалога)."""
        details = self.game_details(shop, object_id)
        try:
            stats = self.game_stats(shop, object_id)
        except Exception:
            stats = normalize_game_stats({})
        return {"details": details, "stats": stats}
