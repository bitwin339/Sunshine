"""Работа с торрент-ссылками: разбор magnet/.torrent, libtorrent, внешний клиент."""

import importlib.util
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path


class SourceError(Exception):
    """Ошибка ссылки или торрент-файла."""


# --------------------------------------------------------------------- ссылки

def detect_kind(source):
    """Определяет тип источника: magnet / url / torrent / None."""
    source = (source or "").strip()
    if not source:
        return None
    low = source.lower()
    if low.startswith("magnet:"):
        return "magnet"
    if low.startswith("http://") or low.startswith("https://"):
        return "url"
    try:
        if low.endswith(".torrent") and os.path.isfile(source):
            return "torrent"
    except (OSError, ValueError):
        pass
    return None


def magnet_display_name(uri):
    """Достаёт отображаемое имя (dn) из magnet-ссылки."""
    try:
        parsed = urllib.parse.urlparse(uri)
        params = urllib.parse.parse_qs(parsed.query)
        for key in ("dn", "name"):
            values = params.get(key)
            if values:
                value = values[0].strip()
                if value:
                    return value
    except Exception:
        pass
    return "Торрент-загрузка"


def display_name_for_source(source, kind=None):
    """Придумывает название задачи по ссылке или файлу."""
    source = (source or "").strip()
    kind = kind or detect_kind(source)
    if kind == "magnet":
        return magnet_display_name(source)
    if kind == "torrent":
        base = os.path.splitext(os.path.basename(source.replace("\\", "/")))[0]
        return base or "Торрент-загрузка"
    if kind == "url":
        try:
            path = urllib.parse.urlparse(source).path
            base = os.path.basename(urllib.parse.unquote(path))
            if base.lower().endswith(".torrent"):
                base = base[:-8]
            base = base.strip()
            if base:
                return base
        except Exception:
            pass
        return "Торрент-загрузка"
    return "Торрент-загрузка"


