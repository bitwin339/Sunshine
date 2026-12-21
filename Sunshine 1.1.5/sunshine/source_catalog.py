"""Встроенный каталог публичных источников Hydra Launcher (как Explore Sources).

Источники подключаются по каноническим адресам hydralinks.cloud/sources/<name>.json;
при блокировке Cloudflare лаунчер автоматически берёт публичное зеркало
voip1337/hydralinks-backup (raw.githubusercontent.com и jsDelivr).
"""

import re
import urllib.parse

HYDRALINKS_BASE = "https://hydralinks.cloud/sources/"
BACKUP_RAW = "https://raw.githubusercontent.com/voip1337/hydralinks-backup/main/"
RUTRACKER_URL = "https://raw.githubusercontent.com/chaosbird52/rutracker-hydra/main/all_categories.json"
RUTRACKER_FALLBACK = "https://raw.githubusercontent.com/jjERKE/hydra-rutracker/main/hydra-rutracker.json"

CATALOG = [
    {
        "id": "rutracker",
        "name": "RuTracker",
        "file": "all_categories.json",
        "url": RUTRACKER_URL,
        "mirror": RUTRACKER_FALLBACK,
        "description": "Игры и раздачи RuTracker (Hydra-совместимый фид, зеркало сообщества).",
    },
    {
        "id": "fitgirl",
        "name": "FitGirl",
        "file": "fitgirl.json",
        "description": "Repacks от FitGirl — популярные игры в максимально сжатом виде.",
    },
    {
        "id": "dodi",
        "name": "DODI Repacks",
        "file": "dodi.json",
        "description": "Repacks от DODI — свежие релизы и большие сборники.",
    },
    {
        "id": "xatab",
        "name": "Xatab (ByXatab)",
        "file": "xatab.json",
        "description": "Repacks от Xatab — русская локализация и удобная установка.",
    },
    {
        "id": "onlinefix",
        "name": "Online-Fix",
        "file": "onlinefix.json",
        "description": "Онлайн-фиксы и совместная игра для популярных проектов.",
    },
    {
        "id": "steamrip",
        "name": "SteamRip",
        "file": "steamrip.json",
        "description": "Предзагрузочные версии игр из Steam.",
    },
    {
        "id": "gog",
        "name": "GOG",
        "file": "gog.json",
        "description": "Игры из магазина GOG без DRM.",
    },
    {
        "id": "kaoskrew",
        "name": "KaOsKrew",
        "file": "kaoskrew.json",
        "description": "Repacks от KaOsKrew.",
    },
    {
        "id": "repack-games",
        "name": "Repack-Games",
        "file": "repack-games.json",
        "description": "Сборник repack-версий Repack-Games.",
    },
    {
        "id": "atop-games",
        "name": "Atop Games",
        "file": "atop-games.json",
        "description": "Игры от Atop Games.",
    },
    {
        "id": "empress",
        "name": "Empress",
        "file": "empress.json",
        "description": "Релизы Empress.",
    },
    {
        "id": "tinyrepacks",
        "name": "TinyRepacks",
        "file": "tinyrepacks.json",
        "description": "Компактные repacks от TinyRepacks.",
    },
]


def catalog_source_url(entry):
    """Канонический адрес источника в каталоге."""
    if entry.get("url"):
        return str(entry["url"])
    return HYDRALINKS_BASE + str(entry.get("file") or "")


def catalog_mirror_url(entry):
    """Публичное зеркало фида (используется при блокировке Cloudflare или 404)."""
    if entry.get("mirror"):
        return str(entry["mirror"])
    return BACKUP_RAW + str(entry.get("file") or "")


def canonical_source_url(url):
    """Приводит URL hydralinks.cloud и его зеркал к одному каноническому виду."""
    url = (url or "").strip()
    if not url:
        return url
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return url
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    name = None
    if host == "raw.githubusercontent.com":
        segs = [seg for seg in path.strip("/").split("/") if seg]
        if len(segs) >= 2:
            owner_repo = (segs[0].lower(), segs[1].lower())
            # Старый адрес RuTracker (KekitU) и его живые зеркала считаем одним источником.
            if owner_repo in (
                ("kekitu", "rutracker-hydra-links"),
                ("chaosbird52", "rutracker-hydra"),
                ("jjerke", "hydra-rutracker"),
            ):
                return RUTRACKER_URL
    if host in ("hydralinks.cloud", "www.hydralinks.cloud") and path.startswith("/sources/"):
        name = path[len("/sources/"):].strip("/")
    elif host == "raw.githubusercontent.com" and path.startswith("/voip1337/hydralinks-backup/"):
        parts = [part for part in path.strip("/").split("/") if part]
        if len(parts) >= 4:
            name = parts[-1]
    elif host == "cdn.jsdelivr.net" and path.startswith("/gh/voip1337/hydralinks-backup@"):
        name = path.rsplit("/", 1)[-1]
    if name and re.match(r"^[A-Za-z0-9._-]+\.json$", name):
        return HYDRALINKS_BASE + name
    return url


def catalog_entry_for_url(url):
    """Запись каталога по URL источника (включая зеркала) или None."""
    canon = canonical_source_url(url)
    if not canon:
        return None
    for entry in CATALOG:
        if canonical_source_url(catalog_source_url(entry)) == canon:
            return entry
    return None


def catalog_installed_ids(sources):
    """Множество id записей каталога, уже подключённых в Sources."""
    installed = set()
    canon_urls = set()
    for source in sources or []:
        try:
            canon_urls.add(canonical_source_url(source.get("url", "")))
        except Exception:
            continue
    for entry in CATALOG:
        if canonical_source_url(catalog_source_url(entry)) in canon_urls:
            installed.add(entry["id"])
    return installed
