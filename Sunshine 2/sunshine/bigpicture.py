"""Режим Big Picture: полноэкранный ТВ-интерфейс в стиле Hydra Launcher.

Главная: большой hero-баннер выбранной игры (обложка с размытием, описание, кнопки)
и горизонтальные карусели «Популярное в библиотеке» и «Из подключённых Sources».
Библиотека: сетка крупных обложек. Поддерживаются карточка игры и список ссылок
источника в виде оверлеев, навигация клавиатурой и геймпадом Xbox (XInput).

Клавиатура: стрелки / WASD — выбор, Enter / Пробел — играть (или открыть ссылки),
I — подробнее, F — в избранное, Tab — Главная / Библиотека, Esc / F11 — выход.
Геймпад: стик / D-pad — выбор, A — играть, X — подробнее, Y — избранное,
Start — сменить экран, B — назад, Back — выход из Big Picture.
"""

import ctypes
import io
import math
import os
import re
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from ctypes import wintypes

from .sources import classify_uri, is_torrent_uri, looks_like_source_feed
from .storage import format_playtime
from .theme import C, font

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageTk

    HAS_PIL = True
except Exception:
    Image = None
    ImageDraw = None
    ImageEnhance = None
    ImageFilter = None
    ImageFont = None
    ImageOps = None
    ImageTk = None
    HAS_PIL = False


# --------------------------------------------------------------------- вспомогательные функции

def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def round_rect_points(x1, y1, x2, y2, r):
    """Точки для сглаженного скруглённого прямоугольника на Canvas."""
    r = max(1.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def initials_for_title(title):
    words = [
        w for w in re.split(r"[\s\-_:.!\u2014\u2013]+", (title or "").strip())
        if w and any(ch.isalnum() for ch in w)
    ]
    if not words:
        return "?"
    capitalized = [w for w in words if w[0].isupper() or w[0].isdigit()]
    chosen = capitalized or words
    if len(chosen) == 1:
        return chosen[0][:2].upper()
    return (chosen[0][0] + chosen[1][0]).upper()


def normalize_title(title):
    return " ".join((title or "").casefold().split())


def plural_sources(count):
    count = abs(int(count or 0))
    if count % 10 == 1 and count % 100 != 11:
        word = "источник"
    elif 2 <= count % 10 <= 4 and not (12 <= count % 100 <= 14):
        word = "источника"
    else:
        word = "источников"
    return "{} {}".format(count, word)


def shorten_text(text, limit=80):
    text = str(text or "")
    if len(text) <= limit:
        return text
    left = max(4, limit // 2 - 2)
    right = max(4, limit - left - 1)
    return text[:left] + "…" + text[-right:]


def _measure_factory(font_spec):
    """Возвращает функцию измерения текста; без Tk-окна — приблизительную оценку."""
    try:
        return tkfont.Font(font=font_spec).measure
    except Exception:
        size = 10
        if isinstance(font_spec, (tuple, list)) and len(font_spec) > 1:
            try:
                size = int(font_spec[1])
            except Exception:
                size = 10
        return lambda text: int(len(text) * size * 0.62)


def wrap_text(text, font_spec, max_width, max_lines=2):
    """Разбивает текст на строки по ширине; лишнее обрезает с многоточием."""
    text = " ".join((text or "").split())
    if not text:
        return []
    measure = _measure_factory(font_spec)
    max_width = max(20, int(max_width))
    lines = []
    current = ""
    words = text.split(" ")
    index = 0
    while index < len(words):
        word = words[index]
        trial = word if not current else current + " " + word
        if measure(trial) <= max_width:
            current = trial
            index += 1
        elif current:
            lines.append(current)
            current = ""
        else:
            cut = word
            while len(cut) > 1 and measure(cut) > max_width:
                cut = cut[:-1]
            lines.append(cut)
            rest = word[len(cut):]
            if rest:
                words[index] = rest
            else:
                index += 1
    if current:
        lines.append(current)
    if len(lines) <= max_lines:
        return lines
    result = lines[:max_lines]
    last = result[-1]
    while len(last) > 1 and measure(last + "…") > max_width:
        last = last[:-1]
    result[-1] = last.rstrip() + "…"
    return result


def navigate_index(index, cols, count, action):
    """Новый индекс плитки при нажатии направления. Чистая функция для тестов."""
    if count <= 0:
        return 0
    index = int(clamp(index, 0, count - 1))
    cols = max(1, int(cols))
    if action == "left":
        return max(0, index - 1)
    if action == "right":
        return min(count - 1, index + 1)
    if action == "up":
        target = index - cols
        return target if target >= 0 else index
    if action == "down":
        target = index + cols
        return target if target < count else index
    if action == "home":
        return 0
    if action == "end":
        return count - 1
    return index


# --------------------------------------------------------------------- раскладка

def compute_home_layout(width, height, scale=1.0):
    """Раскладка главного экрана Big Picture: рельс, hero-баннер и карусели."""
    width = max(640, int(width or 640))
    height = max(480, int(height or 480))
    s = clamp(float(scale or 1.0), 0.85, 1.9)
    rail_w = int(round(78 * s))
    top_h = int(round(54 * s))
    footer_h = int(round(44 * s))
    margin = int(round(28 * s))
    content_x = rail_w
    content_w = width - rail_w
    hero_x = content_x + margin
    hero_y = top_h + int(round(6 * s))
    hero_w = max(200, content_w - margin * 2)
    hero_h = int(round(clamp(height * 0.40, 230 * s, height * 0.50)))
    rows_y = hero_y + hero_h + int(round(12 * s))
    row_head_h = int(round(40 * s))
    poster_w = int(round(168 * s))
    poster_h = int(round(poster_w * 1.48))
    poster_gap = int(round(20 * s))
    card_text_h = int(round(60 * s))
    row_gap = int(round(18 * s))
    row_h = row_head_h + poster_h + card_text_h + row_gap
    row_visible_w = max(120, content_w - margin * 2)
    view_top = top_h
    view_bottom = height - footer_h
    return {
        "scale": s,
        "width": width,
        "height": height,
        "rail_w": rail_w,
        "top_h": top_h,
        "footer_h": footer_h,
        "margin": margin,
        "content_x": content_x,
        "content_w": content_w,
        "content_right": width - margin,
        "hero_x": hero_x,
        "hero_y": hero_y,
        "hero_w": hero_w,
        "hero_h": hero_h,
        "rows_y": rows_y,
        "row_head_h": row_head_h,
        "poster_w": poster_w,
        "poster_h": poster_h,
        "poster_gap": poster_gap,
        "card_text_h": card_text_h,
        "row_gap": row_gap,
        "row_h": row_h,
        "row_visible_w": row_visible_w,
        "view_top": view_top,
        "view_bottom": view_bottom,
    }


def compute_downloads_layout(width, height, scale=1.0, rail_w=0, top_h=54, footer_h=44):
    """Раскладка экрана «Загрузки» в Big Picture."""
    width = max(640, int(width or 640))
    height = max(480, int(height or 480))
    s = clamp(float(scale or 1.0), 0.85, 1.9)
    margin = int(round(28 * s))
    content_x = int(rail_w) + margin
    content_w = max(200, width - int(rail_w) - margin * 2)
    pad_top = int(round(8 * s))
    card_h = int(round(84 * s))
    gap = int(round(10 * s))
    row_h = card_h + gap
    view_h = max(100, height - int(top_h) - int(footer_h))
    return {
        "scale": s, "width": width, "height": height, "rail_w": int(rail_w),
        "top_h": int(top_h), "footer_h": int(footer_h), "margin": margin,
        "content_x": content_x, "content_w": content_w, "pad_top": pad_top,
        "card_h": card_h, "gap": gap, "row_h": row_h, "view_h": view_h,
    }


def format_bytes(value):
    try:
        number = float(value or 0)
    except Exception:
        return "0 Б"
    if number <= 0:
        return "0 Б"
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if number < 1024 or unit == "ТБ":
            if unit == "Б":
                return "{} Б".format(int(number))
            return "{:.1f} {}".format(number, unit)
        number /= 1024.0
    return "{:.1f} ТБ".format(number)


def compute_grid(width, height, scale=1.0, header_h=None, hero_h=None, footer_h=None, left=0):
    """Размеры и раскладка сетки плиток (используется экраном «Библиотека» и тестами)."""
    width = max(640, int(width or 640))
    height = max(480, int(height or 480))
    s = clamp(float(scale or 1.0), 0.85, 1.9)
    margin_x = int(round(52 * s))
    gap_x = int(round(24 * s))
    gap_y = int(round(28 * s))
    if header_h is None:
        header_h = int(round(66 * s))
    if hero_h is None:
        hero_h = int(round(112 * s))
    if footer_h is None:
        footer_h = int(round(50 * s))
    cols = max(2, int(round(width / (285.0 * s))))
    inner_w = width - margin_x * 2
    tile_w = int((inner_w - gap_x * (cols - 1)) // cols)
    tile_w = max(160, min(tile_w, int(round(430 * s))))
    total_w = cols * tile_w + gap_x * (cols - 1)
    start_x = int(left) + max(margin_x, (width - total_w) // 2)
    cover_h = int(round(tile_w * 4.0 / 3.0))
    title_h = int(round(54 * s))
    pad_top = int(round(14 * s))
    row_h = cover_h + title_h + gap_y
    grid_top = int(header_h) + int(hero_h)
    grid_view_h = max(100, height - grid_top - int(footer_h))
    return {
        "scale": s,
        "width": width,
        "height": height,
        "margin_x": margin_x,
        "gap_x": gap_x,
        "gap_y": gap_y,
        "header_h": int(header_h),
        "hero_h": int(hero_h),
        "footer_h": int(footer_h),
        "cols": cols,
        "tile_w": tile_w,
        "cover_h": cover_h,
        "title_h": title_h,
        "pad_top": pad_top,
        "row_h": row_h,
        "start_x": start_x,
        "grid_top": grid_top,
        "grid_view_h": grid_view_h,
    }


def max_scroll_for(metrics, count):
    """Максимальная вертикальная прокрутка сетки: последний ряд — к верху."""
    if count <= 0:
        return 0
    cols = max(1, metrics["cols"])
    rows = (count + cols - 1) // cols
    if rows <= 1:
        return 0
    return max(0, int(metrics["pad_top"] + (rows - 1) * metrics["row_h"]))


def scroll_target_for_index(scroll, index, metrics, count):
    """Куда прокрутить сетку, чтобы выбранный ряд встал по верху области плиток."""
    if count <= 0:
        return 0.0
    limit = max_scroll_for(metrics, count)
    cols = max(1, metrics["cols"])
    row = int(clamp(index, 0, count - 1)) // cols
    if row <= 0:
        return 0.0
    pad = round(8 * metrics["scale"])
    target = metrics["pad_top"] + row * metrics["row_h"] - pad
    return float(clamp(int(round(target)), 0, limit))


def max_row_scroll(layout, count):
    if count <= 0:
        return 0
    total_w = count * layout["poster_w"] + (count - 1) * layout["poster_gap"]
    return max(0, int(total_w - layout["row_visible_w"] + round(10 * layout["scale"])))


def row_scroll_target_for_index(scroll, index, layout, count):
    """Горизонтальная прокрутка карусели, чтобы выбранный постер был виден."""
    scroll = float(scroll or 0.0)
    if count <= 0:
        return 0.0
    limit = max_row_scroll(layout, count)
    index = int(clamp(index, 0, count - 1))
    pad = round(6 * layout["scale"])
    left = index * (layout["poster_w"] + layout["poster_gap"])
    right = left + layout["poster_w"]
    view = layout["row_visible_w"]
    target = scroll
    if left - pad < scroll:
        target = left - pad
    elif right + pad > scroll + view:
        target = right + pad - view
    return float(clamp(int(round(target)), 0, limit))


def max_page_scroll(layout, row_count):
    if row_count <= 0:
        return 0
    total_h = layout["rows_y"] + row_count * layout["row_h"]
    pad = round(12 * layout["scale"])
    return max(0, int(total_h - (layout["height"] - layout["footer_h"]) + pad))


def page_scroll_target_for_row(row_index, layout, row_count):
    """Вертикальная прокрутка главного экрана, чтобы активный ряд был виден целиком."""
    if row_count <= 0 or row_index <= 0:
        return 0.0
    limit = max_page_scroll(layout, row_count)
    row_bottom = layout["rows_y"] + row_index * layout["row_h"] + layout["row_head_h"] \
        + layout["poster_h"] + layout["card_text_h"]
    pad = round(14 * layout["scale"])
    target = row_bottom - (layout["height"] - layout["footer_h"] - pad)
    return float(clamp(int(round(target)), 0, limit))


# --------------------------------------------------------------------- обложки и hero-баннеры

_PALETTES = [
    ((44, 62, 130), (18, 24, 48), (255, 200, 87)),
    ((18, 138, 110), (12, 36, 44), (255, 210, 100)),
    ((128, 40, 120), (32, 16, 54), (96, 204, 255)),
    ((122, 78, 36), (38, 24, 22), (255, 190, 90)),
    ((26, 108, 152), (16, 28, 56), (61, 220, 151)),
    ((86, 128, 42), (20, 36, 22), (190, 240, 120)),
    ((150, 52, 52), (40, 18, 24), (255, 160, 140)),
    ((52, 86, 150), (18, 24, 46), (120, 210, 255)),
]


def _palette_for(title):
    text = (title or "?").strip()
    value = 0
    for i, ch in enumerate(text):
        value = (value * 31 + ord(ch) * (i + 7)) % 100003
    return _PALETTES[value % len(_PALETTES)]


def _pil_font(size, bold=True):
    if not HAS_PIL:
        return None
    size = max(8, int(size))
    names = ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]
    for name in names:
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        try:
            if os.path.isfile(path):
                return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def _vertical_gradient(size, c1, c2):
    w, h = size
    base = Image.new("RGB", (1, 256), c2)
    data = []
    for y in range(256):
        t = y / 255.0
        data.append((
            int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t),
        ))
    base.putdata(data)
    return base.resize((w, h))


def _rounded_photo(image, radius):
    width, height = image.size
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, width - 1, height - 1], radius=radius, fill=255)
    result = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    result.paste(image.convert("RGBA"), (0, 0), mask)
    return ImageTk.PhotoImage(result)


def build_cover_from_bytes(raw, width, height, radius):
    """Строит скруглённую обложку из байтов изображения (Pillow)."""
    if not HAS_PIL or not raw:
        return None
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGB")
        resample = getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", 1))
        image = ImageOps.fit(image, (max(16, int(width)), max(16, int(height))), method=resample, centering=(0.5, 0.45))
        if image.mode == "RGBA":
            base = Image.new("RGB", image.size, C.card_alt)
            base.paste(image, mask=image.split()[3])
            image = base
        return _rounded_photo(image, radius)
    except Exception:
        return None


def make_placeholder_cover(title, width, height, radius):
    """Сгенерированная обложка-заглушка с инициалами для игр без картинки."""
    return _build_placeholder_poster(title, width, height, radius)