def download_torrent_file(url, dest_path, timeout=20):
    """Скачивает .torrent по http(s) и сохраняет в dest_path."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 SunshineLauncher/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(10 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        try:
            exc.close()
        except Exception:
            pass
        raise SourceError("Не удалось скачать .torrent по ссылке: HTTP {}".format(exc.code))
    except Exception as exc:
        raise SourceError("Не удалось скачать .torrent по ссылке: {}".format(exc))

    if not data:
        raise SourceError("По ссылке получен пустой ответ")
    if len(data) > 10 * 1024 * 1024:
        raise SourceError("Файл .torrent слишком большой (больше 10 МБ)")
    if data[:1] != b"d":
        raise SourceError("По ссылке не найден .torrent (сервер вернул не bencode-файл)")

    dest = Path(dest_path)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    except OSError as exc:
        raise SourceError("Не удалось сохранить .torrent: {}".format(exc))
    return str(dest)


def open_external(source, kind, cache_dir, task_id):
    """Передаёт ссылку внешнему торрент-клиенту через ассоциации Windows."""
    kind = kind or detect_kind(source)
    if kind is None:
        raise SourceError("Неподдерживаемая ссылка")

    target = source
    if kind == "url":
        dest = Path(cache_dir) / (str(task_id) + ".torrent")
        target = download_torrent_file(source, str(dest))
    elif kind == "torrent":
        target = os.path.abspath(source)
        if not os.path.isfile(target):
            raise SourceError("Файл .torrent не найден: {}".format(target))

    try:
        if hasattr(os, "startfile"):
            os.startfile(target)
        else:
            webbrowser.open(target)
    except Exception as exc:
        raise SourceError("Не удалось открыть торрент-клиент: {}".format(exc))
    return target


# --------------------------------------------------------------------- форматирование

def human_size(num):
    """Размер в человекочитаемом виде (русские единицы, десятичная запятая)."""
    try:
        num = float(num or 0)
    except (TypeError, ValueError):
        num = 0.0
    if num < 0:
        num = 0.0
    if num < 1024:
        return "{} Б".format(int(num))
    units = ["КБ", "МБ", "ГБ", "ТБ"]
    value = num / 1024.0
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024.0
        index += 1
    if value >= 100:
        text = "{:.0f}".format(value)
    elif value >= 10:
        text = "{:.1f}".format(value)
    else:
        text = "{:.2f}".format(value)
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "{} {}".format(text.replace(".", ","), units[index])


def human_rate(bytes_per_sec):
    """Скорость передачи."""
    try:
        if not bytes_per_sec or float(bytes_per_sec) <= 0:
            return "0 Б/с"
    except (TypeError, ValueError):
        return "0 Б/с"
    return human_size(bytes_per_sec) + "/с"


# --------------------------------------------------------------------- поиск игры в папке

BAD_EXE_PARTS = (
    "unins", "uninstall", "setup", "installer", "redist", "vcredist",
    "dxsetup", "directx", "dotnet", "crashhandler", "crashreport",
    "activation", "easyanticheat", "battleye", "benchmark", "updater",
)

BAD_DIR_PARTS = (
    "_commonredist", "redist", "directx", "vcredist", "dotnet",
    "installers", "__installer", "support",
)


def _is_bad_exe_name(name):
    low = name.casefold()
    return any(part in low for part in BAD_EXE_PARTS)


def _is_bad_dir_name(name):
    low = name.casefold()
    return any(part in low for part in BAD_DIR_PARTS)


def find_executables(folder):
    """Ищет .exe/.com в папке (рекурсивно), отбрасывая установщики и служебные файлы.

    Возвращает список путей, отсортированный по убыванию размера файла.
    """
    if not folder or not os.path.isdir(folder):
        return []
    results = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not _is_bad_dir_name(d)]
        for filename in files:
            low = filename.casefold()
            if not (low.endswith(".exe") or low.endswith(".com")):
                continue
            if _is_bad_exe_name(filename):
                continue
            full = os.path.join(root, filename)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if size < 16 * 1024:
                continue
            results.append((size, full))
    results.sort(key=lambda item: (-item[0], item[1].casefold()))
    return [path for _size, path in results]


def find_game_executable(folder):
    """Самый вероятный исполняемый файл игры в папке или None."""
    found = find_executables(folder)
    return found[0] if found else None


# --------------------------------------------------------------------- libtorrent

def is_torrent_finished(progress, total_wanted):
    """Чистая функция для тестов и определения завершения загрузки."""
    try:
        progress = float(progress)
        total_wanted = int(total_wanted)
    except (TypeError, ValueError):
        return False
    return total_wanted > 0 and progress >= 1.0 - 1e-6


def _prepare_libtorrent_dll_dir():
    """Готовит DLL-зависимости libtorrent на Windows.

    Колёса libtorrent для cp38 иногда импортируют libcrypto-1_1-x64.dll /
    libssl-1_1-x64.dll, тогда как в Python 3.8 они называются без -x64.
    Копируем их под нужными именами и добавляем каталоги в DLL search path.
    """
    handles = []
    if os.name != "nt":
        return handles
    try:
        spec = importlib.util.find_spec("libtorrent")
    except Exception:
        return handles
    if spec is None:
        return handles

    locations = list(getattr(spec, "submodule_search_locations", None) or [])
    pkg_dir = locations[0] if locations else ""
    search_dirs = []
    if pkg_dir and os.path.isdir(pkg_dir):
        search_dirs.append(pkg_dir)

    dlls_dir = os.path.join(sys.prefix, "DLLs")
    fallback_dir = None
    for target_name, source_name in (
        ("libcrypto-1_1-x64.dll", "libcrypto-1_1.dll"),
        ("libssl-1_1-x64.dll", "libssl-1_1.dll"),
    ):
        source = os.path.join(dlls_dir, source_name)
        if not os.path.isfile(source):
            continue
        if pkg_dir and os.path.isfile(os.path.join(pkg_dir, target_name)):
            continue
        copied = False
        if pkg_dir:
            try:
                shutil.copyfile(source, os.path.join(pkg_dir, target_name))
                copied = True
            except Exception:
                copied = False
        if not copied:
            if fallback_dir is None:
                base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
                fallback_dir = os.path.join(base, "SunshineLauncher", "dlls")
                try:
                    os.makedirs(fallback_dir, exist_ok=True)
                except Exception:
                    fallback_dir = ""
            if fallback_dir:
                try:
                    dest = os.path.join(fallback_dir, target_name)
                    if not os.path.isfile(dest) or os.path.getsize(dest) != os.path.getsize(source):
                        shutil.copyfile(source, dest)
                    if fallback_dir not in search_dirs:
                        search_dirs.append(fallback_dir)
                except Exception:
                    pass

    if hasattr(os, "add_dll_directory"):
        for directory in search_dirs:
            try:
                handles.append(os.add_dll_directory(directory))
            except Exception:
                pass
    return handles


class TorrentEngine:
    """Обёртка над python-libtorrent. Если библиотеки нет — available == False."""

    def __init__(self):
        self.lt = None
        self.session = None
        self.error = ""
        self.version = ""
        self._handles = {}
        self._dll_handles = []
        try:
            self._dll_handles = _prepare_libtorrent_dll_dir()
            import libtorrent as lt  # type: ignore
            self.lt = lt
            self.version = str(getattr(lt, "__version__", "") or "")
            # Сессию создаём лениво — при первой реальной загрузке.
            # Так Windows Firewall не спрашивает разрешение при каждом запуске лаунчера.
        except Exception as exc:
            self.lt = None
            self.session = None
            self.error = str(exc) or exc.__class__.__name__
            for handle in self._dll_handles:
                try:
                    handle.close()
                except Exception:
                    pass
            self._dll_handles = []

    @property
    def available(self):
        return self.lt is not None

    def _ensure_session(self):
        if self.session is not None:
            return self.session
        if self.lt is None:
            raise RuntimeError("libtorrent не установлен")
        try:
            session = self.lt.session()
        except Exception as exc:
            raise RuntimeError("Не удалось создать торрент-сессию: {}".format(exc))
        self.session = session
        try:
            self._configure_session()
        except Exception:
            pass
        return session

    def _configure_session(self):
        lt = self.lt
        session = self.session
        try:
            session.apply_settings({
                "listen_interfaces": "0.0.0.0:6881",
                "enable_dht": True,
                "enable_lsd": True,
                "enable_upnp": True,
                "enable_natpmp": True,
                "user_agent": "SunshineLauncher/1.0",
            })
        except Exception:
            # libtorrent 1.x и некоторые сборки 2.x не знают части настроек.
            for key, value in (("enable_dht", True), ("enable_lsd", True),
                               ("enable_upnp", True), ("enable_natpmp", True)):
                try:
                    session.apply_settings({key: value})
                except Exception:
                    pass
        for method in ("start_dht", "start_lsd", "start_upnp", "start_natpmp"):
            try:
                getattr(session, method)()
            except Exception:
                pass
        try:
            session.listen_on(6881, 6891)
        except Exception:
            pass

    def has(self, task_id):
        return task_id in self._handles

    def add(self, task):
        """Добавляет magnet или .torrent в сессию. Возвращает handle."""
        if not self.available:
            raise RuntimeError("libtorrent не установлен")
        self._ensure_session()
        task_id = task["id"]
        if task_id in self._handles:
            return self._handles[task_id]

        save_path = task["save_path"]
        os.makedirs(save_path, exist_ok=True)
        kind = task.get("kind")

        if kind == "magnet":
            uri = task["source"]
            params = {"save_path": save_path}
            if hasattr(self.lt, "add_magnet_uri"):
                handle = self.lt.add_magnet_uri(self.session, uri, params)
            else:
                params["url"] = uri
                handle = self.session.add_torrent(params)
        elif kind in ("torrent", "url"):
            torrent_path = task.get("torrent_path") or task.get("source")
            if not torrent_path or not os.path.isfile(torrent_path):
                raise RuntimeError("Файл .torrent не найден")
            info = self.lt.torrent_info(torrent_path)
            params = {"ti": info, "save_path": save_path}
            try:
                handle = self.session.add_torrent(params)
            except TypeError:
                handle = self.session.add_torrent(info, save_path)
        else:
            raise RuntimeError("Неподдерживаемый тип торрент-источника")

        self._handles[task_id] = handle
        if task.get("status") == "paused":
            try:
                handle.pause()
            except Exception:
                pass
        return handle

    def poll(self):
        """Снимок состояния всех активных загрузок: {task_id: dict}."""
        result = {}
        if not self.available or self.session is None:
            return result
        for task_id, handle in list(self._handles.items()):
            try:
                st = handle.status()
                progress = float(getattr(st, "progress", 0.0) or 0.0)
                total = int(getattr(st, "total_wanted", 0) or 0)
                done = int(getattr(st, "total_done", 0) or 0)
                finished = is_torrent_finished(progress, total)
                for attr in ("is_seeding", "is_finished"):
                    try:
                        if bool(getattr(st, attr)):
                            finished = True
                    except Exception:
                        pass

                error = ""
                errc = getattr(st, "errc", None)
                if errc is not None:
                    try:
                        value = errc.value() if hasattr(errc, "value") else 0
                        if value:
                            message = errc.message() if hasattr(errc, "message") else str(errc)
                            error = str(message or errc)
                    except Exception:
                        error = str(errc)
                if not error:
                    legacy_error = getattr(st, "error", "")
                    if legacy_error:
                        error = str(legacy_error)

                name = str(getattr(st, "name", "") or "").strip()
                result[task_id] = {
                    "progress": max(0.0, min(1.0, progress)),
                    "total_bytes": total,
                    "done_bytes": done,
                    "download_rate": int(getattr(st, "download_rate", 0) or 0),
                    "upload_rate": int(getattr(st, "upload_rate", 0) or 0),
                    "peers": int(getattr(st, "num_peers", 0) or 0),
                    "finished": finished,
                    "error": error,
                    "name": name,
                }
            except Exception as exc:
                result[task_id] = {
                    "progress": 0.0, "total_bytes": 0, "done_bytes": 0,
                    "download_rate": 0, "upload_rate": 0, "peers": 0,
                    "finished": False, "error": str(exc), "name": "",
                }
        return result

    def pause(self, task_id):
        handle = self._handles.get(task_id)
        if handle is None:
            raise RuntimeError("Загрузка не активна")
        handle.pause()

    def resume(self, task_id):
        handle = self._handles.get(task_id)
        if handle is None:
            raise RuntimeError("Загрузка не активна")
        handle.resume()

    def remove(self, task_id, delete_files=False):
        handle = self._handles.pop(task_id, None)
        if handle is None:
            return
        if self.session is None:
            return
        flag = 0
        if delete_files:
            try:
                flag = self.lt.options_t.delete_files
            except Exception:
                flag = 1
        try:
            self.session.remove_torrent(handle, flag)
        except TypeError:
            self.session.remove_torrent(handle)
        except Exception:
            pass


# Регулярное выражение для проверки сохранённой геометрии окна.
GEOMETRY_RE = re.compile(r"^\d{2,5}x\d{2,5}([+-]\d{1,5}[+-]\d{1,5})?$")
