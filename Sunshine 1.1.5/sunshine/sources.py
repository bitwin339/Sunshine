# -*- coding: utf-8 -*-
"""JSON-источники загрузок в формате Hydra Launcher (download sources).

Ожидаемый формат (как у Hydra Launcher):

    {
      "name": "Название источника",
      "downloads": [
        {
          "title": "Название игры",
          "uris": ["magnet:?xt=urn:btih:..."],
          "uploadDate": "2026-01-01T00:00:00.000Z",
          "fileSize": "1.50 GB"
        }
      ]
    }

Дополнительно поддерживаются массив записей в корне и поля-синонимы
(items/games, urls/links, name/title и т.п.).
"""

import datetime
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from .game_info import normalize_requirements, normalize_screenshots


MAX_FEED_BYTES = 64 * 1024 * 1024  # 64 МБ — с запасом для больших фидов


class SourceFetchError(Exception):
    """Не удалось получить JSON-источник."""


class CloudflareBlockedError(SourceFetchError):
    """Сайт закрыт Cloudflare-проверкой и не отдаёт JSON программе."""


class SourceFormatError(Exception):
    """JSON получен, но его формат не подходит."""


def _cloudflare_message(code=None):
    text = "Сайт защищён Cloudflare и не отдаёт JSON напрямую"
    if code:
        text += " (HTTP {})".format(code)
    return (
        text + ". Откройте ссылку в браузере, скопируйте JSON (Ctrl+A, Ctrl+C) "
        "и вставьте в строку «Ссылка» — или сохраните файл .json и укажите путь к нему."
    )


def now_text():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def is_http_url(value):
    low = (value or "").strip().lower()
    return low.startswith("http://") or low.startswith("https://")


def derive_source_name(location, kind):
    """Придумывает имя источника по URL или пути к файлу."""
    location = (location or "").strip()
    if not location:
        return "JSON-источник"
    try:
        if kind == "url" or is_http_url(location):
            parsed = urllib.parse.urlparse(location)
            base = os.path.basename(urllib.parse.unquote(parsed.path)) or parsed.netloc
        else:
            base = os.path.basename(location.replace("\\", "/"))
    except Exception:
        base = os.path.basename(location.replace("\\", "/"))
    if base.lower().endswith(".json"):
        base = base[:-5]
    base = base.strip()
    return base or "JSON-источник"


def fetch_source_bytes(location, kind=None, timeout=30):
    """Читает JSON-источник из локального файла или по http(s)."""
    location = (location or "").strip()
    if not location:
        raise SourceFetchError("Не указан путь или URL источника")
    kind = kind or ("url" if is_http_url(location) else "file")

    if kind == "file" or not is_http_url(location):
        path = os.path.abspath(os.path.expanduser(location))
        if not os.path.isfile(path):
            raise SourceFetchError("Файл источника не найден: {}".format(path))
        try:
            if os.path.getsize(path) > MAX_FEED_BYTES:
                raise SourceFetchError("JSON-файл слишком большой (больше 64 МБ)")
            with open(path, "rb") as fh:
                return fh.read()
        except SourceFetchError:
            raise
        except OSError as exc:
            raise SourceFetchError("Не удалось прочитать файл: {}".format(exc))

    try:
        return _fetch_http_bytes(location, timeout)
    except SourceFetchError as original_error:
        # Для hydralinks.cloud (закрыт Cloudflare) пробуем публичное зеркало фида на GitHub.
        mirrors = backup_mirrors(location)
        for mirror in mirrors:
            try:
                data = _fetch_http_bytes(mirror, max(10, min(timeout, 25)))
                return data
            except Exception:
                continue
        raise original_error


def backup_mirrors(location):
    """Публичные зеркала: hydralinks.cloud/sources/<name>.json и raw.githubusercontent → jsDelivr."""
    try:
        parsed = urllib.parse.urlparse((location or "").strip())
    except Exception:
        return []
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    if host in ("hydralinks.cloud", "www.hydralinks.cloud") and path.startswith("/sources/"):
        name = path[len("/sources/"):].strip("/")
        if not name or "/" in name or not re.match(r"^[A-Za-z0-9._-]+\.json$", name):
            return []
        return [
            "https://raw.githubusercontent.com/voip1337/hydralinks-backup/main/" + name,
            "https://cdn.jsdelivr.net/gh/voip1337/hydralinks-backup@main/" + name,
        ]
    if host == "raw.githubusercontent.com":
        parts = [part for part in path.strip("/").split("/") if part]
        if len(parts) >= 4:
            owner, repo, branch, rest = parts[0], parts[1], parts[2], "/".join(parts[3:])
            low_owner, low_repo = owner.lower(), repo.lower()
            if low_owner == "kekitu" and low_repo == "rutracker-hydra-links":
                # Исходный репозиторий RuTracker удалён/недоступен — берём живые зеркала.
                return [
                    "https://raw.githubusercontent.com/chaosbird52/rutracker-hydra/main/all_categories.json",
                    "https://cdn.jsdelivr.net/gh/chaosbird52/rutracker-hydra@main/all_categories.json",
                    "https://raw.githubusercontent.com/jjERKE/hydra-rutracker/main/hydra-rutracker.json",
                ]
            if low_owner == "chaosbird52" and low_repo == "rutracker-hydra":
                return [
                    "https://cdn.jsdelivr.net/gh/chaosbird52/rutracker-hydra@main/" + (rest or "all_categories.json"),
                    "https://raw.githubusercontent.com/jjERKE/hydra-rutracker/main/hydra-rutracker.json",
                ]
            return ["https://cdn.jsdelivr.net/gh/{}/{}@{}/{}".format(owner, repo, branch, rest)]
    return []


