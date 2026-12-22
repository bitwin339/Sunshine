"""Поиск обложек игр в Steam по названию (без API-ключа) с кэшем на диске.

Используется страницей «Каталог» для игр из JSON-источников, где нет своих обложек.
Steam Store Search API и CDN обложек публичные; результаты кэшируются в
<data_dir>/catalog_covers (map.json + <appid>.jpg), чтобы не запрашивать повторно.
"""

import difflib
import json
import os
import queue
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .bigpicture import normalize_title

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MAP_TTL = 30 * 24 * 3600
NOT_FOUND_TTL = 3 * 24 * 3600
MAX_IMAGE_BYTES = 8 * 1024 * 1024
COVER_URLS = (
    "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg",
    "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900_2x.jpg",
    "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/capsule_616x353.jpg",
    "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg",
)


def clean_game_title(title):
    """Очищает название игры из repack-фида до названия для поиска в Steam."""
    text = (title or "").replace("\u00a0", " ").strip()
    if not text:
        return ""
    # ведущие теги вида [DL] [P]
    text = re.sub(r"^\s*(?:\[[^\]]*\]\s*)+", "", text)
    # хвосты после "|" (PC | Repack и т.п.) и после "[" ([v 1.02], [RUS + ENG])
    text = re.split(r"\s*\|\s*", text)[0]
    text = re.split(r"\s*\[", text)[0]
    # скобки в конце: (2011), (v1.4.18262), (Ragnarok), (Digital Deluxe)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"\s*\([^()]*\)\s*$", "", text)
    # тире-разделители и маркеры изданий/дополнений/версий
    text = re.split(r"\s+[–—]\s+", text)[0]
    text = re.split(
        r"(?i)\s+-\s+(?:repack|free download|update|build|dlc|complete|deluxe|ultimate|"
        r"gold|premium|digital|all dlc|rus|eng|pc|multiplayer|online|soundtrack|ost)\b",
        text,
    )[0]
    text = re.split(r"(?i)\s+free download\b", text)[0]
    text = re.split(r"(?i)\s+repack\b", text)[0]
    text = re.split(r",?\s+\+\s+", text)[0]
    text = re.split(r"(?i),?\s+(?:v|ver\.?)\s*\d+(?:\.\d+)*.*$", text)[0]
    text = re.split(r"(?i)\s+build\s+\d+.*$", text)[0]
    text = re.split(r"(?i)\s+(?:update|dlc|patch)\s+\d+.*$", text)[0]
    text = re.split(r"(?i)\s+(?:pc|rus|eng|multiplayer|online[- ]?fix)\b.*$", text)[0]
    text = re.sub(r"(?i)\s+\d+(?:\.\d+){1,}\s*$", "", text)  # версия в конце: 1.0.1.15
    text = text.strip(" -–—:|/")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def score_title(query, candidate):
    """Насколько название из Steam похоже на искомую игру (0..1)."""
    q = normalize_title(clean_game_title(query) or query)
    c = normalize_title(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    ratio = difflib.SequenceMatcher(None, q, c).ratio()
    if q in c or c in q:
        ratio = max(ratio, 0.9)
    q_tokens = set(re.findall(r"[0-9a-zа-яё]+", q))
    c_tokens = set(re.findall(r"[0-9a-zа-яё]+", c))
    overlap = len(q_tokens & c_tokens) / float(max(1, len(q_tokens)))
    score = ratio * 0.65 + overlap * 0.35
    for word in ("demo", "soundtrack", "artbook", "season pass", "ost", "dlc", "playtest", "redmod"):
        if word in c and word not in q:
            score -= 0.25
            break
    return max(0.0, score)


def pick_best_appid(query, items):
    """Выбирает Steam appid по результатам storesearch или 0, если совпадения нет."""
    best_appid = 0
    best_score = 0.0
    for item in items or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") not in (None, "app"):
            continue
        try:
            appid = int(item.get("id") or 0)
        except Exception:
            continue
        if appid <= 0:
            continue
        name = item.get("name") or ""
        score = score_title(query, name)
        if score > best_score:
            best_score = score
            best_appid = appid
    if best_appid and best_score >= 0.5:
        return best_appid
    return 0


class SteamCoverService:
    """Фоновый поиск обложек в Steam (2 потока) + дисковый и оперативный кэш."""

    def __init__(self, root, data_dir):
        self.root = root
        self.cache_dir = Path(data_dir) / "catalog_covers"
        self.map_path = self.cache_dir / "map.json"
        self.lock = threading.Lock()
        self.map = self._load_map()
        self.results = {}
        self.pending = {}
        self.queued = set()
        self.jobs = queue.Queue()
        self.out_queue = queue.Queue()
        self.workers_started = False
        self._poll_job = None

    # ------------------------------------------------------------------ кэш
    def _load_map(self):
        try:
            data = json.loads(self.map_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        titles = data.get("titles") if isinstance(data, dict) else None
        return titles if isinstance(titles, dict) else {}

    def _save_map(self):
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.map_path.with_suffix(".tmp")
            with self.lock:
                payload = {"version": 1, "titles": dict(self.map)}
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            os.replace(str(tmp), str(self.map_path))
        except Exception:
            pass

    @staticmethod
    def _key(title):
        cleaned = clean_game_title(title) or (title or "")
        return normalize_title(cleaned)

    def peek(self, title):
        """Быстро возвращает байты обложки из кэша (без сети) или None."""
        key = self._key(title)
        if not key:
            return None
        if key in self.results:
            return self.results[key]
        with self.lock:
            info = self.map.get(key)
        if not isinstance(info, dict):
            return None
        try:
            appid = int(info.get("appid") or 0)
        except Exception:
            appid = 0
        if appid <= 0:
            return None
        path = self.cache_dir / "{}.jpg".format(appid)
        try:
            if path.is_file():
                data = path.read_bytes()
                if data:
                    return data
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------ публичный запрос
    def get(self, title, callback):
        """Асинхронно ищет обложку; callback(key, bytes|None) вызывается в главном потоке."""
        key = self._key(title)
        if not key:
            self._invoke(callback, "", None)
            return
        if key in self.results:
            self._invoke(callback, key, self.results[key])
            return
        if callback is not None:
            self.pending.setdefault(key, []).append(callback)
        if key in self.queued:
            return
        self.queued.add(key)
        self.jobs.put((key, clean_game_title(title) or title or ""))
        self._ensure_workers()
        self._schedule_poll()

    def _invoke(self, callback, key, raw):
        if callback is None:
            return
        try:
            self.root.after(0, lambda: callback(key, raw))
        except Exception:
            try:
                callback(key, raw)
            except Exception:
                pass

    def _schedule_poll(self):
        if self._poll_job is not None:
            return
        try:
            self._poll_job = self.root.after(80, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self):
        self._poll_job = None
        while True:
            try:
                key, raw = self.out_queue.get_nowait()
            except queue.Empty:
                break
            self.queued.discard(key)
            self.results[key] = raw
            callbacks = self.pending.pop(key, [])
            for callback in callbacks:
                try:
                    callback(key, raw)
                except Exception:
                    pass
        if self.pending:
            self._schedule_poll()

    # ------------------------------------------------------------------ воркеры
    def _ensure_workers(self):
        if self.workers_started:
            return
        self.workers_started = True
        for index in range(2):
            threading.Thread(
                target=self._worker, name="steam-cover-{}".format(index), daemon=True
            ).start()

    def _worker(self):
        while True:
            key, query = self.jobs.get()
            raw = None
            try:
                raw = self._resolve(key, query)
            except Exception:
                raw = None
            self.out_queue.put((key, raw))
            self.jobs.task_done()
            time.sleep(0.15)

    def _resolve(self, key, query):
        now = time.time()
        with self.lock:
            info = self.map.get(key)
        appid = 0
        need_search = True
        if isinstance(info, dict):
            try:
                appid = int(info.get("appid") or 0)
            except Exception:
                appid = 0
            try:
                checked = float(info.get("ts") or 0)
            except Exception:
                checked = 0.0
            ttl = MAP_TTL if appid > 0 else NOT_FOUND_TTL
            need_search = (now - checked) > ttl
        if appid > 0 and not need_search:
            raw = self._load_or_download_cover(appid)
            if raw is not None:
                return raw
            need_search = True
        if need_search:
            appid, matched_name = self._search_appid(query)
            with self.lock:
                self.map[key] = {
                    "appid": int(appid or 0),
                    "name": matched_name or "",
                    "query": query,
                    "ts": now,
                }
            self._save_map()
        if appid <= 0:
            return None
        return self._load_or_download_cover(appid)

    def _search_appid(self, query):
        query = (query or "").strip()
        if not query:
            return 0, ""
        lang, cc = ("russian", "RU") if re.search(r"[а-яёА-ЯЁ]", query) else ("english", "US")
        items = self._search_request(query, lang, cc)
        if not items and lang != "english":
            items = self._search_request(query, "english", "US")
        if not items:
            return 0, ""
        appid = pick_best_appid(query, items)
        if not appid:
            return 0, ""
        best_name = ""
        best_score = -1.0
        for item in items:
            if not isinstance(item, dict) or item.get("type") not in (None, "app"):
                continue
            try:
                if int(item.get("id") or 0) != appid:
                    continue
            except Exception:
                continue
            name = item.get("name") or ""
            score = score_title(query, name)
            if score > best_score:
                best_score = score
                best_name = name
        return appid, best_name

    def _search_request(self, query, lang, cc):
        url = "https://store.steampowered.com/api/storesearch/?term={}&l={}&cc={}".format(
            urllib.parse.quote(query), lang, cc
        )
        data = self._http_json(url)
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data["items"]
        return []

    @staticmethod
    def _http_json(url, timeout=15):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024)
        return json.loads(raw.decode("utf-8-sig"))

    @staticmethod
    def _http_image(url, timeout=20):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content_type = (response.headers.get("Content-Type") or "").lower()
                if content_type and not content_type.startswith("image/"):
                    return None
                raw = response.read(MAX_IMAGE_BYTES + 1)
        except Exception:
            return None
        if not raw or len(raw) > MAX_IMAGE_BYTES:
            return None
        return raw

    def _load_or_download_cover(self, appid):
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        path = self.cache_dir / "{}.jpg".format(appid)
        try:
            if path.is_file():
                raw = path.read_bytes()
                if raw:
                    return raw
        except Exception:
            pass
        for template in COVER_URLS:
            raw = self._http_image(template.format(appid=appid))
            if raw:
                try:
                    path.write_bytes(raw)
                except Exception:
                    pass
                return raw
        return None
