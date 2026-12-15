"""Хранение настроек, библиотеки игр и списка загрузок (JSON в папке данных)."""

import datetime
import json
import os
import shutil
import uuid
from pathlib import Path


def default_data_dir():
    """Папка данных приложения: %APPDATA%\\SunshineLauncher или ~/.sunshine_launcher."""
    env_dir = os.environ.get("SUNSHINE_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "SunshineLauncher"
    return Path.home() / ".sunshine_launcher"


def default_settings():
    """Настройки по умолчанию."""
    return {
        "download_dir": str(Path.home() / "Downloads" / "SunshineGames"),
        "auto_add_downloads": True,
        "external_fallback": True,
        "geometry": "1120x680",
    }


def _now():
    return datetime.datetime.now().replace(microsecond=0).isoformat(sep=" ")


def _read_json(path, default):
    if not path.is_file():
        return default
    try:
        with open(str(path), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        # Повреждённый файл не удаляем — сохраняем копию для ручного восстановления.
        try:
            backup = path.with_name(path.name + ".broken")
            shutil.copyfile(str(path), str(backup))
        except Exception:
            pass
        return default


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(str(tmp), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(str(tmp), str(path))


GAME_FIELDS = ("title", "exe", "args", "workdir", "cover", "description", "source", "last_played")
DOWNLOAD_FIELDS = (
    "name", "source", "kind", "save_path", "status", "mode", "torrent_path",
    "auto_add", "error", "progress", "total_bytes", "done_bytes",
    "download_rate", "upload_rate", "peers", "game_id",
)


class LauncherStore:
    """Простое JSON-хранилище состояния лаунчера."""

    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.covers_dir = self.data_dir / "covers"
        self.torrents_dir = self.data_dir / "torrents"
        self.sources_cache_dir = self.data_dir / "sources_cache"
        for folder in (self.data_dir, self.covers_dir, self.torrents_dir, self.sources_cache_dir):
            folder.mkdir(parents=True, exist_ok=True)

        self._settings_path = self.data_dir / "settings.json"
        self._library_path = self.data_dir / "library.json"
        self._downloads_path = self.data_dir / "downloads.json"
        self._sources_path = self.data_dir / "sources.json"

        self.settings = default_settings()
        self.library = []
        self.downloads = []
        self.sources = []
        self.load()

    # ------------------------------------------------------------------ load/save
    def load(self):
        raw_settings = _read_json(self._settings_path, {})
        self.settings = default_settings()
        if isinstance(raw_settings, dict):
            for key in list(self.settings.keys()):
                if key in raw_settings:
                    self.settings[key] = raw_settings[key]
            for key, value in raw_settings.items():
                if key not in self.settings:
                    self.settings[key] = value

        raw_library = _read_json(self._library_path, [])
        self.library = [g for g in raw_library if isinstance(g, dict) and g.get("id")] if isinstance(raw_library, list) else []

        raw_downloads = _read_json(self._downloads_path, [])
        self.downloads = [t for t in raw_downloads if isinstance(t, dict) and t.get("id")] if isinstance(raw_downloads, list) else []

        raw_sources = _read_json(self._sources_path, [])
        self.sources = []
        if isinstance(raw_sources, list):
            for source in raw_sources:
                if not isinstance(source, dict) or not source.get("id") or not source.get("url"):
                    continue
                if source.get("status") == "loading":
                    # Приложение было закрыто во время обновления — сбрасываем зависший статус.
                    source["status"] = "never" if not source.get("count") else "ok"
                    source["error"] = ""
                self.sources.append(source)

    def save_settings(self, updates=None):
        if updates:
            self.settings.update(updates)
        _write_json(self._settings_path, self.settings)

    def save_library(self):
        _write_json(self._library_path, self.library)

    def save_downloads(self):
        _write_json(self._downloads_path, self.downloads)

    def save_sources(self):
        _write_json(self._sources_path, self.sources)

    # ------------------------------------------------------------------ JSON-источники
    def get_source(self, source_id):
        for source in self.sources:
            if source["id"] == source_id:
                return source
        return None

    def add_source(self, name, url, kind="url", source_id=None):
        url = (url or "").strip()
        if not url:
            raise ValueError("Укажите ссылку или путь к JSON-источнику")
        source_id = source_id or uuid.uuid4().hex
        source = {
            "id": source_id,
            "name": (name or "").strip() or "JSON-источник",
            "url": url,
            "kind": kind if kind in ("url", "file") else "url",
            "status": "never",
            "error": "",
            "count": 0,
            "skipped": 0,
            "added_at": _now(),
            "updated_at": "",
        }
        self.sources.append(source)
        self.save_sources()
        return source

    def update_source(self, source_id, persist=True, **fields):
        source = self.get_source(source_id)
        if source is None:
            return None
        allowed = ("name", "url", "kind", "status", "error", "count", "skipped", "added_at", "updated_at")
        changed = False
        for key, value in fields.items():
            if key in allowed:
                source[key] = value
                changed = True
        if changed and persist:
            self.save_sources()
        return source

    def delete_source(self, source_id):
        source = self.get_source(source_id)
        if source is None:
            return False
        self.sources = [s for s in self.sources if s["id"] != source_id]
        self.save_sources()
        self.remove_source_cache(source_id)
        return True

    def source_cache_path(self, source_id):
        return self.sources_cache_dir / (str(source_id) + ".json")

    def save_source_items(self, source_id, items):
        _write_json(self.source_cache_path(source_id), {"items": list(items or [])})

    def load_source_items(self, source_id):
        path = self.source_cache_path(source_id)
        if not path.is_file():
            return []
        try:
            with open(str(path), "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            return []
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return [item for item in data["items"] if isinstance(item, dict)]
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []

    def remove_source_cache(self, source_id):
        path = self.source_cache_path(source_id)
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            pass

    # ------------------------------------------------------------------ library
    def get_game(self, game_id):
        for game in self.library:
            if game["id"] == game_id:
                return game
        return None

    def add_game(self, title, exe, args="", workdir="", description="", source="manual", cover_source=None):
        title = (title or "").strip()
        if not title:
            raise ValueError("Укажите название игры")
        exe = (exe or "").strip()
        if not exe:
            raise ValueError("Укажите путь к исполняемому файлу")
        exe = os.path.abspath(exe)
        workdir = os.path.abspath(workdir) if (workdir or "").strip() else ""

        game_id = uuid.uuid4().hex
        cover_file = ""
        if cover_source:
            try:
                cover_file = self._copy_cover(cover_source, game_id)
            except OSError as exc:
                raise ValueError("Не удалось скопировать обложку: {}".format(exc))

        game = {
            "id": game_id,
            "title": title,
            "exe": exe,
            "args": (args or "").strip(),
            "workdir": workdir,
            "cover": cover_file,
            "description": (description or "").strip(),
            "source": source or "manual",
            "added_at": _now(),
            "last_played": "",
        }
        self.library.append(game)
        self.save_library()
        return game

    def update_game(self, game_id, data, cover_source=None, remove_cover=False):
        game = self.get_game(game_id)
        if game is None:
            raise KeyError("Игра не найдена")
        data = data or {}
        for key in ("title", "exe", "args", "workdir", "description"):
            if key not in data:
                continue
            value = data[key]
            if key == "title":
                value = (value or "").strip()
                if not value:
                    raise ValueError("Укажите название игры")
            elif key in ("exe", "workdir"):
                value = (value or "").strip()
                if value:
                    value = os.path.abspath(value)
                elif key == "exe":
                    raise ValueError("Укажите путь к исполняемому файлу")
            elif key == "args":
                value = (value or "").strip()
            elif key == "description":
                value = (value or "").strip()
            game[key] = value

        if cover_source:
            try:
                game["cover"] = self._copy_cover(cover_source, game_id)
            except OSError as exc:
                raise ValueError("Не удалось скопировать обложку: {}".format(exc))
        elif remove_cover:
            self._remove_covers(game_id)
            game["cover"] = ""

        self.save_library()
        return game

    def delete_game(self, game_id):
        game = self.get_game(game_id)
        if game is None:
            return False
        self.library = [g for g in self.library if g["id"] != game_id]
        self._remove_covers(game_id)
        self.save_library()

        # Отвязываем задачи загрузок от удалённой игры, чтобы её можно было импортировать снова.
        changed = False
        for task in self.downloads:
            if task.get("game_id") == game_id:
                task["game_id"] = None
                changed = True
        if changed:
            self.save_downloads()
        return True

    def touch_game(self, game_id):
        game = self.get_game(game_id)
        if game is not None:
            game["last_played"] = _now()
            self.save_library()
        return game

    def cover_path(self, game):
        """Полный путь к файлу обложки или пустая строка."""
        name = game.get("cover") if isinstance(game, dict) else ""
        if not name:
            return ""
        path = self.covers_dir / name
        return str(path) if path.is_file() else ""

    def _copy_cover(self, source_path, game_id):
        source = Path(source_path)
        if not source.is_file():
            raise OSError("Файл обложки не найден: {}".format(source))
        ext = source.suffix.lower() or ".png"
        dest = self.covers_dir / (game_id + ext)
        # Сначала копируем во временный файл: старая обложка не пострадает при ошибке,
        # а выбор уже сохранённой обложки не удалит исходник до копирования.
        tmp = self.covers_dir / ("__tmp_" + uuid.uuid4().hex + ext)
        try:
            shutil.copyfile(str(source), str(tmp))
            self._remove_covers(game_id)
            os.replace(str(tmp), str(dest))
        except Exception:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            raise
        return dest.name

    def _remove_covers(self, game_id):
        try:
            for old in self.covers_dir.glob(game_id + ".*"):
                try:
                    old.unlink()
                except OSError:
                    pass
        except OSError:
            pass

    # ------------------------------------------------------------------ downloads
    def get_download(self, task_id):
        for task in self.downloads:
            if task["id"] == task_id:
                return task
        return None

    def add_download(self, name, source, kind, save_path, status="downloading", mode="engine",
                     torrent_path="", auto_add=True, error="", task_id=None):
        task_id = task_id or uuid.uuid4().hex
        task = {
            "id": task_id,
            "name": (name or "Торрент-загрузка").strip() or "Торрент-загрузка",
            "source": source,
            "kind": kind,
            "save_path": os.path.abspath(save_path),
            "status": status,
            "mode": mode,
            "torrent_path": torrent_path or "",
            "auto_add": bool(auto_add),
            "error": error or "",
            "progress": 0.0,
            "total_bytes": 0,
            "done_bytes": 0,
            "download_rate": 0,
            "upload_rate": 0,
            "peers": 0,
            "game_id": None,
            "added_at": _now(),
        }
        self.downloads.append(task)
        self.save_downloads()
        return task

    def update_download(self, task_id, persist=True, **fields):
        task = self.get_download(task_id)
        if task is None:
            return None
        changed = False
        for key, value in fields.items():
            if key in DOWNLOAD_FIELDS:
                task[key] = value
                changed = True
        if changed and persist:
            self.save_downloads()
        return task

    def delete_download(self, task_id):
        task = self.get_download(task_id)
        if task is None:
            return False
        self.downloads = [t for t in self.downloads if t["id"] != task_id]
        self.save_downloads()
        self.remove_torrent_cache(task_id)
        return True

    def remove_torrent_cache(self, task_id):
        path = self.torrents_dir / (task_id + ".torrent")
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            pass