def _fetch_http_bytes(location, timeout):
    request = urllib.request.Request(
        location,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_FEED_BYTES + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        headers = {}
        try:
            headers = {str(k).lower(): str(v).lower() for k, v in (exc.headers or {}).items()}
        except Exception:
            pass
        body = b""
        try:
            body = exc.read(20000)
        except Exception:
            pass
        try:
            exc.close()
        except Exception:
            pass
        body_low = body.lower()
        cf_challenge = (
            headers.get("cf-mitigated") == "challenge"
            or b"just a moment" in body_low
            or b"challenges.cloudflare.com" in body_low
            or (code == 403 and headers.get("server") == "cloudflare")
        )
        if code in (403, 429, 503) and cf_challenge:
            raise CloudflareBlockedError(_cloudflare_message(code))
        raise SourceFetchError("Сервер вернул HTTP {}".format(code))
    except Exception as exc:
        if isinstance(exc, SourceFetchError):
            raise
        raise SourceFetchError("Не удалось загрузить JSON: {}".format(exc))

    if not data.strip():
        raise SourceFetchError("Сервер вернул пустой ответ")
    if len(data) > MAX_FEED_BYTES:
        raise SourceFetchError("JSON-файл слишком большой (больше 64 МБ)")
    head_low = data[:20000].lower()
    if b"challenges.cloudflare.com" in head_low or b"<title>just a moment" in head_low:
        raise CloudflareBlockedError(_cloudflare_message())
    return data


def decode_json_bytes(raw):
    """Декодирует JSON: UTF-8 с BOM / без BOM, запасной вариант — cp1251."""
    if isinstance(raw, str):
        text = raw.lstrip("\ufeff").strip()
        try:
            return json.loads(text)
        except Exception as exc:
            raise SourceFormatError("Некорректный JSON: {}".format(exc))

    last_error = None
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        try:
            return json.loads(text)
        except Exception as exc:
            last_error = exc
            continue
    raise SourceFormatError("Не удалось разобрать JSON: {}".format(last_error))


def _first_str(obj, keys):
    for key in keys:
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _add_uri(value, out):
    if isinstance(value, str):
        value = value.strip()
        if value:
            out.append(value)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _add_uri(item, out)
    elif isinstance(value, dict):
        for key in ("uri", "url", "magnet", "link", "href", "src", "download"):
            if key in value:
                _add_uri(value[key], out)


def extract_uris(entry):
    """Достаёт все ссылки из записи (uris, url, magnet, links, ...)."""
    if not isinstance(entry, dict):
        return []
    found = []
    for key in ("uris", "urls", "links", "sources", "downloads", "download", "magnet", "torrent", "url", "uri", "link"):
        if key in entry:
            _add_uri(entry[key], found)
    unique = []
    seen = set()
    for uri in found:
        if uri not in seen:
            seen.add(uri)
            unique.append(uri)
    return unique


def _normalize_entry(entry):
    if not isinstance(entry, dict):
        return None
    title = _first_str(entry, ("title", "name", "название", "game", "gameTitle", "game_title"))
    if not title:
        return None
    uris = extract_uris(entry)
    if not uris:
        return None

    upload_date = entry.get("uploadDate", entry.get("upload_date", entry.get("date", "")))
    if isinstance(upload_date, (int, float)):
        try:
            stamp = float(upload_date)
            if stamp > 1e12:  # миллисекунды
                stamp /= 1000.0
            upload_date = datetime.datetime.utcfromtimestamp(stamp).strftime("%Y-%m-%d")
        except Exception:
            upload_date = str(upload_date)
    elif not isinstance(upload_date, str):
        upload_date = ""
    upload_date = upload_date.strip()

    file_size = entry.get("fileSize", entry.get("file_size", entry.get("size", "")))
    if isinstance(file_size, (int, float)) and not isinstance(file_size, bool):
        try:
            value = float(file_size)
            if value >= 1024 ** 3:
                file_size = "{:.2f} GB".format(value / (1024 ** 3))
            elif value >= 1024 ** 2:
                file_size = "{:.1f} MB".format(value / (1024 ** 2))
            elif value >= 1024:
                file_size = "{:.1f} KB".format(value / 1024.0)
            else:
                file_size = "{} B".format(int(value))
        except Exception:
            file_size = str(file_size)
    elif not isinstance(file_size, str):
        file_size = ""
    file_size = file_size.strip()

    item = {
        "title": title,
        "uris": uris,
        "upload_date": upload_date,
        "file_size": file_size,
    }
    description = entry.get("description", entry.get("desc", entry.get("summary", entry.get("описание", ""))))
    if isinstance(description, str) and description.strip():
        item["description"] = description.strip()
    # Необязательные картинки/иконки из JSON-источника (URL или локальный путь).
    for out_key, keys in (
        ("cover", (
            "cover", "coverUrl", "cover_url", "image", "imageUrl", "image_url",
            "poster", "posterUrl", "poster_url", "banner", "bannerUrl", "picture",
            "pictureUrl", "обложка", "картинка",
        )),
        ("icon", ("icon", "iconUrl", "icon_url", "logo", "logoUrl", "logo_url", "иконка")),
    ):
        try:
            value = _first_str(entry, keys)
        except Exception:
            value = ""
        if value:
            item[out_key] = value
    # Необязательные скриншоты геймплея и системные требования из JSON-источника.
    shots_raw = None
    for key in ("screenshots", "screens", "gallery", "screenshotUrls", "screenshotsUrl", "скриншоты"):
        try:
            value = entry.get(key)
        except Exception:
            value = None
        if value:
            shots_raw = value
            break
    shots = normalize_screenshots(shots_raw)
    if shots:
        item["screenshots"] = shots
    req_raw = None
    for key in ("requirements", "systemRequirements", "system_requirements", "sysreq", "системные_требования"):
        try:
            value = entry.get(key)
        except Exception:
            value = None
        if value:
            req_raw = value
            break
    requirements = normalize_requirements(req_raw)
    if requirements["minimum"] or requirements["recommended"]:
        item["requirements"] = requirements
    return item


def parse_feed(data, fallback_name="JSON-источник"):
    """Разбирает уже декодированный JSON в {'name', 'items', 'skipped'}."""
    name = fallback_name or "JSON-источник"
    if isinstance(data, list):
        raw_items = data
    elif isinstance(data, dict):
        name = _first_str(data, ("name", "title", "название", "source", "feed")) or name
        raw_items = None
        for key in ("downloads", "items", "games", "entries", "library", "results"):
            value = data.get(key)
            if isinstance(value, list):
                raw_items = value
                break
        if raw_items is None:
            # Одиночная запись вместо списка.
            if extract_uris(data) and _first_str(data, ("title", "name", "название")):
                raw_items = [data]
                name = _first_str(data, ("title", "name", "название")) or name
            else:
                raise SourceFormatError(
                    "В JSON не найден список записей. Ожидается поле \"downloads\" (формат Hydra Launcher) или массив игр."
                )
    else:
        raise SourceFormatError("Корень JSON должен быть объектом или массивом")

    items = []
    skipped = 0
    for entry in raw_items:
        normalized = _normalize_entry(entry)
        if normalized is None:
            skipped += 1
            continue
        items.append(normalized)

    if raw_items and not items:
        raise SourceFormatError(
            "В JSON не найдено ни одной корректной записи: нужны поля title (название) и uris/url/magnet (ссылки)"
        )

    return {
        "name": (name or fallback_name or "JSON-источник").strip() or "JSON-источник",
        "items": items,
        "skipped": skipped,
    }


def parse_source_bytes(source, raw, fallback_name=None):
    """Декодирует и разбирает сырые байты источника."""
    data = decode_json_bytes(raw)
    fallback = fallback_name or source.get("name") or derive_source_name(source.get("url", ""), source.get("kind"))
    return parse_feed(data, fallback)


def load_source_feed(location, kind=None, display_name=None, timeout=30):
    """Полный цикл: получить JSON по URL/из файла и разобрать его."""
    kind = kind or ("url" if is_http_url(location) else "file")
    raw = fetch_source_bytes(location, kind, timeout=timeout)
    fallback = display_name or derive_source_name(location, kind)
    return parse_source_bytes({"url": location, "kind": kind}, raw, fallback_name=fallback)


def classify_uri(uri):
    """Тип ссылки: magnet / torrent / http / file / other."""
    uri = (uri or "").strip()
    low = uri.lower()
    if low.startswith("magnet:"):
        return "magnet"
    if low.startswith("http://") or low.startswith("https://"):
        try:
            path = urllib.parse.urlparse(uri).path.lower()
        except Exception:
            path = ""
        if path.endswith(".torrent"):
            return "torrent"
        return "http"
    if low.endswith(".torrent") and os.path.isfile(uri):
        return "file"
    return "other"


def is_torrent_uri(uri):
    return classify_uri(uri) in ("magnet", "torrent", "file")


def looks_like_source_feed(uri):
    """Похожа ли ссылка на JSON-фид источника, а не на игру/торрент."""
    uri = (uri or "").strip()
    if not uri:
        return False
    low = uri.lower()
    if low.startswith("magnet:"):
        return False
    if low.startswith("http://") or low.startswith("https://"):
        try:
            parsed = urllib.parse.urlparse(uri)
        except Exception:
            return False
        path = (parsed.path or "").lower()
        host = (parsed.hostname or "").lower()
        if path.endswith(".json"):
            return True
        if host in ("hydralinks.cloud", "www.hydralinks.cloud") and path.startswith("/sources/"):
            return True
        if host == "cdn.jsdelivr.net" and "/hydralinks-backup@" in path:
            return True
        return False
    if low.endswith(".json"):
        try:
            return os.path.isfile(os.path.expanduser(uri))
        except Exception:
            return False
    return False


# --------------------------------------------------------------------- быстрая вставка ссылок

HYDRA_SCHEMES = ("hydra://", "hydralauncher://", "sunshine://")


def classify_link(link):
    """Тип ссылки для строки быстрой вставки: magnet / torrent / json / http / other."""
    link = (link or "").strip()
    low = link.lower()
    if low.startswith("magnet:"):
        return "magnet"
    if low.startswith("http://") or low.startswith("https://"):
        try:
            path = urllib.parse.urlparse(link).path.lower()
        except Exception:
            path = ""
        if path.endswith(".json"):
            return "json"
        if path.endswith(".torrent"):
            return "torrent"
        return "http"
    candidate = os.path.abspath(os.path.expanduser(link))
    if os.path.isfile(candidate):
        clow = candidate.lower()
        if clow.endswith(".torrent"):
            return "torrent"
        if clow.endswith(".json"):
            return "json"
    return "other"


def _find_plain_link(text):
    text = (text or "").strip().strip("\"'")
    if not text:
        return None, None
    match = re.search(r"magnet:\?[^\s\"'<>]+", text, re.I)
    if match:
        return match.group(0).rstrip(").,;"), "magnet"
    urls = re.findall(r"https?://[^\s\"'<>]+", text)
    if urls:
        link = urls[0].rstrip(").,;]")
        return link, classify_link(link)
    candidate = os.path.abspath(os.path.expanduser(text))
    if os.path.isfile(candidate):
        kind = classify_link(candidate)
        if kind in ("torrent", "json"):
            return candidate, kind
    return None, None


def extract_link(text):
    """Достаёт ссылку из текста, включая deep links Hydra Launcher.

    Поддерживаются:
      - magnet:?xt=...
      - http(s)://.../file.torrent и http(s)://.../source.json
      - hydralauncher://install-source?urls=<URL> (ссылка Hydra на JSON-источник)
      - hydra:// / hydralauncher:// / sunshine:// с параметрами url/urls/magnet/...
      - локальные пути к .torrent / .json
    Возвращает (ссылка, тип) или (None, None).
    """
    text = (text or "").strip().strip("\"'")
    if not text:
        return None, None

    low = text.lower()
    if low.startswith(HYDRA_SCHEMES):
        try:
            parsed = urllib.parse.urlparse(text)
            host = (parsed.hostname or "").lower()
            params = urllib.parse.parse_qs(parsed.query)
            keys = ("urls", "magnet", "url", "uri", "link", "source", "source_url", "download")
            for key in keys:
                for value in params.get(key, []):
                    found, found_kind = _find_plain_link(value)
                    if found:
                        # hydralauncher://install-source?urls=... — это всегда JSON-источник,
                        # даже если URL не заканчивается на .json.
                        if host == "install-source" and found_kind != "magnet":
                            found_kind = "json"
                        return found, found_kind
            for candidate_text in (urllib.parse.unquote(parsed.query), urllib.parse.unquote(text)):
                found, found_kind = _find_plain_link(candidate_text)
                if found:
                    if host == "install-source" and found_kind != "magnet":
                        found_kind = "json"
                    return found, found_kind
        except Exception:
            pass

    link, kind = _find_plain_link(text)
    if link:
        return link, kind
    return None, None
