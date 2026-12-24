# -*- coding: utf-8 -*-
"""Утилиты карточки игры: вес в гигабайтах, скриншоты и системные требования."""

import html
import json
import re

_SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(TB|ТБ|GB|ГБ|Gb|gb|G|MB|МБ|Mb|mb|M)\b", re.IGNORECASE)


def _fmt_gb(num):
    if num <= 0:
        return ""
    if num >= 100:
        text = "{:.0f}".format(num)
    elif num >= 10:
        text = "{:.1f}".format(num)
    else:
        text = "{:.2f}".format(num)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text + " GB"


def format_size_gb(value):
    """Приводит размер игры к гигабайтам: «70 GB», «1.5 GB»."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        num = float(value)
        if num <= 0:
            return ""
        if num >= 1024 ** 4:
            num /= 1024.0 ** 4
        elif num >= 1024 ** 3:
            num /= 1024.0 ** 3
        elif num >= 1024 ** 2:
            num /= 1024.0 ** 2
        else:
            num /= 1024.0 ** 3
        return _fmt_gb(num)
    text = str(value).replace("\u00a0", " ").strip()
    if not text:
        return ""
    match = _SIZE_RE.search(text)
    if not match:
        return text
    try:
        num = float(match.group(1).replace(",", "."))
    except Exception:
        return text
    unit = match.group(2).lower()
    if unit in ("tb", "тб"):
        num *= 1024.0
    elif unit in ("mb", "мб", "m"):
        num /= 1024.0
    return _fmt_gb(num)


def html_to_lines(value):
    """Превращает HTML/список/строку (требования Steam или JSON) в список строк."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        lines = []
        for part in value:
            lines.extend(html_to_lines(part))
        return lines
    if isinstance(value, dict):
        lines = []
        for key, val in value.items():
            parts = html_to_lines(val)
            if parts:
                lines.append("{}: {}".format(str(key).strip(), " ".join(parts)))
        return lines
    text = str(value or "")
    if not text.strip():
        return []
    text = re.sub(r"(?is)<\s*br\s*/?\s*>", "\n", text)
    text = re.sub(r"(?is)<\s*/\s*(?:li|p|div|tr|ul|ol)\s*>", "\n", text)
    text = re.sub(r"(?is)<\s*li[^>]*>", "\n", text)
    text = re.sub(r"(?is)<\s*/\s*strong\s*>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", "", text)
    text = html.unescape(text).replace("\u00a0", " ")
    header_re = re.compile(
        r"(?i)^(?:minimum|recommended|минимальн\w*|рекоменд\w*|системные требования|"
        r"минимальные требования|рекомендуемые требования)\s*:?$"
    )
    result = []
    for raw_line in re.split(r"[\r\n]+", text):
        line = raw_line.replace("•", " ").strip(" \t-–—•·")
        line = re.sub(r"\s+", " ", line).strip()
        if not line or header_re.match(line):
            continue
        if line not in result:
            result.append(line)
    return result


def normalize_requirements(raw):
    """Возвращает {'minimum': [строки], 'recommended': [строки]} из HTML/JSON/строки."""
    result = {"minimum": [], "recommended": []}
    if not raw:
        return result
    if isinstance(raw, str):
        match = re.search(r"(?i)(?:рекомендуем|recommended)", raw)
        if match and match.start() > 0:
            result["minimum"] = html_to_lines(raw[:match.start()])
            result["recommended"] = html_to_lines(raw[match.start():])
        else:
            result["minimum"] = html_to_lines(raw)
        return result
    if isinstance(raw, (list, tuple)):
        result["minimum"] = html_to_lines(raw)
        return result
    if isinstance(raw, dict):
        min_keys = ("minimum", "min", "минимальные", "минимум", "minimum_requirements")
        rec_keys = ("recommended", "rec", "рекомендуемые", "recommended_requirements")
        min_raw = None
        rec_raw = None
        for key in min_keys:
            if raw.get(key):
                min_raw = raw.get(key)
                break
        for key in rec_keys:
            if raw.get(key):
                rec_raw = raw.get(key)
                break
        if min_raw is None and rec_raw is None:
            result["minimum"] = html_to_lines(raw)
            return result
        result["minimum"] = html_to_lines(min_raw)
        result["recommended"] = html_to_lines(rec_raw)
        if result["minimum"] and not result["recommended"]:
            joined = "\n".join(result["minimum"])
            match = re.search(r"(?i)(?:рекомендуем|recommended)", joined)
            if match and match.start() > 0:
                result["minimum"] = html_to_lines(joined[:match.start()])
                result["recommended"] = html_to_lines(joined[match.start():])
        return result
    return result