def load_rounded_cover(path, width, height, radius):
    """Загружает локальную обложку и скругляет углы."""
    return _load_cover_rounded(path, width, height, radius)


def _load_cover_rounded(path, width, height, radius):
    """Загружает обложку, обрезает по размеру и скругляет углы (Pillow)."""
    width = max(16, int(width))
    height = max(16, int(height))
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
            return _rounded_photo(image, radius)
        except Exception:
            pass
    try:
        photo = tk.PhotoImage(file=path)
        w = max(1, photo.width())
        h = max(1, photo.height())
        factor = max(1, int(math.ceil(w / float(width))), int(math.ceil(h / float(height))))
        if factor > 1:
            photo = photo.subsample(factor)
        return photo
    except Exception:
        return None


def _build_placeholder_poster(title, width, height, radius):
    if not HAS_PIL:
        return None
    try:
        c1, c2, accent = _palette_for(title)
        img = _vertical_gradient((width, height), c1, c2).convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")
        draw.ellipse([width - int(width * 0.95), -int(height * 0.12), width + int(width * 0.28), int(height * 0.33)],
                     fill=accent + (70,))
        draw.ellipse([-int(width * 0.35), height - int(height * 0.34), int(width * 0.5), height + int(height * 0.1)],
                     fill=accent + (50,))
        draw.polygon([(0, height - int(height * 0.22)), (width, height - int(height * 0.34)),
                      (width, height), (0, height)], fill=(0, 0, 0, 60))
        draw.rounded_rectangle([int(width * 0.045), int(height * 0.035), width - int(width * 0.045),
                                height - int(height * 0.035)],
                               radius=max(6, int(width * 0.06)), outline=(255, 255, 255, 42), width=max(1, width // 90))
        initials = initials_for_title(title)
        f_big = _pil_font(height * 0.27, True)
        draw.text((int(width * 0.1), int(height * 0.12)), initials, font=f_big, fill=(255, 255, 255, 235))
        f_small = _pil_font(max(10, height * 0.06), True)
        words = (title or "").split()
        lines = []
        current = ""
        for word in words:
            trial = word if not current else current + " " + word
            if len(trial) > 16 and current:
                lines.append(current)
                current = word
            else:
                current = trial
        if current:
            lines.append(current)
        y = height - int(height * 0.09) - len(lines[:3]) * int(height * 0.07)
        for line in lines[:3]:
            draw.text((int(width * 0.09), y), line, font=f_small, fill=(255, 255, 255, 240))
            y += int(height * 0.07)
        return _rounded_photo(img, radius)
    except Exception:
        return None


def _build_placeholder_hero(title, width, height, radius):
    if not HAS_PIL:
        return None
    try:
        c1, c2, accent = _palette_for(title)
        img = _vertical_gradient((width, height), c1, c2).convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")
        cx = int(width * 0.76)
        cy = int(height * 0.46)
        rr = int(height * 0.62)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=accent + (55,))
        draw.ellipse([cx - int(rr * 0.62), cy - int(rr * 0.62), cx + int(rr * 0.62), cy + int(rr * 0.62)],
                     fill=(0, 0, 0, 55))
        f_big = _pil_font(height * 0.42, True)
        initials = initials_for_title(title)
        draw.text((cx - int(width * 0.07), cy - int(height * 0.26)), initials, font=f_big,
                  fill=(255, 255, 255, 160))
        img = img.convert("RGB")
        img = img.filter(ImageFilter.GaussianBlur(max(2.0, height * 0.01)))
        img = ImageEnhance.Brightness(img).enhance(0.82)
        grad = Image.new("L", (256, 1))
        grad.putdata([int(205 - 175 * (x / 255.0)) for x in range(256)])
        mask = grad.resize((width, height))
        dark = Image.new("RGB", (width, height), (6, 9, 13))
        img = Image.composite(dark, img, mask)
        vgrad = Image.new("L", (1, 256))
        vgrad.putdata([int(110 * (y / 255.0)) for y in range(256)])
        img = Image.composite(dark, img, vgrad.resize((width, height)))
        return _rounded_photo(img, radius)
    except Exception:
        return None


def _hero_from_pil_image(image, width, height, radius):
    try:
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGB")
        if image.mode == "RGBA":
            base = Image.new("RGB", image.size, C.card_alt)
            base.paste(image, mask=image.split()[3])
            image = base
        width = max(16, int(width))
        height = max(16, int(height))
        resample = getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", 1))
        image = ImageOps.fit(image, (width, height), method=resample, centering=(0.5, 0.45))
        image = image.filter(ImageFilter.GaussianBlur(max(2.5, min(width, height) * 0.017)))
        image = ImageEnhance.Brightness(image).enhance(0.82)
        grad = Image.new("L", (256, 1))
        grad.putdata([int(222 - 182 * (x / 255.0)) for x in range(256)])
        dark = Image.new("RGB", (width, height), (6, 9, 13))
        image = Image.composite(dark, image, grad.resize((width, height)))
        vgrad = Image.new("L", (1, 256))
        vgrad.putdata([int(105 * (y / 255.0)) for y in range(256)])
        image = Image.composite(dark, image, vgrad.resize((width, height)))
        return _rounded_photo(image, radius)
    except Exception:
        return None


def _build_hero_image(path, width, height, radius):
    if not HAS_PIL:
        return None
    try:
        image = Image.open(path)
        image.load()
        return _hero_from_pil_image(image, width, height, radius)
    except Exception:
        return None


def build_hero_from_bytes(raw, width, height, radius):
    """Строит hero-баннер (размытие + затемнение) из байтов обложки."""
    if not HAS_PIL or not raw:
        return None
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
        return _hero_from_pil_image(image, width, height, radius)
    except Exception:
        return None


# --------------------------------------------------------------------- геймпад (XInput)

class _XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", wintypes.BYTE),
        ("bRightTrigger", wintypes.BYTE),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", wintypes.DWORD),
        ("Gamepad", _XINPUT_GAMEPAD),
    ]


class GamepadPoller:
    """Опрос геймпада через XInput с повтором направления при удержании стика."""

    DEADZONE = 0.55
    REPEAT_DELAY = 0.38
    REPEAT_RATE = 0.14

    def __init__(self):
        self.available = False
        self.connected = False
        self._get_state = None
        self._lib = None
        self._prev_buttons = 0
        self._prev_dir = None
        self._repeat_at = 0.0
        self._load()

    def _load(self):
        if os.name != "nt":
            return
        for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
            try:
                lib = ctypes.WinDLL(name)
                get_state = lib.XInputGetState
            except Exception:
                continue
            try:
                get_state.argtypes = [wintypes.DWORD, ctypes.POINTER(_XINPUT_STATE)]
                get_state.restype = wintypes.DWORD
            except Exception:
                pass
            self._lib = lib
            self._get_state = get_state
            self.available = True
            return

    def _read(self):
        """Возвращает (buttons, lx, ly) первого подключённого геймпада или None."""
        if self._get_state is None:
            return None
        for slot in range(4):
            state = _XINPUT_STATE()
            try:
                code = self._get_state(slot, ctypes.byref(state))
            except Exception:
                return None
            if code == 0:
                pad = state.Gamepad
                return (int(pad.wButtons), int(pad.sThumbLX), int(pad.sThumbLY))
        return None

    def poll_actions(self, now=None):
        """Действия: left/right/up/down/launch/details/favorite/toggle/back/exit."""
        if now is None:
            now = time.monotonic()
        data = self._read()
        if data is None:
            self.connected = False
            self._prev_buttons = 0
            self._prev_dir = None
            return []
        self.connected = True
        buttons, lx, ly = data
        prev = self._prev_buttons
        actions = []
        if (buttons & 0x1000) and not (prev & 0x1000):   # A
            actions.append("launch")
        if (buttons & 0x2000) and not (prev & 0x2000):   # B
            actions.append("back")
        if (buttons & 0x4000) and not (prev & 0x4000):   # X
            actions.append("details")
        if (buttons & 0x8000) and not (prev & 0x8000):   # Y
            actions.append("favorite")
        if (buttons & 0x0010) and not (prev & 0x0010):   # Start
            actions.append("toggle")
        if (buttons & 0x0020) and not (prev & 0x0020):   # Back
            actions.append("exit")

        direction = None
        if buttons & 0x0001:
            direction = "up"
        elif buttons & 0x0002:
            direction = "down"
        elif buttons & 0x0004:
            direction = "left"
        elif buttons & 0x0008:
            direction = "right"
        else:
            dz = self.DEADZONE * 32767.0
            dx = lx if abs(lx) >= dz else 0
            dy = ly if abs(ly) >= dz else 0
            if dx or dy:
                if abs(dx) >= abs(dy):
                    direction = "right" if dx > 0 else "left"
                else:
                    direction = "up" if dy > 0 else "down"

        if direction != self._prev_dir:
            if direction is not None:
                actions.append(direction)
                self._repeat_at = now + self.REPEAT_DELAY
        elif direction is not None and now >= self._repeat_at:
            actions.append(direction)
            self._repeat_at = now + self.REPEAT_RATE

        self._prev_dir = direction
        self._prev_buttons = buttons
        return actions


# --------------------------------------------------------------------- окно Big Picture