def extract_storage_size(requirements):
    """Ищет объём игры в требованиях («Storage: 70 GB available space»)."""
    if not requirements:
        return ""
    if isinstance(requirements, dict):
        lines = list(requirements.get("minimum") or []) + list(requirements.get("recommended") or [])
    elif isinstance(requirements, str):
        lines = html_to_lines(requirements)
    else:
        lines = list(requirements)
    for line in lines:
        low = str(line).lower()
        if any(word in low for word in ("storage", "место на диске", "накопител", "диск", "жёстк", "жестк")):
            if _SIZE_RE.search(str(line)):
                found = format_size_gb(line)
                if found:
                    return found
    for line in lines:
        if re.search(r"(?i)\d+(?:[.,]\d+)?\s*(?:GB|TB|ГБ|ТБ)\b", str(line)):
            found = format_size_gb(line)
            if found:
                return found
    return ""


def normalize_screenshots(raw):
    """Приводит скриншоты из JSON/Steam к списку {'thumb': url, 'full': url}."""
    items = []
    if raw is None:
        return items
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return items
        if text.startswith("["):
            try:
                return normalize_screenshots(json.loads(text))
            except Exception:
                pass
        parts = [part.strip() for part in re.split(r"[\r\n,;]+", text) if part.strip()]
        for part in parts:
            items.append({"thumb": part, "full": part})
        return items
    if isinstance(raw, dict):
        raw = [raw]
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, str):
                url = item.strip()
                if url:
                    items.append({"thumb": url, "full": url})
            elif isinstance(item, dict):
                full = ""
                thumb = ""
                for key in ("path_full", "full", "url", "src", "image", "link", "original"):
                    value = item.get(key)
                    if isinstance(value, str) and value.strip():
                        full = value.strip()
                        break
                for key in ("path_thumbnail", "thumb", "thumbnail", "preview", "small"):
                    value = item.get(key)
                    if isinstance(value, str) and value.strip():
                        thumb = value.strip()
                        break
                if not full:
                    full = thumb
                if not thumb:
                    thumb = full
                if full:
                    items.append({"thumb": thumb, "full": full})
    seen = set()
    unique = []
    for item in items:
        if item["full"] in seen:
            continue
        seen.add(item["full"])
        unique.append(item)
    return unique


_REQ_PRIORITY = (
    re.compile(r"(?i)(?:\bos\b|операционн|windows)"),
    re.compile(r"(?i)(?:\bprocessor\b|процессор|\bcpu\b)"),
    re.compile(r"(?i)(?:\bmemory\b|оперативная память|\bозу\b|\bram\b)"),
    re.compile(r"(?i)(?:\bgraphics\b|видеокарта|\bgpu\b)"),
    re.compile(r"(?i)(?:storage|место на диске|накопител|жёстк|жестк|\bдиск)"),
    re.compile(r"(?i)directx"),
)


def _req_priority(line):
    text = str(line)
    for index, pattern in enumerate(_REQ_PRIORITY):
        if pattern.search(text):
            return index
    return None


def requirements_preview(requirements, key="minimum", limit=6, line_limit=115):
    """Компактный список ключевых строк требований для показа в карточке игры."""
    raw_lines = []
    for line in (requirements or {}).get(key) or []:
        text = str(line).strip()
        if not text:
            continue
        low = text.lower()
        if low.startswith((
            "64-разрядн", "64-bit", "requires a 64", "требуется 64",
            "дополнительно", "additional notes", "примечани",
        )):
            continue
        raw_lines.append(text)
    prioritized = []
    seen = set()
    for index in range(len(_REQ_PRIORITY)):
        for line in raw_lines:
            if line in seen:
                continue
            if _req_priority(line) == index:
                prioritized.append(line)
                seen.add(line)
    for line in raw_lines:
        if len(prioritized) >= limit:
            break
        if line not in seen:
            prioritized.append(line)
            seen.add(line)
    result = []
    for line in prioritized[:limit]:
        text = line
        if len(text) > line_limit:
            text = text[:line_limit - 1].rstrip() + "…"
        result.append(text)
    return result