class BigPictureWindow(tk.Toplevel):
    """Полноэкранный ТВ-режим в стиле Hydra Launcher."""

    MAX_ROW_ITEMS = 80

    def __init__(self, parent, app, brand_title="SUNSHINE", brand_subtitle="BIG PICTURE", on_close=None):
        super().__init__(parent)
        self.app = app
        self._brand_title = brand_title
        self._brand_subtitle = brand_subtitle
        self._on_close_cb = on_close

        self._closed = False
        self._view = "home"
        self._games = []
        self._source_items = []
        self._lib_sig = None
        self._source_sig = None

        self._home_rows = []
        self._home_row_index = 0
        self._home_sel = {"lib": 0, "src": 0}
        self._page_scroll = 0.0
        self._page_target = 0.0
        self._row_scroll = {"lib": 0.0, "src": 0.0}
        self._row_target = {"lib": 0.0, "src": 0.0}
        self._lib_index = 0
        self._lib_scroll = 0.0
        self._lib_target = 0.0
        self._overlay = None

        self._photo_cache = {}
        self._hero_cache = {}
        self._wrap_cache = {}
        self._hover_map = {}
        self._hero_bg_photo = None

        self._home_metrics = None
        self._lib_metrics = None
        self._dl_metrics = None
        self._metrics = None
        self._canvas_w = 1
        self._canvas_h = 1
        self._scroll_job = None
        self._pulse_job = None
        self._pulse_on = False
        self._pad_job = None
        self._clock_job = None
        self._refresh_job = None
        self._cursor_job = None
        self._toast_job = None
        self._toast_text = ""
        self._toast_until = 0.0
        self._hover_tag = None
        self._cursor_hidden = False
        self._last_activity = time.monotonic()
        self._pad = GamepadPoller()
        self._clock_text = time.strftime("%H:%M")
        self._steam = None
        self._steam_raw = {}
        self._steam_pending = set()
        try:
            from .cover_service import SteamCoverService
            self._steam = SteamCoverService(self, self.app.store.data_dir)
        except Exception:
            self._steam = None
        self._downloads = []
        self._downloads_sig = None
        self._dl_index = 0
        self._dl_scroll = 0.0
        self._dl_target = 0.0
        self.view_placeholder = None

        self.title("{} — Big Picture".format(brand_title))
        self.configure(bg=C.bg)
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.attributes("-fullscreen", True)
        except Exception:
            try:
                self.state("zoomed")
            except Exception:
                pass

        self.canvas = tk.Canvas(self, bg=C.bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Motion>", self._on_motion)
        self.bind("<KeyPress>", self._on_key)

        self._apply_data(force=True)
        try:
            parent.withdraw()
        except Exception:
            pass
        self.deiconify()
        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except Exception:
            pass
        self.after(30, self._ready)
        self.canvas.focus_set()

    # ------------------------------------------------------------------ жизненный цикл
    def _ready(self):
        if self._closed:
            return
        try:
            self.focus_force()
            self.canvas.focus_set()
        except Exception:
            pass
        self._on_configure()
        self._schedule_pulse()
        self._schedule_clock()
        self._schedule_refresh()
        self._schedule_cursor()
        self._schedule_gamepad()

    def close(self):
        if self._closed:
            return
        self._closed = True
        for attr in ("_scroll_job", "_pulse_job", "_pad_job", "_clock_job", "_refresh_job",
                     "_cursor_job", "_toast_job"):
            job = getattr(self, attr, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        if self._on_close_cb is not None:
            try:
                self._on_close_cb(self)
            except Exception:
                pass

    # ------------------------------------------------------------------ данные
    def _source_signature(self):
        try:
            sources = list(self.app.store.sources or [])
        except Exception:
            sources = []
        return tuple(
            (s.get("id"), s.get("status"), int(s.get("count") or 0), s.get("updated_at") or "", s.get("name") or "")
            for s in sources
        )

    def _load_source_items(self, games):
        lib_by_title = {}
        for game in games:
            lib_by_title.setdefault(normalize_title(game.get("title")), game)
        groups = {}
        order = []
        try:
            sources = list(self.app.store.sources or [])
        except Exception:
            sources = []
        for source in sources:
            sid = source.get("id")
            if not sid:
                continue
            try:
                items = self.app.store.load_source_items(sid) or []
            except Exception:
                items = []
            sname = (source.get("name") or "Источник").strip()
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                title = (item.get("title") or "").strip()
                if not title:
                    continue
                key = normalize_title(title)
                if not key:
                    continue
                entry = groups.get(key)
                if entry is None:
                    entry = {
                        "key": key, "title": title, "description": "", "uris": [],
                        "sources": [], "source_count": 0, "file_size": "",
                        "upload_date": "", "refs": 0, "library_game": None,
                        "cover": "", "icon": "",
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
                for uri in item.get("uris") or []:
                    if uri and uri not in entry["uris"]:
                        entry["uris"].append(uri)
                if sname not in entry["sources"]:
                    entry["sources"].append(sname)
                entry["refs"] += 1
                entry["source_count"] = len(entry["sources"])
        result = []
        for key in order:
            entry = groups[key]
            lib = lib_by_title.get(key)
            entry["library_game"] = lib
            if lib and not entry["description"]:
                entry["description"] = (lib.get("description") or "").strip()
            result.append(entry)
        indexed = list(enumerate(result))
        indexed.sort(key=lambda pair: (-pair[1]["source_count"], pair[0]))
        return [entry for _idx, entry in indexed][:self.MAX_ROW_ITEMS]

    def _apply_data(self, force=False):
        try:
            games = list(self.app.store.library)
        except Exception:
            games = []
        lib_sig = []
        for game in games:
            gid = game.get("id")
            try:
                running = bool(self.app.is_game_running(gid))
            except Exception:
                running = False
            lib_sig.append((
                gid, game.get("title") or "", bool(game.get("favorite")),
                game.get("collection") or "", running,
                int(game.get("playtime_seconds") or 0),
                (game.get("description") or "")[:80],
            ))
        lib_sig = tuple(lib_sig)
        source_sig = self._source_signature()
        games_changed = force or lib_sig != self._lib_sig
        sources_changed = force or source_sig != self._source_sig
        if not games_changed and not sources_changed:
            return False

        old_lib_id = None
        if self._games and 0 <= self._home_sel.get("lib", 0) < len(self._games):
            old_lib_id = self._games[self._home_sel["lib"]].get("id")
        old_view_id = None
        if self._games and 0 <= self._lib_index < len(self._games):
            old_view_id = self._games[self._lib_index].get("id")
        old_source_key = None
        if self._source_items and 0 <= self._home_sel.get("src", 0) < len(self._source_items):
            old_source_key = self._source_items[self._home_sel["src"]].get("key")

        if games_changed:
            self._games = games
            self._lib_sig = lib_sig
            if old_lib_id is not None:
                for i, game in enumerate(games):
                    if game.get("id") == old_lib_id:
                        self._home_sel["lib"] = i
                        break
            self._home_sel["lib"] = int(clamp(self._home_sel.get("lib", 0), 0, max(0, len(games) - 1)))
            if old_view_id is not None:
                found = None
                for i, game in enumerate(games):
                    if game.get("id") == old_view_id:
                        found = i
                        break
                if found is not None:
                    self._lib_index = found
            self._lib_index = int(clamp(self._lib_index, 0, max(0, len(games) - 1)))
        if sources_changed or games_changed:
            self._source_items = self._load_source_items(self._games)
            if not self._source_items:
                self._source_items = [self._catalog_cta()]
            self._source_sig = source_sig
            if old_source_key is not None:
                for i, entry in enumerate(self._source_items):
                    if entry.get("key") == old_source_key:
                        self._home_sel["src"] = i
                        break
            self._home_sel["src"] = int(clamp(self._home_sel.get("src", 0), 0, max(0, len(self._source_items) - 1)))

        self._home_rows = [key for key in ("lib", "src") if self._row_items(key)]
        self._home_row_index = int(clamp(self._home_row_index, 0, max(0, len(self._home_rows) - 1)))
        self._refresh_overlay()
        if self._home_metrics is not None:
            self._sync_targets(animate=False)
            self._draw()
        return True

    def _catalog_cta(self):
        """Карточка-приглашение подключить источники, когда Sources ещё пуст."""
        return {
            "key": "__catalog__", "cta": True, "title": "Каталог источников",
            "description": "FitGirl, DODI, Xatab, Online-Fix, SteamRip и другие — "
                           "подключите публичные источники Hydra в один клик, и игры появятся здесь.",
            "uris": [], "sources": [], "source_count": 0, "file_size": "",
            "upload_date": "", "refs": 0, "library_game": None,
        }

    def _row_items(self, key):
        if key == "lib":
            return self._games
        if key == "src":
            return self._source_items
        return []

    def _active_row_key(self):
        if not self._home_rows:
            return None
        self._home_row_index = int(clamp(self._home_row_index, 0, len(self._home_rows) - 1))
        return self._home_rows[self._home_row_index]

    def _active_home_entry(self):
        key = self._active_row_key()
        if key is None:
            return None, -1, None
        items = self._row_items(key)
        if not items:
            return key, -1, None
        index = int(clamp(self._home_sel.get(key, 0), 0, len(items) - 1))
        return key, index, items[index]

    def _refresh_overlay(self):
        if not self._overlay:
            return
        kind = self._overlay.get("kind")
        if kind == "details":
            gid = self._overlay.get("game_id")
            game = None
            for item in self._games:
                if item.get("id") == gid:
                    game = item
                    break
            if game is None:
                self._overlay = None
        elif kind == "source":
            key = self._overlay.get("key")
            entry = None
            for item in self._source_items:
                if item.get("key") == key:
                    entry = item
                    break
            if entry is None:
                self._overlay = None
            else:
                self._overlay["entry"] = entry
                sel = int(clamp(self._overlay.get("sel", 0), 0, max(0, len(entry.get("uris") or []) - 1)))
                self._overlay["sel"] = sel

    # ------------------------------------------------------------------ геометрия
    def _on_configure(self, _event=None):
        if self._closed:
            return
        try:
            w = int(self.canvas.winfo_width())
            h = int(self.canvas.winfo_height())
        except Exception:
            return
        if w <= 2 or h <= 2:
            return
        old = self._home_metrics
        if old is not None and old["width"] == w and old["height"] == h:
            return
        self._canvas_w, self._canvas_h = w, h
        scale = min(w / 1366.0, h / 768.0)
        self._home_metrics = compute_home_layout(w, h, scale)
        self._lib_metrics = compute_grid(
            w - self._home_metrics["rail_w"], h, scale,
            header_h=self._home_metrics["top_h"], hero_h=0,
            footer_h=self._home_metrics["footer_h"], left=self._home_metrics["rail_w"],
        )
        self._dl_metrics = compute_downloads_layout(
            w, h, scale, self._home_metrics["rail_w"],
            self._home_metrics["top_h"], self._home_metrics["footer_h"],
        )
        self._metrics = self._home_metrics
        self._wrap_cache = {}
        self._hero_cache = {}
        self._photo_cache = {}
        self._page_scroll = 0.0
        self._row_scroll = {"lib": 0.0, "src": 0.0}
        self._lib_scroll = 0.0
        self._dl_scroll = 0.0
        self._dl_target = 0.0
        self._reload_downloads(force=False)
        self._sync_targets(animate=False)
        self._draw()

    def _sync_targets(self, animate=True):
        hm = self._home_metrics
        if hm is None:
            return
        key = self._active_row_key()
        if key is not None:
            items = self._row_items(key)
            count = len(items)
            if count > 0:
                sel = int(clamp(self._home_sel.get(key, 0), 0, count - 1))
                self._home_sel[key] = sel
                self._row_target[key] = row_scroll_target_for_index(
                    self._row_scroll.get(key, 0.0), sel, hm, count
                )
            self._page_target = page_scroll_target_for_row(
                self._home_row_index, hm, len(self._home_rows)
            )
        else:
            self._page_target = 0.0
        lm = self._lib_metrics
        if lm is not None and self._games:
            self._lib_target = scroll_target_for_index(
                self._lib_scroll, self._lib_index, lm, len(self._games)
            )
        else:
            self._lib_target = 0.0
        self._update_downloads_scroll_target()
        if not animate:
            self._page_scroll = self._page_target
            self._row_scroll = dict(self._row_target)
            self._lib_scroll = self._lib_target
            self._dl_scroll = self._dl_target
            self._cancel_scroll_job()
        else:
            self._start_scroll_animation()

    def _cancel_scroll_job(self):
        if self._scroll_job is not None:
            try:
                self.after_cancel(self._scroll_job)
            except Exception:
                pass
            self._scroll_job = None

    def _start_scroll_animation(self):
        if self._closed:
            return
        moving = abs(self._page_target - self._page_scroll) > 0.5 \
            or abs(self._lib_target - self._lib_scroll) > 0.5 \
            or abs(self._dl_target - self._dl_scroll) > 0.5
        for key in ("lib", "src"):
            if abs(self._row_target.get(key, 0.0) - self._row_scroll.get(key, 0.0)) > 0.5:
                moving = True
        if not moving:
            self._page_scroll = self._page_target
            self._row_scroll = dict(self._row_target)
            self._lib_scroll = self._lib_target
            self._dl_scroll = self._dl_target
            self._draw()
            return
        if self._scroll_job is None:
            self._scroll_job = self.after(16, self._animate_scroll)

    def _animate_scroll(self):
        self._scroll_job = None
        if self._closed:
            return
        moving = False

        def step(current, target):
            diff = target - current
            if abs(diff) < 0.8:
                return target, False
            return current + diff * 0.32, True

        self._page_scroll, m1 = step(self._page_scroll, self._page_target)
        self._lib_scroll, m2 = step(self._lib_scroll, self._lib_target)
        self._dl_scroll, m3 = step(self._dl_scroll, self._dl_target)
        moving = moving or m1 or m2 or m3
        for key in ("lib", "src"):
            value, more = step(self._row_scroll.get(key, 0.0), self._row_target.get(key, 0.0))
            self._row_scroll[key] = value
            moving = moving or more
        self._draw()
        if moving:
            self._scroll_job = self.after(16, self._animate_scroll)

    def _scroll_by(self, delta):
        """Прокрутка колёсиком: главная — по вертикали, библиотека — по вертикали."""
        if self._view == "library":
            limit = max_scroll_for(self._lib_metrics, len(self._games)) if self._lib_metrics else 0
            self._lib_target = float(clamp(self._lib_target + delta, 0, limit))
            self._start_scroll_animation()
        else:
            if self._home_metrics is None:
                return
            limit = max_page_scroll(self._home_metrics, len(self._home_rows))
            self._page_target = float(clamp(self._page_target + delta, 0, limit))
            self._start_scroll_animation()

    # ------------------------------------------------------------------ загрузки
    def _downloads_signature(self):
        try:
            tasks = list(self.app.store.downloads or [])
        except Exception:
            tasks = []
        sig = []
        for task in tasks:
            try:
                progress = int(float(task.get("progress") or 0) * 1000)
            except Exception:
                progress = 0
            try:
                done_mb = int(task.get("done_bytes") or 0) // (1024 * 1024)
            except Exception:
                done_mb = 0
            sig.append((
                task.get("id"), task.get("status"), progress, done_mb,
                task.get("name") or "", task.get("game_id") or "",
                (task.get("error") or "")[:60],
            ))
        return tuple(sig)

    def _reload_downloads(self, force=False):
        try:
            tasks = list(self.app.store.downloads or [])
        except Exception:
            tasks = []
        sig = self._downloads_signature()
        if not force and sig == self._downloads_sig:
            return False
        old_id = None
        if self._downloads and 0 <= self._dl_index < len(self._downloads):
            old_id = self._downloads[self._dl_index].get("id")
        self._downloads = tasks
        self._downloads_sig = sig
        if old_id is not None:
            found = None
            for i, task in enumerate(tasks):
                if task.get("id") == old_id:
                    found = i
                    break
            if found is not None:
                self._dl_index = found
            else:
                self._dl_index = int(clamp(self._dl_index, 0, max(0, len(tasks) - 1)))
        else:
            self._dl_index = int(clamp(self._dl_index, 0, max(0, len(tasks) - 1)))
        return True

    def _update_downloads_scroll_target(self):
        m = self._dl_metrics
        if m is None:
            return
        count = len(self._downloads)
        if count <= 0:
            self._dl_target = 0.0
            return
        self._dl_index = int(clamp(self._dl_index, 0, count - 1))
        view = m["view_h"]
        total = m["pad_top"] + count * m["row_h"] - m["gap"] + int(round(12 * m["scale"]))
        limit = max(0, total - view)
        top = m["pad_top"] + self._dl_index * m["row_h"]
        bottom = top + m["card_h"]
        pad = int(round(4 * m["scale"]))
        target = self._dl_target
        if top - pad < target:
            target = top - pad
        elif bottom + pad > target + view:
            target = bottom + pad - view
        self._dl_target = float(clamp(target, 0, limit))

    def _downloads_move(self, action):
        if not self._downloads:
            return
        count = len(self._downloads)
        if action in ("up", "left"):
            new = max(0, self._dl_index - 1)
        elif action in ("down", "right"):
            new = min(count - 1, self._dl_index + 1)
        elif action == "home":
            new = 0
        elif action == "end":
            new = count - 1
        else:
            return
        if new != self._dl_index:
            self._dl_index = new
            self._update_downloads_scroll_target()
            self._start_scroll_animation()
            self._draw()

    def _selected_download(self):
        if not self._downloads:
            return None
        self._dl_index = int(clamp(self._dl_index, 0, len(self._downloads) - 1))
        return self._downloads[self._dl_index]

    def _refresh_downloads_view(self):
        self._reload_downloads(force=True)
        self._update_downloads_scroll_target()
        self._dl_scroll = self._dl_target
        self._draw()

    def _downloads_primary(self):
        task = self._selected_download()
        if task is None:
            return
        tid = task.get("id")
        status = task.get("status") or ""
        name = task.get("name") or "Загрузка"
        try:
            if status in ("downloading", "queued", "paused"):
                if status == "paused":
                    self.app.resume_download(tid)
                    self._show_toast("Продолжаю: {}".format(name))
                else:
                    self.app.pause_download(tid)
                    self._show_toast("Пауза: {}".format(name))
                self._refresh_downloads_view()
            elif status == "error":
                self.app.retry_download(tid)
                self._show_toast("Повтор загрузки: {}".format(name))
                self._refresh_downloads_view()
            elif status == "finished":
                if task.get("game_id"):
                    self._launch_task_game(task)
                else:
                    self.app.import_finished_task(tid)
                    self._refresh_downloads_view()
            elif status == "external":
                self.app.import_task_from_folder(tid)
                self._refresh_downloads_view()
        except Exception:
            pass

    def _launch_task_game(self, task):
        tid = task.get("id")
        name = task.get("name") or ""
        try:
            self.app.play_task_game(tid)
            self._show_toast("Запуск: {}".format(name))
        except Exception:
            pass
        self._refresh_downloads_view()

    def _downloads_open_folder(self):
        task = self._selected_download()
        if task is None:
            return
        try:
            self.app.open_task_folder(task.get("id"))
        except Exception:
            pass

    @staticmethod
    def _download_status_info(task):
        status = task.get("status") or ""
        if status == "downloading":
            return "Скачивается", C.accent
        if status == "queued":
            return "В очереди", C.accent
        if status == "paused":
            return "Пауза", C.yellow
        if status == "finished":
            return "Завершено", C.green
        if status == "error":
            return "Ошибка", C.red
        if status == "external":
            return "Внешний клиент", C.blue
        return status or "—", C.muted

    @staticmethod
    def _download_meta_text(task):
        status = task.get("status") or ""
        try:
            done = int(task.get("done_bytes") or 0)
        except Exception:
            done = 0
        try:
            total = int(task.get("total_bytes") or 0)
        except Exception:
            total = 0
        try:
            rate = int(task.get("download_rate") or 0)
        except Exception:
            rate = 0
        try:
            progress = float(task.get("progress") or 0)
        except Exception:
            progress = 0.0
        if status == "finished":
            text = "Готово"
            if total or done:
                text += "  ·  {}".format(format_bytes(total or done))
            if task.get("game_id"):
                text += "  ·  игра в библиотеке"
            return text
        if status == "error":
            return "Ошибка: {}".format((task.get("error") or "неизвестная ошибка")[:130])
        if status == "external":
            return "Скачайте во внешнем торренте и импортируйте из папки"
        if status == "paused":
            return "Приостановлено  ·  {}%  ·  {} / {}".format(
                int(progress * 100), format_bytes(done), format_bytes(total) if total else "?"
            )
        if status == "queued":
            return "Ожидает начала загрузки"
        parts = ["{}%".format(int(progress * 100))]
        if total:
            parts.append("{} / {}".format(format_bytes(done), format_bytes(total)))
        if rate:
            parts.append("{}/с".format(format_bytes(rate)))
        return "  ·  ".join(parts)

    @staticmethod
    def _download_action_hint(task):
        status = task.get("status") or ""
        if status in ("downloading", "queued", "paused"):
            return "Enter — пауза / продолжить"
        if status == "error":
            return "Enter — повторить"
        if status == "finished":
            return "Enter — играть" if task.get("game_id") else "Enter — добавить в библиотеку"
        if status == "external":
            return "Enter — импортировать из папки"
        return ""

    # ------------------------------------------------------------------ обложки
    def _title_cover_key(self, title):
        if self._steam is not None:
            try:
                return self._steam._key(title)
            except Exception:
                pass
        return normalize_title(title)

    def _cover_path_for(self, kind, item):
        try:
            if kind == "lib":
                return self.app.store.cover_path(item)
            lib = item.get("library_game")
            if lib:
                return self.app.store.cover_path(lib)
            cover = (item.get("cover") or "").strip()
            if cover and not cover.lower().startswith(("http://", "https://")) and os.path.isfile(cover):
                return cover
        except Exception:
            pass
        return None

    def _steam_cover_bytes(self, title, allow_request=True):
        if self._steam is None or not (title or "").strip():
            return None
        key = self._title_cover_key(title)
        if not key:
            return None
        raw = self._steam_raw.get(key)
        if raw:
            return raw
        try:
            raw = self._steam.peek(title)
        except Exception:
            raw = None
        if raw:
            self._steam_raw[key] = raw
            return raw
        if allow_request and key not in self._steam_pending:
            self._steam_pending.add(key)
            try:
                self._steam.get(title, self._on_steam_cover_loaded)
            except Exception:
                self._steam_pending.discard(key)
        return None

    def _on_steam_cover_loaded(self, key, raw):
        self._steam_pending.discard(key)
        if self._closed or not raw:
            return
        self._steam_raw[key] = raw
        for ck in list(self._photo_cache.keys()):
            if ck and ck[0] == key:
                self._photo_cache.pop(ck, None)
        for hk in list(self._hero_cache.keys()):
            if hk and hk[0] == key:
                self._hero_cache.pop(hk, None)
        try:
            self._draw()
        except Exception:
            pass

    def _poster_photo(self, kind, item, width, height, radius):
        title = item.get("title") or ""
        if item.get("cta") and kind == "src":
            key_id = "cta:" + normalize_title(title)
        else:
            key_id = self._title_cover_key(title) or (
                str(item.get("id")) if kind == "lib" else "src:" + str(item.get("key") or title)
            )
        cache_key = (key_id, int(width), int(height), int(radius), "poster")
        if cache_key in self._photo_cache:
            return self._photo_cache[cache_key]
        photo = None
        path = self._cover_path_for(kind, item)
        if path and os.path.isfile(path):
            photo = _load_cover_rounded(path, width, height, radius)
        if photo is None and not (kind == "src" and item.get("cta")):
            raw = self._steam_cover_bytes(title)
            if raw:
                photo = build_cover_from_bytes(raw, width, height, radius)
        if photo is None:
            photo = _build_placeholder_poster(title, width, height, radius)
        self._photo_cache[cache_key] = photo
        return photo

    def _hero_photo(self, kind, item, width, height, radius):
        title = item.get("title") or ""
        if item.get("cta") and kind == "src":
            key_id = "cta:" + normalize_title(title)
        else:
            key_id = self._title_cover_key(title) or (
                "lib:" + str(item.get("id") or title) if kind == "lib" else "src:" + str(item.get("key") or title)
            )
        cache_key = (key_id, int(width), int(height), int(radius), "hero")
        if cache_key in self._hero_cache:
            return self._hero_cache[cache_key]
        photo = None
        path = self._cover_path_for(kind, item)
        if path and os.path.isfile(path):
            photo = _build_hero_image(path, width, height, radius)
        if photo is None and not (kind == "src" and item.get("cta")):
            raw = self._steam_cover_bytes(title)
            if raw:
                photo = build_hero_from_bytes(raw, width, height, radius)
        if photo is None:
            photo = _build_placeholder_hero(title, width, height, radius)
        self._hero_cache[cache_key] = photo
        while len(self._hero_cache) > 8:
            first_key = next(iter(self._hero_cache))
            if first_key == cache_key:
                break
            self._hero_cache.pop(first_key, None)
        return photo

    def _wrap(self, text, font_spec, max_width, max_lines=2):
        key = (
            text or "",
            tuple(font_spec) if isinstance(font_spec, (tuple, list)) else str(font_spec),
            int(max_width),
            int(max_lines),
        )
        cached = self._wrap_cache.get(key)
        if cached is None:
            cached = wrap_text(text, font_spec, max_width, max_lines)
            self._wrap_cache[key] = cached
        return cached

    # ------------------------------------------------------------------ отрисовка
    def _draw(self):
        if self._closed:
            return
        try:
            self.canvas.delete("all")
            self._hover_map = {}
            hm = self._home_metrics
            if hm is None:
                return
            w, h = hm["width"], hm["height"]
            self._draw_background(w, h)
            if self._view == "library":
                self._draw_library_view()
            elif self._view == "downloads":
                self._draw_downloads_view()
            else:
                self._draw_home_view()
            self._draw_rail()
            self._draw_top_bar()
            self._draw_footer()
            if self._overlay:
                self._draw_overlay()
            self._apply_hover()
        except tk.TclError:
            pass
        except Exception:
            pass

    def _draw_background(self, w, h):
        self.canvas.create_rectangle(0, 0, w, h, fill=C.bg, outline="")

    # ------------------------------------------------------------------ главный экран
    def _hero_info(self, kind, item):
        """Собирает данные для hero-баннера выбранного элемента."""
        if item is None:
            return None
        if kind == "lib":
            game = item
            meta = []
            collection = (game.get("collection") or "").strip()
            if collection:
                meta.append(collection)
            if game.get("favorite"):
                meta.append("★ Избранное")
            running = False
            try:
                running = bool(self.app.is_game_running(game.get("id")))
            except Exception:
                running = False
            if running:
                meta.append("Запущена сейчас")
            elif not (game.get("exe") or "").strip():
                meta.append("Ожидает загрузки")
            else:
                playtime = int(game.get("playtime_seconds") or 0)
                if playtime > 0:
                    meta.append("Наиграно: {}".format(format_playtime(playtime)))
            return {
                "kind": "lib", "item": game,
                "title": game.get("title") or "Без названия",
                "description": (game.get("description") or "").strip() or "Описание не указано.",
                "meta": "  ·  ".join(meta),
                "running": running,
                "buttons": ["primary", "secondary", "fav"],
                "favorite": bool(game.get("favorite")),
                "game": game,
            }
        entry = item
        if entry.get("cta"):
            return {
                "kind": "src", "item": entry, "title": entry.get("title") or "Каталог источников",
                "description": entry.get("description") or "",
                "meta": "Публичные JSON-источники Hydra  ·  подключение в один клик",
                "running": False, "buttons": ["source_primary"], "favorite": False,
                "game": None, "primary_label": "Открыть каталог",
            }
        lib = entry.get("library_game")
        meta = [plural_sources(entry.get("source_count") or len(entry.get("sources") or []))]
        if entry.get("file_size"):
            meta.append(str(entry["file_size"]))
        names = entry.get("sources") or []
        if names:
            meta.append(", ".join(names[:2]) + ("…" if len(names) > 2 else ""))
        running = False
        if lib:
            try:
                running = bool(self.app.is_game_running(lib.get("id")))
            except Exception:
                running = False
            if running:
                meta.append("Запущена сейчас")
        description = (entry.get("description") or "").strip() or "Описание не указано."
        return {
            "kind": "src", "item": entry,
            "title": entry.get("title") or "Без названия",
            "description": description,
            "meta": "  ·  ".join(meta),
            "running": running,
            "buttons": ["source_primary", "secondary"] if lib else ["source_primary"],
            "favorite": bool(lib and lib.get("favorite")),
            "game": lib,
        }

    def _register_hover(self, tag, base, hover):
        if tag and base and hover:
            self._hover_map[tag] = (base, hover)

    def _measure_pill(self, text, s, bold=False):
        f = font(max(9, int(round(11 * s))), "bold" if bold else "normal")
        width = tkfont.Font(font=f).measure(text) + int(round(38 * s))
        height = int(round(38 * s))
        return width, height, f

    def _draw_pill(self, x, y, text, tag, style, s, bold=False):
        w, h, f = self._measure_pill(text, s, bold=bold)
        accent_text = getattr(C, "accent_text", "#06131c")
        if style == "primary":
            base, hover, fg = C.accent, C.accent_hover, accent_text
        elif style == "fav":
            base, hover, fg = "#332d1a", "#453d22", C.yellow
        elif style == "ghost":
            base, hover, fg = C.card, C.card_hover, C.text
        else:
            base, hover, fg = C.card, C.card_hover, C.text
        self.canvas.create_polygon(
            round_rect_points(x, y, x + w, y + h, h / 2.0), smooth=True,
            fill=base, outline=C.border, width=1, tags=(tag, tag + "_bg"),
        )
        self.canvas.create_text(x + w / 2.0, y + h / 2.0, text=text, fill=fg, font=f, tags=(tag,))
        self._register_hover(tag, base, hover)
        return w, h

    def _draw_home_view(self):
        m = self._home_metrics
        if m is None:
            return
        self._draw_hero(m)
        self._draw_home_rows(m)

    def _draw_hero(self, m):
        c = self.canvas
        s = m["scale"]
        kind, _idx, item = self._active_home_entry()
        info = self._hero_info(kind, item) if kind else None
        hx, hy, hw, hh = m["hero_x"], m["hero_y"] - self._page_scroll, m["hero_w"], m["hero_h"]
        radius = int(round(24 * s))
        # фон-подложка
        c.create_polygon(
            round_rect_points(hx, hy, hx + hw, hy + hh, radius), smooth=True,
            fill=C.card_alt, outline="",
        )
        if info is None:
            # пустая библиотека и нет источников
            c.create_oval(hx + hw - int(hw * 0.42), hy - hh * 0.4, hx + hw + hw * 0.1, hy + hh * 1.2,
                          fill=C.accent_soft, outline="")
            c.create_text(
                hx + int(round(32 * s)), hy + hh / 2.0 - int(round(18 * s)),
                text="Добро пожаловать в Big Picture", anchor="w", fill=C.text,
                font=font(max(16, int(round(26 * s))), "bold"),
            )
            c.create_text(
                hx + int(round(32 * s)), hy + hh / 2.0 + int(round(22 * s)),
                text="Добавьте игры в библиотеку или подключите Sources — они появятся здесь.",
                anchor="w", fill=C.muted, font=font(max(9, int(round(12 * s)))),
            )
            return

        photo = self._hero_photo(kind, item, hw, hh, radius)
        if photo is not None:
            self._hero_bg_photo = photo
            c.create_image(hx, hy, image=photo, anchor="nw")
        else:
            initials = initials_for_title(info["title"])
            c.create_oval(
                hx + int(hw * 0.62), hy - int(hh * 0.35), hx + int(hw * 0.98), hy + int(hh * 0.9),
                fill=C.accent_soft, outline="",
            )
            c.create_text(
                hx + int(hw * 0.78), hy + hh * 0.42, text=initials, fill=C.accent,
                font=font(max(22, int(round(64 * s))), "bold"),
            )

        pad = int(round(28 * s))
        text_x = hx + pad
        max_text_w = hw - pad * 2
        desc_w = int(max_text_w * 0.64)
        btn_h = int(round(38 * s))
        btn_y = hy + hh - pad - btn_h

        # описание (2 строки) над кнопками
        desc_font = font(max(9, int(round(11 * s))))
        desc_lines = self._wrap(info["description"], desc_font, desc_w, 2)
        line_h = int(round(17 * s))
        desc_h = len(desc_lines) * line_h
        desc_y = btn_y - int(round(14 * s)) - desc_h
        if desc_lines:
            c.create_text(
                text_x, desc_y, text="\n".join(desc_lines), anchor="nw",
                fill=C.muted, font=desc_font, width=desc_w,
            )

        # мета-строка
        meta_font = font(max(9, int(round(10 * s))), "bold")
        meta_y = desc_y - int(round(10 * s))
        meta_text = info["meta"]
        if meta_text:
            meta_lines = self._wrap(meta_text, meta_font, max_text_w, 1)
            c.create_text(
                text_x, meta_y, text=meta_lines[0] if meta_lines else "", anchor="sw",
                fill=C.green if info["running"] else C.accent, font=meta_font,
            )
            meta_h = int(round(15 * s))
        else:
            meta_h = 0

        # крупный заголовок
        title_font = font(max(16, int(round(30 * s))), "bold")
        title_lines = self._wrap(info["title"], title_font, max_text_w, 1)
        title_y = meta_y - meta_h - int(round(8 * s))
        c.create_text(
            text_x, title_y, text=title_lines[0] if title_lines else "", anchor="sw",
            fill=C.white, font=title_font,
        )

        # кнопки
        bx = text_x
        for role in info["buttons"]:
            if role == "primary":
                text, tag, style, bold = "▶  Играть", "btn_primary", "primary", True
            elif role == "secondary":
                text, tag, style, bold = "Подробнее", "btn_secondary", "secondary", False
            elif role == "fav":
                fav = info.get("favorite")
                text = "★  В избранном" if fav else "☆  В избранное"
                tag, style, bold = "btn_fav", ("fav" if fav else "secondary"), False
            else:
                text = info.get("primary_label") or "Открыть ссылки"
                tag, style, bold = "btn_primary", "primary", True
            bw, _bh = self._draw_pill(bx, btn_y, text, tag, style, s, bold=bold)
            bx += bw + int(round(10 * s))

    def _draw_home_rows(self, m):
        c = self.canvas
        s = m["scale"]
        if not self._home_rows:
            return
        content_x = m["content_x"] + m["margin"]
        right_x = m["width"] - m["margin"]
        for row_pos, key in enumerate(self._home_rows):
            items = self._row_items(key)
            if not items:
                continue
            row_y = m["rows_y"] + row_pos * m["row_h"] - self._page_scroll
            # заголовок ряда
            title = "Популярное в библиотеке" if key == "lib" else "Из подключённых Sources"
            head_mid = row_y + m["row_head_h"] / 2.0
            c.create_text(
                content_x, head_mid, text=title, anchor="w", fill=C.text,
                font=font(max(12, int(round(18 * s))), "bold"),
            )
            # стрелки прокрутки карусели
            arrow = int(round(15 * s))
            ay1 = head_mid - arrow
            ay2 = head_mid + arrow
            limit = max_row_scroll(m, len(items))
            for direction, glyph, offset in (("left", "‹", 1), ("right", "›", 0)):
                ax2 = right_x - offset * (arrow * 2 + int(round(8 * s)))
                ax1 = ax2 - arrow * 2
                tag = "row{}:{}".format(direction, key)
                base = C.card if limit > 0 else C.panel
                hover = C.card_hover if limit > 0 else C.panel
                c.create_polygon(
                    round_rect_points(ax1, ay1, ax2, ay2, int(round(7 * s))), smooth=True,
                    fill=base, outline=C.border, width=1, tags=(tag, tag + "_bg"),
                )
                c.create_text((ax1 + ax2) / 2.0, head_mid - int(round(1 * s)), text=glyph,
                              fill=C.text if limit > 0 else C.dim,
                              font=font(max(12, int(round(16 * s))), "bold"), tags=(tag,))
                if limit > 0:
                    self._register_hover(tag, base, hover)

            # постеры
            poster_w, poster_h = m["poster_w"], m["poster_h"]
            gap = m["poster_gap"]
            radius = int(round(18 * s))
            scroll = self._row_scroll.get(key, 0.0)
            active_key = self._active_row_key()
            active_sel = self._home_sel.get(key, 0)
            for index, item in enumerate(items):
                x = content_x + index * (poster_w + gap) - scroll
                if x + poster_w < content_x - 10 or x > right_x + 10:
                    continue
                y = row_y + m["row_head_h"]
                tag = "poster:{}:{}".format(key, index)
                focused = (key == active_key and index == active_sel)
                photo = self._poster_photo(key, item, poster_w, poster_h, radius)
                if photo is not None:
                    c.create_image(x + poster_w / 2.0, y + poster_h / 2.0, image=photo,
                                   anchor="center", tags=(tag,))
                else:
                    c.create_polygon(
                        round_rect_points(x, y, x + poster_w, y + poster_h, radius), smooth=True,
                        fill=C.card_alt, outline="", tags=(tag,),
                    )
                    c.create_text(
                        x + poster_w / 2.0, y + poster_h / 2.0, text=initials_for_title(item.get("title", "")),
                        fill=C.accent, font=font(max(16, int(round(40 * s))), "bold"), tags=(tag,),
                    )

                self._draw_poster_badges(key, item, x, y, poster_w, poster_h, tag, s, focused)

                # рамка фокуса
                if focused:
                    ring_color = C.accent_hover if self._pulse_on else C.accent
                    glow = int(round(6 * s))
                    c.create_polygon(
                        round_rect_points(x - glow, y - glow, x + poster_w + glow, y + poster_h + glow, radius + glow),
                        smooth=True, fill="", outline=C.accent_soft, width=max(2, int(round(4 * s))),
                        tags=("focusglow", tag),
                    )
                    ring = int(round(3 * s))
                    c.create_polygon(
                        round_rect_points(x - ring, y - ring, x + poster_w + ring, y + poster_h + ring, radius + ring),
                        smooth=True, fill="", outline=ring_color, width=max(2, int(round(3 * s))),
                        tags=("focusring", tag),
                    )

                # название и подпись
                title_font = font(max(10, int(round(12 * s))), "bold" if focused else "normal")
                lines = self._wrap(item.get("title") or "Без названия", title_font, poster_w, 2)
                ty = y + poster_h + int(round(8 * s))
                c.create_text(
                    x, ty, text="\n".join(lines), anchor="nw",
                    fill=C.text if focused else C.muted, font=title_font, tags=(tag,),
                )
                line_h = int(round(16 * s))
                meta_y = ty + max(1, len(lines)) * line_h + int(round(3 * s))
                meta_text, meta_color = self._poster_meta(key, item)
                if meta_text:
                    meta_font = font(max(8, int(round(9 * s))), "bold" if meta_color == C.green else "normal")
                    meta_lines = self._wrap(meta_text, meta_font, poster_w, 1)
                    c.create_text(
                        x, meta_y, text=meta_lines[0] if meta_lines else "", anchor="nw",
                        fill=meta_color, font=meta_font, tags=(tag,),
                    )

    def _poster_meta(self, key, item):
        if key == "src" and item.get("cta"):
            return ("FitGirl, DODI, Xatab, SteamRip…", C.accent)
        if key == "lib":
            running = False
            try:
                running = bool(self.app.is_game_running(item.get("id")))
            except Exception:
                pass
            if running:
                return "Запущена сейчас", C.green
            if not (item.get("exe") or "").strip():
                return "Ожидает загрузки", C.yellow
            playtime = int(item.get("playtime_seconds") or 0)
            collection = (item.get("collection") or "").strip()
            parts = []
            if collection:
                parts.append(collection)
            if playtime > 0:
                parts.append(format_playtime(playtime))
            if parts:
                return "  ·  ".join(parts), C.accent if collection else C.dim
            return "Без коллекции", C.dim
        parts = [plural_sources(item.get("source_count") or len(item.get("sources") or []))]
        if item.get("file_size"):
            parts.append(str(item["file_size"]))
        color = C.accent if (item.get("source_count") or 0) > 1 else C.dim
        return "  ·  ".join(parts), color

    def _draw_poster_badges(self, key, item, x, y, w, h, tag, s, focused):
        c = self.canvas
        if key == "lib":
            collection = (item.get("collection") or "").strip()
            favorite = bool(item.get("favorite"))
            running = False
            try:
                running = bool(self.app.is_game_running(item.get("id")))
            except Exception:
                pass
        else:
            collection = ""
            lib = item.get("library_game")
            favorite = bool(lib and lib.get("favorite"))
            running = False
            if item.get("cta"):
                collection = "Каталог"
            else:
                if lib:
                    try:
                        running = bool(self.app.is_game_running(lib.get("id")))
                    except Exception:
                        pass
                count = item.get("source_count") or len(item.get("sources") or [])
                collection = plural_sources(count)
        if collection:
            bf = font(max(7, int(round(8 * s))), "bold")
            text = collection[:18] + ("…" if len(collection) > 18 else "")
            tw = tkfont.Font(font=bf).measure(text) + int(round(16 * s))
            bh = int(round(22 * s))
            bx, by = x + int(round(9 * s)), y + int(round(9 * s))
            c.create_polygon(
                round_rect_points(bx, by, bx + tw, by + bh, bh / 2.0), smooth=True,
                fill=C.accent_soft, outline="", tags=(tag,),
            )
            c.create_text(bx + tw / 2.0, by + bh / 2.0, text=text, fill=C.accent, font=bf, tags=(tag,))
        if favorite:
            cx, cy = x + w - int(round(21 * s)), y + int(round(21 * s))
            rr = int(round(13 * s))
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill="#10161d", outline=C.border,
                          width=1, tags=(tag,))
            c.create_text(cx, cy - 1, text="★", fill=C.yellow,
                          font=("Segoe UI Symbol", max(9, int(round(12 * s)))), tags=(tag,))
        if running:
            rf = font(max(7, int(round(8 * s))), "bold")
            rw = tkfont.Font(font=rf).measure("Запущена") + int(round(16 * s))
            rh = int(round(22 * s))
            rx, ry = x + int(round(9 * s)), y + h - int(round(9 * s)) - rh
            c.create_polygon(
                round_rect_points(rx, ry, rx + rw, ry + rh, rh / 2.0), smooth=True,
                fill="#163524", outline="", tags=(tag,),
            )
            c.create_text(rx + rw / 2.0, ry + rh / 2.0, text="Запущена", fill=C.green, font=rf, tags=(tag,))

    # ------------------------------------------------------------------ экран «Библиотека» (сетка)
    def _draw_library_view(self):
        m = self._lib_metrics
        if m is None:
            return
        c = self.canvas
        s = m["scale"]
        w, h = m["width"], m["height"]
        grid_top = m["grid_top"]
        footer_y = h - m["footer_h"]
        if not self._games:
            cx = m["start_x"] + m["tile_w"] / 2.0
            cy = grid_top + m["grid_view_h"] / 2.0 - int(round(20 * s))
            c.create_text(
                cx, cy - int(round(24 * s)), text="Библиотека пуста",
                fill=C.text, font=font(max(14, int(round(28 * s))), "bold"),
            )
            c.create_text(
                cx, cy + int(round(18 * s)),
                text="Добавьте игры в обычном режиме — они сразу появятся здесь.",
                fill=C.muted, font=font(max(9, int(round(12 * s)))),
            )
            return

        cols = m["cols"]
        tile_w = m["tile_w"]
        cover_h = m["cover_h"]
        gap_x = m["gap_x"]
        row_h = m["row_h"]
        start_x = m["start_x"]
        pad_top = m["pad_top"]
        scroll_y = self._lib_scroll
        radius = int(round(20 * s))
        accent_text = getattr(C, "accent_text", "#06131c")
        badge_font = font(max(8, int(round(9 * s))), "bold")
        title_font_normal = font(max(10, int(round(13 * s))))
        title_font_focus = font(max(10, int(round(13 * s))), "bold")
        title_h = m["title_h"]

        for i, game in enumerate(self._games):
            row = i // cols
            col = i % cols
            x = start_x + col * (tile_w + gap_x)
            y = grid_top + pad_top + row * row_h - scroll_y
            if y + cover_h + title_h < grid_top - 4 or y > footer_y + 4:
                continue
            tag = "tile:{}".format(i)
            focused = (i == self._lib_index)
            photo = self._poster_photo("lib", game, tile_w, cover_h, radius)
            if photo is not None:
                c.create_image(x + tile_w / 2.0, y + cover_h / 2.0, image=photo, tags=(tag,), anchor="center")
            else:
                c.create_polygon(
                    round_rect_points(x, y, x + tile_w, y + cover_h, radius), smooth=True,
                    fill=C.card_alt, outline="", tags=(tag,),
                )
                c.create_text(
                    x + tile_w / 2.0, y + cover_h / 2.0 - int(round(6 * s)),
                    text=initials_for_title(game.get("title", "")),
                    fill=C.accent, font=font(max(16, int(round(44 * s))), "bold"), tags=(tag,),
                )
            self._draw_poster_badges("lib", game, x, y, tile_w, cover_h, tag, s, focused)
            # бейдж запущенной игры уже нарисован в _draw_poster_badges; добавим кнопку ▶
            pr = int(round(19 * s))
            px, py = x + tile_w - int(round(14 * s)) - pr, y + cover_h - int(round(14 * s)) - pr
            running = False
            try:
                running = bool(self.app.is_game_running(game.get("id")))
            except Exception:
                pass
            c.create_oval(
                px - pr, py - pr, px + pr, py + pr,
                fill=C.green if running else C.accent, outline="", tags=(tag,),
            )
            tri = max(5, int(round(8 * s)))
            c.create_polygon(
                px - tri * 0.55, py - tri, px - tri * 0.55, py + tri, px + tri, py,
                fill=accent_text, outline="", tags=(tag,),
            )
            if focused:
                ring_color = C.accent_hover if self._pulse_on else C.accent
                glow = int(round(7 * s))
                c.create_polygon(
                    round_rect_points(x - glow, y - glow, x + tile_w + glow, y + cover_h + glow, radius + glow),
                    smooth=True, fill="", outline=C.accent_soft, width=max(2, int(round(5 * s))),
                    tags=("focusglow", tag),
                )
                ring = int(round(3 * s))
                c.create_polygon(
                    round_rect_points(x - ring, y - ring, x + tile_w + ring, y + cover_h + ring, radius + ring),
                    smooth=True, fill="", outline=ring_color, width=max(2, int(round(3 * s))),
                    tags=("focusring", tag),
                )
            tfont = title_font_focus if focused else title_font_normal
            lines = self._wrap(game.get("title") or "Без названия", tfont, tile_w, 2)
            c.create_text(
                x + 2, y + cover_h + int(round(9 * s)), text="\n".join(lines),
                anchor="nw", fill=C.text if focused else C.muted, font=tfont, tags=(tag,),
            )

    # ------------------------------------------------------------------ экран «Загрузки»
    def _draw_downloads_view(self):
        m = self._dl_metrics
        if m is None:
            return
        c = self.canvas
        s = m["scale"]
        h = m["height"]
        top_h = m["top_h"]
        footer_y = h - m["footer_h"]
        if not self._downloads:
            cx = m["content_x"] + m["content_w"] / 2.0
            cy = top_h + m["view_h"] / 2.0 - int(round(30 * s))
            c.create_text(
                cx, cy - int(round(18 * s)), text="Загрузок пока нет",
                fill=C.text, font=font(max(14, int(round(26 * s))), "bold"),
            )
            c.create_text(
                cx, cy + int(round(22 * s)),
                text="Добавьте magnet или .torrent в основном окне — загрузки появятся здесь.",
                fill=C.muted, font=font(max(9, int(round(12 * s)))),
            )
            return

        x1 = m["content_x"]
        x2 = x1 + m["content_w"]
        card_h = m["card_h"]
        row_h = m["row_h"]
        pad_top = m["pad_top"]
        for i, task in enumerate(self._downloads):
            y1 = top_h + pad_top + i * row_h - self._dl_scroll
            y2 = y1 + card_h
            if y2 < top_h - 4 or y1 > footer_y + 4:
                continue
            tag = "dl:{}".format(i)
            focused = (i == self._dl_index)
            c.create_polygon(
                round_rect_points(x1, y1, x2, y2, int(round(12 * s))), smooth=True,
                fill=C.card if focused else C.panel,
                outline=C.accent if focused else C.border,
                width=max(2, int(round(2 * s))) if focused else 1, tags=(tag,),
            )
            if focused:
                c.create_polygon(
                    round_rect_points(x1 + int(round(8 * s)), y1 + int(round(14 * s)),
                                      x1 + int(round(12 * s)), y2 - int(round(14 * s)), int(round(2 * s))),
                    smooth=True, fill=C.accent, outline="",
                )
            pad = int(round(20 * s))
            status_text, status_color = self._download_status_info(task)
            title_font = font(max(10, int(round(13 * s))), "bold")
            c.create_text(
                x1 + pad, y1 + int(round(13 * s)), text=task.get("name") or "Загрузка",
                anchor="nw", fill=C.text, font=title_font, tags=(tag,),
            )
            c.create_text(
                x2 - pad, y1 + int(round(13 * s)), text=status_text, anchor="ne",
                fill=status_color, font=font(max(8, int(round(9 * s))), "bold"), tags=(tag,),
            )
            bar_x1 = x1 + pad
            bar_x2 = x2 - pad
            bar_y1 = y1 + int(round(42 * s))
            bar_y2 = bar_y1 + int(round(8 * s))
            c.create_polygon(
                round_rect_points(bar_x1, bar_y1, bar_x2, bar_y2, (bar_y2 - bar_y1) / 2.0),
                smooth=True, fill=C.card_alt, outline="", tags=(tag,),
            )
            status = task.get("status") or ""
            try:
                progress = float(task.get("progress") or 0)
            except Exception:
                progress = 0.0
            if status == "finished":
                progress = 1.0
            progress = clamp(progress, 0.0, 1.0)
            fill_color = (
                C.green if status == "finished"
                else (C.red if status == "error" else (C.yellow if status == "paused" else C.accent))
            )
            if progress > 0 and bar_x2 > bar_x1:
                px2 = bar_x1 + max(bar_y2 - bar_y1, (bar_x2 - bar_x1) * progress)
                c.create_polygon(
                    round_rect_points(bar_x1, bar_y1, px2, bar_y2, (bar_y2 - bar_y1) / 2.0),
                    smooth=True, fill=fill_color, outline="", tags=(tag,),
                )
            c.create_text(
                bar_x1, y1 + int(round(57 * s)), text=self._download_meta_text(task),
                anchor="nw", fill=C.muted, font=font(max(8, int(round(9 * s)))), tags=(tag,),
            )
            hint = self._download_action_hint(task)
            if hint:
                c.create_text(
                    bar_x2, y1 + int(round(57 * s)), text=hint, anchor="ne",
                    fill=C.dim, font=font(max(8, int(round(9 * s)))), tags=(tag,),
                )

    # ------------------------------------------------------------------ рельс, верхняя и нижняя панели
    def _rail_bg(self):
        return C.sidebar

    def _draw_rail(self):
        m = self._home_metrics
        if m is None:
            return
        c = self.canvas
        s = m["scale"]
        rail_w = m["rail_w"]
        h = m["height"]
        rail_bg = self._rail_bg()
        # непрозрачный левый рельс
        c.create_rectangle(0, 0, rail_w, h, fill=rail_bg, outline="")
        c.create_line(rail_w, 0, rail_w, h, fill=C.border)
        accent_text = getattr(C, "accent_text", "#06131c")
        # логотип
        logo = int(round(34 * s))
        lx = (rail_w - logo) / 2.0
        ly = int(round(20 * s))
        c.create_polygon(
            round_rect_points(lx, ly, lx + logo, ly + logo, int(round(9 * s))), smooth=True,
            fill=C.accent, outline="",
        )
        c.create_text(lx + logo / 2.0, ly + logo / 2.0 - int(round(1 * s)), text="S",
                      fill=accent_text, font=font(max(12, int(round(16 * s))), "bold"))

        cy = ly + logo + int(round(28 * s))
        btn_h = int(round(56 * s))
        gap = int(round(8 * s))
        icon = int(round(11 * s))
        items = [
            ("home", "Главная", "home"),
            ("library", "Библиотека", "grid"),
            ("downloads", "Загрузки", "download"),
        ]
        for key, label, icon_kind in items:
            active = (self._view == key)
            tag = "nav:" + key
            base = C.card if active else rail_bg
            hover = C.card_hover if not active else C.card
            y1 = cy
            y2 = cy + btn_h
            c.create_polygon(
                round_rect_points(int(round(8 * s)), y1, rail_w - int(round(8 * s)), y2,
                                  int(round(16 * s))), smooth=True,
                fill=base, outline="", tags=(tag, tag + "_bg"),
            )
            color = C.accent if active else C.muted
            cx = rail_w / 2.0
            iy = y1 + int(round(19 * s))
            self._draw_rail_icon(icon_kind, cx, iy, icon, color, s)
            c.create_text(cx, y2 - int(round(11 * s)), text=label, fill=color,
                          font=font(max(7, int(round(8 * s))), "bold" if active else "normal"),
                          tags=(tag,))
            if active:
                c.create_polygon(
                    round_rect_points(0, y1 + int(round(12 * s)), int(round(3 * s)),
                                      y2 - int(round(12 * s)), int(round(1.5 * s))),
                    smooth=True, fill=C.accent, outline="",
                )
            self._register_hover(tag, base, hover)
            cy = y2 + gap

        # кнопка выхода внизу рельса
        exit_tag = "nav:exit"
        y2 = h - int(round(16 * s))
        y1 = y2 - btn_h
        base = rail_bg
        hover = C.card_hover
        c.create_polygon(
            round_rect_points(int(round(8 * s)), y1, rail_w - int(round(8 * s)), y2,
                              int(round(16 * s))), smooth=True,
            fill=base, outline="", tags=(exit_tag, exit_tag + "_bg"),
        )
        cx = rail_w / 2.0
        self._draw_rail_icon("power", cx, y1 + int(round(19 * s)), icon, C.muted, s)
        c.create_text(cx, y2 - int(round(11 * s)), text="Выход", fill=C.muted,
                      font=font(max(7, int(round(8 * s)))), tags=(exit_tag,))
        self._register_hover(exit_tag, base, hover)

    def _draw_rail_icon(self, kind, cx, cy, size, color, s):
        c = self.canvas
        s = max(0.85, s)
        if kind == "home":
            c.create_polygon(
                cx, cy - size, cx + size, cy - size * 0.1, cx + size * 0.72, cy - size * 0.1,
                cx + size * 0.72, cy + size * 0.85, cx - size * 0.72, cy + size * 0.85,
                cx - size * 0.72, cy - size * 0.1, cx - size, cy - size * 0.1,
                fill=color, outline="",
            )
        elif kind == "grid":
            gap = int(round(2.5 * s))
            cell = (size * 2 - gap) / 2.0
            for r in range(2):
                for col in range(2):
                    x1 = cx - size + col * (cell + gap)
                    y1 = cy - size + r * (cell + gap)
                    c.create_polygon(
                        round_rect_points(x1, y1, x1 + cell, y1 + cell, max(2, int(round(2.5 * s)))),
                        smooth=True, fill=color, outline="",
                    )
        elif kind == "download":
            w = max(2, int(round(2.6 * s)))
            c.create_line(cx, cy - size, cx, cy + size * 0.3, fill=color, width=w, capstyle="round")
            c.create_line(
                cx - size * 0.55, cy - size * 0.15, cx, cy + size * 0.32, cx + size * 0.55, cy - size * 0.15,
                fill=color, width=w, joinstyle="round", capstyle="round",
            )
            c.create_line(
                cx - size, cy + size * 0.5, cx - size, cy + size * 0.9,
                cx + size, cy + size * 0.9, cx + size, cy + size * 0.5,
                fill=color, width=w, joinstyle="round", capstyle="round",
            )
        else:  # power
            w = max(2, int(round(2.6 * s)))
            rr = size
            c.create_arc(cx - rr, cy - rr + 1, cx + rr, cy + rr + 1, start=125, extent=290,
                         style="arc", outline=color, width=w)
            c.create_line(cx, cy - rr - int(round(1 * s)), cx, cy - int(round(1 * s)),
                          fill=color, width=w, capstyle="round")

    def _draw_top_bar(self):
        m = self._home_metrics
        if m is None:
            return
        c = self.canvas
        s = m["scale"]
        x0 = m["rail_w"]
        w = m["width"]
        top_h = m["top_h"]
        mid_y = top_h / 2.0
        c.create_rectangle(x0, 0, w, top_h, fill=C.bg, outline="")
        c.create_line(x0, top_h, w, top_h, fill=C.border)
        # хлебные крошки / назад
        crumb_tag = "crumb_home"
        crumb_text = "←  Главная"
        crumb_font = font(max(10, int(round(12 * s))), "bold")
        cx = m["content_x"] + m["margin"]
        c.create_text(cx, mid_y, text=crumb_text, anchor="w", fill=C.text, font=crumb_font,
                      tags=(crumb_tag,))
        crumb_w = tkfont.Font(font=crumb_font).measure(crumb_text)
        c.create_rectangle(cx, mid_y - 14 * s, cx + crumb_w, mid_y + 14 * s, outline="", fill="",
                           tags=(crumb_tag,))
        # название режима по центру
        if m["content_w"] > 760 * s:
            c.create_text(
                x0 + m["content_w"] / 2.0, mid_y, text=self._brand_subtitle,
                fill=C.dim, font=font(max(8, int(round(9 * s))), "bold"),
            )
        # кнопка выхода
        exit_tag = "btn_exit"
        exit_text = "✕  Выйти"
        exit_font = font(max(9, int(round(11 * s))), "bold")
        exit_w = tkfont.Font(font=exit_font).measure(exit_text) + int(round(34 * s))
        exit_h = int(round(34 * s))
        ex2 = w - m["margin"]
        ex1 = ex2 - exit_w
        ey1 = mid_y - exit_h / 2.0
        ey2 = mid_y + exit_h / 2.0
        base, hover = C.card, C.card_hover
        c.create_polygon(
            round_rect_points(ex1, ey1, ex2, ey2, exit_h / 2.0), smooth=True,
            fill=base, outline=C.border, width=1, tags=(exit_tag, exit_tag + "_bg"),
        )
        c.create_text((ex1 + ex2) / 2.0, mid_y, text=exit_text, fill=C.text, font=exit_font,
                      tags=(exit_tag,))
        self._register_hover(exit_tag, base, hover)
        # часы
        c.create_text(
            ex1 - int(round(20 * s)), mid_y, text=self._clock_text, anchor="e",
            fill=C.text, font=font(max(11, int(round(15 * s))), "bold"), tags=("clock",),
        )

    def _draw_footer(self):
        m = self._home_metrics
        if m is None:
            return
        c = self.canvas
        s = m["scale"]
        w, h = m["width"], m["height"]
        x0 = m["rail_w"]
        y0 = h - m["footer_h"]
        mid_y = y0 + m["footer_h"] / 2.0
        # непрозрачная нижняя панель
        c.create_rectangle(x0, y0, w, h, fill=C.sidebar, outline="")
        c.create_line(x0, y0, w, y0, fill=C.border)

        now = time.monotonic()
        if self._toast_text and now < self._toast_until:
            right_text = self._toast_text
            right_color = C.green
        elif self._pad.connected:
            right_text = "● Геймпад подключён   ·   F11 — выйти"
            right_color = C.green
        else:
            right_text = "F11 — выйти из Big Picture"
            right_color = C.muted
        right_font = font(max(9, int(round(10 * s))), "bold" if right_color == C.green else "normal")
        right_w = tkfont.Font(font=right_font).measure(right_text)
        right_x = w - m["margin"]
        c.create_text(right_x, mid_y, text=right_text, anchor="e", fill=right_color, font=right_font)

        if self._overlay:
            hints = [("←↑↓", "выбор"), ("Enter / A", "выбрать"), ("Esc / B", "назад")]
        elif self._view == "downloads":
            hints = [
                ("←↑↓ / WASD", "выбор"),
                ("Enter / A", "пауза · играть"),
                ("I / X", "папка"),
                ("Tab", "разделы"),
                ("Esc / B", "выход"),
            ]
        elif self._view == "library":
            hints = [
                ("←↑↓→ / WASD", "выбор"),
                ("Enter / A", "играть"),
                ("I / X", "подробнее"),
                ("F / Y", "избранное"),
                ("Tab", "разделы"),
                ("Esc / B", "выход"),
            ]
        else:
            hints = [
                ("←↑↓→ / WASD", "выбор"),
                ("Enter / A", "играть"),
                ("I / X", "подробнее"),
                ("F / Y", "избранное"),
                ("Tab", "разделы"),
                ("Esc / B", "выход"),
            ]
        key_font = font(max(8, int(round(9 * s))), "bold")
        label_font = font(max(8, int(round(9 * s))))
        x = x0 + m["margin"]
        limit_x = right_x - right_w - int(round(18 * s))
        for key_text, label in hints:
            kw = tkfont.Font(font=key_font).measure(key_text) + int(round(16 * s))
            lw = tkfont.Font(font=label_font).measure(label)
            need = kw + int(round(6 * s)) + lw + int(round(16 * s))
            if x + need > limit_x:
                break
            kh = int(round(24 * s))
            c.create_polygon(
                round_rect_points(x, mid_y - kh / 2.0, x + kw, mid_y + kh / 2.0, int(round(6 * s))),
                smooth=True, fill=C.card, outline=C.border, width=1,
            )
            c.create_text(x + kw / 2.0, mid_y, text=key_text, fill=C.text, font=key_font)
            x += kw + int(round(6 * s))
            c.create_text(x, mid_y, text=label, anchor="w", fill=C.muted, font=label_font)
            x += lw + int(round(16 * s))

    # ------------------------------------------------------------------ оверлеи (подробнее / ссылки)
    def _draw_overlay(self):
        c = self.canvas
        m = self._home_metrics
        if m is None or not self._overlay:
            return
        s = m["scale"]
        w, h = m["width"], m["height"]
        c.create_rectangle(0, 0, w, h, fill="#000000", outline="", stipple="gray50", tags=("ov_bg",))
        pad = int(round(26 * s))
        pw = int(round(min(max(760 * s, w * 0.66), w - 80)))
        kind = self._overlay.get("kind")
        if kind == "details":
            inner_w = pw - pad * 2
            cover_w = min(250 * s, inner_w * 0.26)
            cover_h = cover_w * 1.46
            ph = int(round(clamp(pad * 2 + cover_h + 26 * s, 380 * s, h - 60)))
        else:
            entry = self._overlay.get("entry") or {}
            row_count = max(1, min(6, len(entry.get("uris") or [])))
            row_h = int(round((34 + 10) * s))
            needed = pad * 2 + int(round((62 + 24 + 46) * s)) + row_count * row_h + int(round(54 * s))
            ph = int(round(clamp(needed, 320 * s, h - 60)))
        px1 = (w - pw) / 2.0
        py1 = (h - ph) / 2.0
        px2 = px1 + pw
        py2 = py1 + ph
        c.create_polygon(
            round_rect_points(px1, py1, px2, py2, int(round(18 * s))), smooth=True,
            fill=C.panel, outline=C.border, width=1, tags=("ov_panel",),
        )
        if kind == "details":
            self._draw_details_overlay(px1, py1, px2, py2, pad, s)
        else:
            self._draw_source_overlay(px1, py1, px2, py2, pad, s)

    def _overlay_button(self, x, y, text, tag, style, s, bold=False):
        return self._draw_pill(x, y, text, tag, style, s, bold=bold)

    def _draw_details_overlay(self, x1, y1, x2, y2, pad, s):
        c = self.canvas
        game = None
        gid = self._overlay.get("game_id")
        for item in self._games:
            if item.get("id") == gid:
                game = item
                break
        if game is None:
            return
        inner_w = (x2 - x1) - pad * 2
        cover_w = int(round(min(250 * s, inner_w * 0.26)))
        cover_h = int(round(cover_w * 1.46))
        cover_x = x1 + pad
        cover_y = y1 + pad
        radius = int(round(18 * s))
        photo = self._poster_photo("lib", game, cover_w, cover_h, radius)
        if photo is not None:
            c.create_image(cover_x, cover_y, image=photo, anchor="nw")
        else:
            c.create_polygon(
                round_rect_points(cover_x, cover_y, cover_x + cover_w, cover_y + cover_h, radius),
                smooth=True, fill=C.card_alt, outline="",
            )
            c.create_text(cover_x + cover_w / 2.0, cover_y + cover_h / 2.0,
                          text=initials_for_title(game.get("title", "")), fill=C.accent,
                          font=font(max(18, int(round(44 * s))), "bold"))
        tx = cover_x + cover_w + int(round(24 * s))
        tw = x2 - pad - tx
        # заголовок
        title_font = font(max(14, int(round(24 * s))), "bold")
        title_lines = wrap_text(game.get("title") or "Без названия", title_font, tw, 2)
        ty = y1 + pad
        c.create_text(tx, ty, text="\n".join(title_lines), anchor="nw", fill=C.white, font=title_font)
        ty += max(1, len(title_lines)) * int(round(30 * s)) + int(round(4 * s))
        # мета
        parts = []
        collection = (game.get("collection") or "").strip()
        if collection:
            parts.append(collection)
        if game.get("favorite"):
            parts.append("★ Избранное")
        running = False
        try:
            running = bool(self.app.is_game_running(game.get("id")))
        except Exception:
            pass
        if running:
            parts.append("Запущена сейчас")
        playtime = int(game.get("playtime_seconds") or 0)
        if playtime > 0:
            parts.append("Наиграно: {}".format(format_playtime(playtime)))
        last_played = (game.get("last_played") or "").strip()
        if last_played and not running:
            parts.append("Последний запуск: {}".format(last_played[:16]))
        meta_font = font(max(9, int(round(10 * s))), "bold")
        c.create_text(tx, ty, text="  ·  ".join(parts), anchor="nw",
                      fill=C.green if running else C.accent, font=meta_font)
        ty += int(round(22 * s))
        # описание целиком (до 6 строк)
        desc = (game.get("description") or "").strip() or "Описание не указано."
        desc_font = font(max(9, int(round(11 * s))))
        desc_lines = wrap_text(desc, desc_font, tw, 6)
        line_h = int(round(17 * s))
        c.create_text(tx, ty, text="\n".join(desc_lines), anchor="nw", fill=C.muted,
                      font=desc_font, width=tw)
        ty += len(desc_lines) * line_h + int(round(14 * s))
        # сведения о файле
        info_parts = ["Файл: {}".format(shorten_text(game.get("exe", ""), 70))]
        args = (game.get("args") or "").strip()
        if args:
            info_parts.append("Аргументы: {}".format(shorten_text(args, 50)))
        workdir = (game.get("workdir") or "").strip()
        if workdir:
            info_parts.append("Рабочая папка: {}".format(shorten_text(workdir, 60)))
        info_font = font(max(8, int(round(9 * s))))
        for line in info_parts:
            if ty > y2 - pad - int(round(56 * s)):
                break
            c.create_text(tx, ty, text=line, anchor="nw", fill=C.dim, font=info_font)
            ty += int(round(18 * s))
        # кнопки
        btn_h = int(round(38 * s))
        by = y2 - pad - btn_h
        bx = tx
        bw, _ = self._overlay_button(bx, by, "▶  Играть", "ov_play", "primary", s, bold=True)
        bx += bw + int(round(10 * s))
        fav = bool(game.get("favorite"))
        bw, _ = self._overlay_button(
            bx, by, "★  В избранном" if fav else "☆  В избранное", "ov_fav",
            "fav" if fav else "secondary", s,
        )
        bx += bw + int(round(10 * s))
        self._overlay_button(bx, by, "Закрыть", "ov_close", "secondary", s)

    def _draw_source_overlay(self, x1, y1, x2, y2, pad, s):
        c = self.canvas
        entry = self._overlay.get("entry")
        if not entry:
            return
        inner_w = (x2 - x1) - pad * 2
        tx = x1 + pad
        ty = y1 + pad
        title_font = font(max(14, int(round(23 * s))), "bold")
        title_lines = wrap_text(entry.get("title") or "Без названия", title_font, inner_w, 2)
        c.create_text(tx, ty, text="\n".join(title_lines), anchor="nw", fill=C.white, font=title_font)
        ty += max(1, len(title_lines)) * int(round(29 * s)) + int(round(4 * s))
        meta_parts = [plural_sources(entry.get("source_count") or len(entry.get("sources") or []))]
        if entry.get("file_size"):
            meta_parts.append(str(entry["file_size"]))
        if entry.get("upload_date"):
            meta_parts.append(str(entry["upload_date"])[:10])
        names = entry.get("sources") or []
        if names:
            meta_parts.append(", ".join(names[:3]) + ("…" if len(names) > 3 else ""))
        c.create_text(tx, ty, text="  ·  ".join(meta_parts), anchor="nw", fill=C.accent,
                      font=font(max(9, int(round(10 * s))), "bold"))
        ty += int(round(22 * s))
        description = (entry.get("description") or "").strip()
        if description:
            desc_font = font(max(9, int(round(10.5 * s))))
            desc_lines = wrap_text(description, desc_font, inner_w, 2)
            c.create_text(tx, ty, text="\n".join(desc_lines), anchor="nw", fill=C.muted, font=desc_font)
            ty += len(desc_lines) * int(round(16 * s)) + int(round(10 * s))

        uris = entry.get("uris") or []
        btn_h = int(round(34 * s))
        if not uris:
            c.create_text(tx, ty, text="В этой записи нет ссылок.", anchor="nw", fill=C.muted,
                          font=font(max(10, int(round(12 * s)))))
        else:
            sel = int(clamp(self._overlay.get("sel", 0), 0, len(uris) - 1))
            self._overlay["sel"] = sel
            row_h = btn_h + int(round(10 * s))
            max_rows = max(1, int((y2 - pad - btn_h - int(round(10 * s)) - ty) // row_h))
            first = 0
            if sel >= max_rows:
                first = sel - max_rows + 1
            visible = uris[first:first + max_rows]
            for offset, uri in enumerate(visible):
                index = first + offset
                focused = (index == sel)
                ry = ty + offset * row_h
                c.create_polygon(
                    round_rect_points(tx - int(round(6 * s)), ry, x2 - pad + int(round(6 * s)), ry + row_h - int(round(4 * s)),
                                      int(round(8 * s))), smooth=True,
                    fill=C.card if focused else C.bg,
                    outline=C.accent if focused else C.border, width=2 if focused else 1,
                    tags=("ov_row:{}".format(index), "ov_row_bg:{}".format(index)),
                )
                kind = classify_uri(uri)
                is_feed = looks_like_source_feed(uri)
                if is_feed:
                    type_text, type_color = "JSON-источник", C.accent
                elif kind == "magnet":
                    type_text, type_color = "Magnet", C.accent
                elif kind == "torrent":
                    type_text, type_color = "Torrent", C.blue
                elif kind == "file":
                    type_text, type_color = "Файл .torrent", C.blue
                elif kind == "http":
                    type_text, type_color = "Ссылка", C.yellow
                else:
                    type_text, type_color = "Другое", C.muted
                badge_w = int(round(70 * s))
                c.create_text(tx + int(round(6 * s)), ry + (row_h - int(round(4 * s))) / 2.0, text=type_text,
                              anchor="w", fill=type_color, font=font(max(8, int(round(9 * s))), "bold"),
                              tags=("ov_row:{}".format(index),))
                text_x = tx + int(round(6 * s)) + badge_w
                # кнопки справа
                cy = ry + (row_h - int(round(4 * s)) - btn_h) / 2.0
                if is_feed:
                    dl_text, dl_tag, dl_style = "Подключить", "ov_connect:{}".format(index), "primary"
                elif is_torrent_uri(uri):
                    dl_text, dl_tag, dl_style = "Скачать", "ov_dl:{}".format(index), "primary"
                elif kind == "http":
                    dl_text, dl_tag, dl_style = "Открыть", "ov_open:{}".format(index), "primary"
                else:
                    dl_text, dl_tag, dl_style = None, None, None
                copy_text = "Копировать"
                copy_tag = "ov_copy:{}".format(index)
                copy_w, _, _ = self._measure_pill(copy_text, s)
                right_edge = x2 - pad - int(round(6 * s))
                if dl_text:
                    dl_w, _, _ = self._measure_pill(dl_text, s, True)
                    dx = right_edge - dl_w
                    self._overlay_button(dx, cy, dl_text, dl_tag, dl_style, s, bold=True)
                    right_edge = dx - int(round(8 * s))
                cw = copy_w
                cx = right_edge - cw
                self._overlay_button(cx, cy, copy_text, copy_tag, "secondary", s)
                uri_font = font(max(8, int(round(9.5 * s))))
                uri_max = max(80, cx - text_x - int(round(10 * s)))
                c.create_text(text_x, ry + (row_h - int(round(4 * s))) / 2.0,
                              text=shorten_text(uri, max(24, int(uri_max / max(5, 8 * s) * 1.15))),
                              anchor="w", fill=C.text, font=uri_font, tags=("ov_row:{}".format(index),))
            if len(uris) > max_rows:
                c.create_text(tx, y2 - pad - btn_h - int(round(4 * s)),
                              text="Ссылок: {} — стрелками ↑↓ выбрать, Enter — скачать".format(len(uris)),
                              anchor="w", fill=C.dim, font=font(max(8, int(round(9 * s)))))
        btn_h2 = int(round(38 * s))
        by = y2 - pad - btn_h2
        close_w, _ = self._measure_pill("Закрыть", s)
        self._overlay_button(x2 - pad - close_w, by, "Закрыть", "ov_close", "secondary", s)

    # ------------------------------------------------------------------ hover
    def _apply_hover(self):
        c = self.canvas
        for tag, (base, hover) in self._hover_map.items():
            try:
                c.itemconfigure(tag + "_bg", fill=hover if self._hover_tag == tag else base)
            except Exception:
                pass

    def _is_clickable_tag(self, tag):
        if not tag:
            return False
        if tag in ("btn_primary", "btn_secondary", "btn_fav", "btn_exit", "nav:home", "nav:library",
                   "nav:exit", "crumb_home", "ov_bg", "ov_close", "ov_play", "ov_fav", "ov_panel"):
            return True
        return tag.startswith(("rowleft:", "rowright:", "poster:", "tile:", "dl:", "ov_row:", "ov_dl:",
                                "ov_copy:", "ov_open:", "ov_connect:"))

    def _click_target(self, x, y):
        if self._home_metrics is None:
            return None
        try:
            items = self.canvas.find_overlapping(x - 1, y - 1, x + 1, y + 1)
        except Exception:
            return None
        overlay = self._overlay is not None
        for item in reversed(items):
            try:
                tags = self.canvas.gettags(item)
            except Exception:
                continue
            for tag in tags:
                if overlay:
                    if tag == "ov_panel":
                        return "ov_panel"
                    if tag == "ov_bg" or self._is_clickable_tag(tag):
                        return tag
                else:
                    if self._is_clickable_tag(tag) and not tag.startswith("ov_"):
                        return tag
        return None

    def _on_motion(self, event):
        self._mark_activity()
        target = self._click_target(event.x, event.y)
        if target in ("ov_panel", "ov_row_bg:0", "ov_row_bg:1"):
            target = None
        if target and target.startswith("ov_row_bg:"):
            target = target.replace("ov_row_bg:", "ov_row:")
        hover = target if target and target in self._hover_map else None
        if hover != self._hover_tag:
            self._hover_tag = hover
            self._apply_hover()
        try:
            self.canvas.configure(cursor="hand2" if target else "")
        except Exception:
            pass

    def _mark_activity(self):
        self._last_activity = time.monotonic()
        if self._cursor_hidden:
            self._cursor_hidden = False
            try:
                self.canvas.configure(cursor="")
            except Exception:
                pass

    # ------------------------------------------------------------------ действия
    def _set_view(self, view):
        if view not in ("home", "library", "downloads"):
            return
        if self._overlay:
            self._overlay = None
        if view == self._view:
            return
        self._view = view
        if view == "library":
            self._metrics = self._lib_metrics
        else:
            self._metrics = self._home_metrics
        if view == "downloads":
            self._reload_downloads(force=False)
            self._dl_scroll = 0.0
            self._dl_target = 0.0
        self._sync_targets(animate=False)
        self._draw()

    def _toggle_view(self):
        if self._overlay:
            self._overlay = None
            self._draw()
            return
        views = ("home", "library", "downloads")
        try:
            index = views.index(self._view)
        except ValueError:
            index = 0
        self._set_view(views[(index + 1) % len(views)])

    def _home_move(self, action):
        key = self._active_row_key()
        if key is None:
            return
        items = self._row_items(key)
        if action in ("left", "right"):
            sel = self._home_sel.get(key, 0)
            new = navigate_index(sel, max(1, len(items)), len(items), action)
            if new != sel:
                self._home_sel[key] = new
                self._sync_targets(animate=True)
                self._draw()
        elif action in ("up", "down"):
            if len(self._home_rows) > 1:
                delta = -1 if action == "up" else 1
                new_row = int(clamp(self._home_row_index + delta, 0, len(self._home_rows) - 1))
                if new_row != self._home_row_index:
                    self._home_row_index = new_row
                    self._sync_targets(animate=True)
                    self._draw()
        elif action == "home":
            self._home_sel[key] = 0
            self._sync_targets(animate=True)
            self._draw()
        elif action == "end":
            self._home_sel[key] = max(0, len(items) - 1)
            self._sync_targets(animate=True)
            self._draw()

    def _library_move(self, action):
        if not self._games or self._lib_metrics is None:
            return
        new = navigate_index(self._lib_index, self._lib_metrics["cols"], len(self._games), action)
        if new != self._lib_index:
            self._lib_index = new
            self._lib_target = scroll_target_for_index(
                self._lib_scroll, self._lib_index, self._lib_metrics, len(self._games)
            )
            self._start_scroll_animation()
            self._draw()

    def _active_library_game(self):
        if self._overlay and self._overlay.get("kind") == "details":
            gid = self._overlay.get("game_id")
            for game in self._games:
                if game.get("id") == gid:
                    return game
            return None
        if self._view == "library":
            if self._games and 0 <= self._lib_index < len(self._games):
                return self._games[self._lib_index]
            return None
        kind, _idx, item = self._active_home_entry()
        if kind == "lib":
            return item
        if kind == "src" and item is not None:
            return item.get("library_game")
        return None

    def _open_catalog_from_big_picture(self):
        try:
            self.app.open_source_catalog(parent=self)
        except Exception:
            return
        if self._closed:
            return
        try:
            self.focus_force()
        except Exception:
            pass
        self._apply_data(force=True)
        self._draw()

    def _home_primary_action(self):
        kind, _idx, item = self._active_home_entry()
        if item is None:
            return
        if kind == "lib":
            self._launch_game(item)
        elif item.get("cta"):
            self._open_catalog_from_big_picture()
        else:
            self._open_source_overlay(item)

    def _primary_action(self):
        if self._overlay:
            if self._overlay.get("kind") == "details":
                game = self._active_library_game()
                if game is not None:
                    self._overlay = None
                    self._launch_game(game)
            else:
                self._trigger_source_selected()
            return
        if self._view == "library":
            game = self._active_library_game()
            if game is not None:
                self._launch_game(game)
        elif self._view == "downloads":
            self._downloads_primary()
        else:
            self._home_primary_action()

    def _details_action(self):
        if self._overlay:
            self._overlay = None
            self._draw()
            return
        if self._view == "downloads":
            self._downloads_open_folder()
            return
        kind, _idx, item = self._active_home_entry()
        if self._view == "home" and kind == "src" and item is not None and item.get("cta"):
            self._open_catalog_from_big_picture()
            return
        game = self._active_library_game()
        if game is not None:
            self._open_details_overlay(game)

    def _favorite_action(self):
        if self._view == "downloads":
            return
        game = None
        if self._overlay and self._overlay.get("kind") == "details":
            game = self._active_library_game()
        elif self._view == "library":
            game = self._active_library_game()
        else:
            game = self._active_library_game()
        if game is None:
            return
        try:
            self.app.toggle_favorite_by_id(game.get("id"))
        except Exception:
            return
        self._apply_data(force=True)
        self._refresh_after_action()

    def _launch_game(self, game):
        if game is None:
            return
        if not (game.get("exe") or "").strip():
            opener = getattr(self.app, "download_library_game", None)
            if opener is not None:
                self._show_toast("Загрузить: {}".format(game.get("title") or ""))
                try:
                    opener(game.get("id"), parent=self)
                except TypeError:
                    try:
                        opener(game.get("id"))
                    except Exception:
                        pass
                except Exception:
                    pass
                self._apply_data(force=True)
                self._draw()
                return
        try:
            launched = bool(self.app.launch_game(game, parent=self))
        except TypeError:
            launched = bool(self.app.launch_game(game))
        except Exception:
            launched = False
        if launched:
            self._show_toast("Запуск: {}".format(game.get("title") or ""))
            self._apply_data(force=True)
            self.after(350, self._refresh_after_action)

    def _open_details_overlay(self, game):
        if game is None:
            return
        self._overlay = {"kind": "details", "game_id": game.get("id")}
        self._draw()

    def _open_source_overlay(self, entry):
        if not entry:
            return
        self._overlay = {"kind": "source", "key": entry.get("key"), "entry": entry, "sel": 0}
        self._draw()

    def _show_toast(self, text):
        self._toast_text = text
        self._toast_until = time.monotonic() + 4.0
        if self._toast_job is not None:
            try:
                self.after_cancel(self._toast_job)
            except Exception:
                pass
        self._toast_job = self.after(4100, self._clear_toast)

    def _clear_toast(self):
        self._toast_job = None
        self._toast_text = ""
        if not self._closed:
            self._draw()

    def _refresh_after_action(self):
        if self._closed:
            return
        try:
            self._apply_data(force=True)
        except Exception:
            pass
        try:
            self.focus_force()
        except Exception:
            pass
        self._draw()

    def _trigger_source_uri(self, entry, uri, action="primary"):
        if not entry or not uri:
            return
        kind = classify_uri(uri)
        if action == "copy":
            try:
                self.clipboard_clear()
                self.clipboard_append(uri)
                self.update_idletasks()
                self._show_toast("Ссылка скопирована в буфер обмена")
            except Exception:
                pass
            self._draw()
            return
        if action == "primary":
            if looks_like_source_feed(uri):
                title = entry.get("title") or ""
                try:
                    self.app.connect_source_uri(uri, title, open_games=False)
                    self._show_toast("Подключаю источник: {}".format(title or uri))
                except Exception:
                    pass
                self._overlay = None
                self._refresh_after_action()
                return
            if is_torrent_uri(uri):
                combined = {
                    "title": entry.get("title") or "Без названия",
                    "description": entry.get("description") or "",
                    "file_size": entry.get("file_size") or "",
                    "upload_date": entry.get("upload_date") or "",
                    "uris": list(entry.get("uris") or []),
                }
                try:
                    self.app._download_from_source_item(combined, {"action": "download", "uri": uri})
                    self._show_toast("Загрузка добавлена: {}".format(entry.get("title") or ""))
                except Exception:
                    pass
                self._overlay = None
                try:
                    self.app._refresh_current_page()
                except Exception:
                    pass
                self._refresh_after_action()
                return
            if kind == "http":
                try:
                    webbrowser.open(uri)
                    self._show_toast("Ссылка открыта в браузере")
                except Exception:
                    pass
                self._overlay = None
                self._draw()
                return
        if action == "open":
            try:
                webbrowser.open(uri)
                self._show_toast("Ссылка открыта в браузере")
            except Exception:
                pass
            self._draw()
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(uri)
            self.update_idletasks()
            self._show_toast("Ссылка скопирована в буфер обмена")
        except Exception:
            pass

    def _trigger_source_selected(self):
        if not self._overlay or self._overlay.get("kind") != "source":
            return
        entry = self._overlay.get("entry")
        uris = (entry or {}).get("uris") or []
        if not uris:
            return
        sel = int(clamp(self._overlay.get("sel", 0), 0, len(uris) - 1))
        self._trigger_source_uri(entry, uris[sel], "primary")

    # ------------------------------------------------------------------ ввод: клавиатура / мышь / геймпад
    def _on_key(self, event):
        self._mark_activity()
        key = (event.keysym or "").lower()
        code = int(getattr(event, "keycode", 0) or 0)
        if key == "f11":
            self.close()
            return "break"
        if key == "escape":
            if self._overlay:
                self._overlay = None
                self._draw()
            else:
                self.close()
            return "break"
        if key == "tab":
            self._toggle_view()
            return "break"
        if key in ("return", "kp_enter", "space"):
            self._primary_action()
            return "break"
        if key == "i" or code == 73:
            self._details_action()
            return "break"
        if key == "f" or code == 70:
            self._favorite_action()
            return "break"
        action = None
        if key == "left" or code == 65:
            action = "left"
        elif key == "right" or code == 68:
            action = "right"
        elif key == "up" or code == 87:
            action = "up"
        elif key == "down" or code == 83:
            action = "down"
        elif key == "home":
            action = "home"
        elif key == "end":
            action = "end"
        if action is not None:
            self._move(action)
            return "break"
        return None

    def _move(self, action):
        if self._overlay:
            if self._overlay.get("kind") == "source":
                uris = (self._overlay.get("entry") or {}).get("uris") or []
                if uris and action in ("up", "down"):
                    sel = int(clamp(self._overlay.get("sel", 0), 0, len(uris) - 1))
                    sel = int(clamp(sel + (-1 if action == "up" else 1), 0, len(uris) - 1))
                    self._overlay["sel"] = sel
                    self._draw()
            return
        if self._view == "library":
            self._library_move(action)
        elif self._view == "downloads":
            self._downloads_move(action)
        else:
            self._home_move(action)

    def _handle_key_action(self, action):
        if action == "exit":
            self.close()
            return
        if action == "back":
            if self._overlay:
                self._overlay = None
                self._draw()
            elif self._view != "home":
                self._set_view("home")
            else:
                self.close()
            return
        if action == "toggle":
            self._toggle_view()
            return
        if action == "launch":
            self._primary_action()
            return
        if action == "details":
            self._details_action()
            return
        if action == "favorite":
            self._favorite_action()
            return
        self._move(action)

    def _on_click(self, event):
        self._mark_activity()
        try:
            self.focus_set()
        except Exception:
            pass
        target = self._click_target(event.x, event.y)
        if not target:
            return "break"
        if self._overlay:
            if target == "ov_panel":
                return "break"
            if target in ("ov_bg", "ov_close"):
                self._overlay = None
                self._draw()
            elif target == "ov_play":
                self._primary_action()
            elif target == "ov_fav":
                self._favorite_action()
            elif target.startswith("ov_row:"):
                try:
                    index = int(target.split(":", 1)[1])
                except Exception:
                    return "break"
                if self._overlay.get("kind") == "source":
                    uris = (self._overlay.get("entry") or {}).get("uris") or []
                    if uris:
                        self._overlay["sel"] = int(clamp(index, 0, len(uris) - 1))
                        self._draw()
            elif target.startswith("ov_dl:"):
                index = int(target.split(":", 1)[1])
                entry = self._overlay.get("entry") or {}
                uris = entry.get("uris") or []
                if 0 <= index < len(uris):
                    self._trigger_source_uri(entry, uris[index], "primary")
            elif target.startswith("ov_open:"):
                index = int(target.split(":", 1)[1])
                entry = self._overlay.get("entry") or {}
                uris = entry.get("uris") or []
                if 0 <= index < len(uris):
                    self._trigger_source_uri(entry, uris[index], "open")
            elif target.startswith("ov_connect:"):
                index = int(target.split(":", 1)[1])
                entry = self._overlay.get("entry") or {}
                uris = entry.get("uris") or []
                if 0 <= index < len(uris):
                    self._trigger_source_uri(entry, uris[index], "primary")
            elif target.startswith("ov_copy:"):
                index = int(target.split(":", 1)[1])
                entry = self._overlay.get("entry") or {}
                uris = entry.get("uris") or []
                if 0 <= index < len(uris):
                    self._trigger_source_uri(entry, uris[index], "copy")
            return "break"

        if target == "btn_exit" or target == "nav:exit":
            self.close()
            return "break"
        if target == "nav:home" or target == "crumb_home":
            self._set_view("home")
            return "break"
        if target == "nav:library":
            self._set_view("library")
            return "break"
        if target == "nav:downloads":
            self._set_view("downloads")
            return "break"
        if target.startswith("dl:"):
            try:
                index = int(target.split(":", 1)[1])
            except Exception:
                return "break"
            if 0 <= index < len(self._downloads):
                self._dl_index = index
                self._update_downloads_scroll_target()
                self._start_scroll_animation()
                self._draw()
            return "break"
        if target == "btn_primary":
            if self._view == "library":
                self._primary_action()
            else:
                self._home_primary_action()
            return "break"
        if target == "btn_secondary":
            self._details_action()
            return "break"
        if target == "btn_fav":
            self._favorite_action()
            return "break"
        if target.startswith("rowleft:") or target.startswith("rowright:"):
            parts = target.split(":", 1)
            direction = parts[0]
            key = parts[1]
            items = self._row_items(key)
            if items and self._home_metrics is not None:
                step = (self._home_metrics["poster_w"] + self._home_metrics["poster_gap"]) * 2
                limit = max_row_scroll(self._home_metrics, len(items))
                delta = -step if direction == "rowleft" else step
                self._row_target[key] = float(clamp(self._row_target.get(key, 0.0) + delta, 0, limit))
                self._start_scroll_animation()
            return "break"
        if target.startswith("poster:"):
            parts = target.split(":")
            if len(parts) == 3:
                key = parts[1]
                try:
                    index = int(parts[2])
                except Exception:
                    return "break"
                items = self._row_items(key)
                if items and 0 <= index < len(items):
                    if key in self._home_rows:
                        self._home_row_index = self._home_rows.index(key)
                    self._home_sel[key] = index
                    self._sync_targets(animate=True)
                    self._draw()
            return "break"
        if target.startswith("tile:"):
            try:
                index = int(target.split(":", 1)[1])
            except Exception:
                return "break"
            if 0 <= index < len(self._games):
                if index != self._lib_index:
                    self._lib_index = index
                    if self._lib_metrics is not None:
                        self._lib_target = scroll_target_for_index(
                            self._lib_scroll, self._lib_index, self._lib_metrics, len(self._games)
                        )
                        self._start_scroll_animation()
                    self._draw()
            return "break"
        return "break"

    def _on_double_click(self, event):
        target = self._click_target(event.x, event.y)
        if not target or self._overlay:
            return "break"
        if target.startswith("dl:"):
            try:
                index = int(target.split(":", 1)[1])
            except Exception:
                return "break"
            if 0 <= index < len(self._downloads):
                self._dl_index = index
                self._downloads_primary()
            return "break"
        if target.startswith("poster:"):
            parts = target.split(":")
            if len(parts) == 3:
                key = parts[1]
                try:
                    index = int(parts[2])
                except Exception:
                    return "break"
                items = self._row_items(key)
                if items and 0 <= index < len(items):
                    self._home_row_index = self._home_rows.index(key) if key in self._home_rows else self._home_row_index
                    self._home_sel[key] = index
                    self._sync_targets(animate=False)
                    self._draw()
                    self._home_primary_action()
        elif target.startswith("tile:"):
            try:
                index = int(target.split(":", 1)[1])
            except Exception:
                return "break"
            if 0 <= index < len(self._games):
                self._lib_index = index
                self._draw()
                game = self._games[index]
                self._launch_game(game)
        elif target.startswith("ov_row:"):
            self._trigger_source_selected()
        return "break"

    def _on_wheel(self, event):
        self._mark_activity()
        if self._overlay or self._home_metrics is None:
            return "break"
        delta = -1 if event.delta > 0 else 1
        if self._view == "downloads":
            self._downloads_move("up" if delta < 0 else "down")
            return "break"
        if self._view == "library":
            step = self._lib_metrics["row_h"] * 0.8 if self._lib_metrics else 80
        else:
            step = self._home_metrics["row_h"] * 0.8
        self._scroll_by(delta * step)
        return "break"

    # ------------------------------------------------------------------ таймеры
    def _schedule_pulse(self):
        if self._closed:
            return
        self._pulse_job = self.after(450, self._pulse_tick)

    def _pulse_tick(self):
        if self._closed:
            return
        self._pulse_on = not self._pulse_on
        try:
            self.canvas.itemconfigure("focusring", outline=C.accent_hover if self._pulse_on else C.accent)
        except Exception:
            pass
        self._schedule_pulse()

    def _schedule_clock(self):
        if self._closed:
            return
        self._clock_job = self.after(1000, self._clock_tick)

    def _clock_tick(self):
        if self._closed:
            return
        text = time.strftime("%H:%M")
        if text != self._clock_text:
            self._clock_text = text
            try:
                self.canvas.itemconfigure("clock", text=text)
            except Exception:
                pass
        self._schedule_clock()

    def _schedule_refresh(self):
        if self._closed:
            return
        self._refresh_job = self.after(900, self._refresh_tick)

    def _refresh_tick(self):
        if self._closed:
            return
        try:
            self._apply_data(force=False)
        except Exception:
            pass
        try:
            if self._reload_downloads(force=False) and self._view == "downloads":
                self._update_downloads_scroll_target()
                self._start_scroll_animation()
                self._draw()
        except Exception:
            pass
        self._schedule_refresh()

    def _schedule_cursor(self):
        if self._closed:
            return
        self._cursor_job = self.after(400, self._cursor_tick)

    def _cursor_tick(self):
        if self._closed:
            return
        if (not self._cursor_hidden and self._hover_tag is None
                and time.monotonic() - self._last_activity > 2.5):
            try:
                self.canvas.configure(cursor="none")
                self._cursor_hidden = True
            except Exception:
                pass
        self._schedule_cursor()

    def _schedule_gamepad(self):
        if self._closed or not self._pad.available:
            return
        delay = 40 if self._pad.connected else 350
        self._pad_job = self.after(delay, self._poll_gamepad)

    def _poll_gamepad(self):
        if self._closed:
            return
        was_connected = self._pad.connected
        try:
            actions = self._pad.poll_actions()
        except Exception:
            actions = []
        if self._pad.connected != was_connected:
            self._draw()
        if actions:
            self._mark_activity()
        for action in actions:
            if self._closed:
                return
            self._handle_key_action(action)
        self._schedule_gamepad()
