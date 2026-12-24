# -*- coding: utf-8 -*-
"""Мини-движок пользовательских CSS-тем в стиле Hydra для Tkinter-интерфейса.

Поддерживается разумное подмножество CSS, которого хватает для тем Hydra:
- :root { --переменная: значение; } и var(--переменная[, запасное]);
- селекторы Hydra: html, body, #root, .sidebar, .sidebar__menu-item,
  .sidebar__menu-item--active, .title-bar, .header__search,
  .text-field-container__text-field--dark/--primary, .container__content,
  .button--primary/--outline/--dark/--danger/--success, .game-card, .game-item,
  .library-game-card__wrapper, .game-details__hero, .hero-panel,
  .settings__content, .modal, .toast и др.;
- свойства: background, background-color, color, border-color, border,
  border-radius, font-family; !important принимается;
- цвета: #rgb, #rrggbb, #rrggbbaa, rgb()/rgba(), основные имена цветов.

Градиенты, url(), blur, анимации и вложенные селекторы в Tk не поддерживаются —
такие объявления пропускаются.
"""

import re

from . import theme
from .theme import C

COLOR_VARS = {
    "--bg": "bg",
    "--background": "bg",
    "--background-color": "bg",
    "--sidebar": "sidebar",
    "--dark-background-color": "sidebar",
    "--titlebar": "titlebar",
    "--title-bar": "titlebar",
    "--panel": "panel",
    "--card": "card",
    "--card-alt": "card_alt",
    "--card-hover": "card_hover",
    "--border": "border",
    "--border-color": "border",
    "--border-light": "border_light",
    "--accent": "accent",
    "--brand-teal": "accent",
    "--accent-hover": "accent_hover",
    "--accent-pressed": "accent_pressed",
    "--accent-soft": "accent_soft",
    "--accent-text": "accent_text",
    "--text": "text",
    "--body-color": "text",
    "--muted-color": "text",
    "--muted": "muted",
    "--muted-text": "muted",
    "--subtle-color": "muted",
    "--dim": "dim",
    "--green": "green",
    "--success-color": "green",
    "--red": "red",
    "--error-color": "red",
    "--yellow": "yellow",
    "--warning-color": "yellow",
    "--blue": "blue",
    "--brand-blue": "blue",
    "--button-secondary": "button_secondary",
    "--button-secondary-hover": "button_secondary_hover",
    "--button-danger": "button_danger",
    "--button-danger-hover": "button_danger_hover",
    "--button-success": "button_success",
    "--button-success-hover": "button_success_hover",
    "--radius-button": "radius_button",
    "--radius-input": "radius_input",
    "--radius-card": "radius_card",
}

SELECTOR_TARGETS = {
    "html": "body",
    "body": "body",
    "#root": "body",
    ".sidebar": "sidebar",
    ".sidebar__menu-item": "sidebar_item",
    ".sidebar__menu-item--active": "sidebar_item_active",
    ".title-bar": "titlebar",
    ".title-bar__brand": "titlebar",
    ".header__search": "input",
    ".text-field-container__text-field--dark": "input",
    ".text-field-container__text-field--primary": "input",
    ".text-field": "input",
    ".input": "input",
    ".entry": "input",
    ".container__content": "content",
    ".settings__content": "content",
    ".button--primary": "button_primary",
    ".button--outline": "button_outline",
    ".button--dark": "button_outline",
    ".button--secondary": "button_outline",
    ".button--danger": "button_danger",
    ".button--success": "button_success",
    ".button--blue": "button_blue",
    ".game-card": "card",
    ".game-item": "card",
    ".library-game-card__wrapper": "card",
    ".game-details__hero": "card",
    ".hero-panel": "card",
    ".dropdown-menu__item": "card",
    ".context-menu__item": "card",
    ".toast": "card",
    ".modal": "modal",
    ".dialog": "modal",
    ".badge": "badge",
    ".tag": "badge",
}

_TARGET_COLORS = {
    "body": {"bg": "bg", "color": "text"},
    "sidebar": {"bg": "sidebar", "color": "muted", "border": "border"},
    "sidebar_item": {"bg": "sidebar", "color": "muted"},
    "sidebar_item_active": {"bg": "card_hover", "color": "text"},
    "titlebar": {"bg": "titlebar", "color": "text", "border": "border"},
    "input": {"bg": "panel", "color": "text", "border": "border"},
    "content": {"bg": "bg", "color": "text"},
    "button_primary": {"bg": "accent", "color": "accent_text", "border": "accent"},
    "button_outline": {"bg": "button_secondary", "color": "text", "border": "border_light"},
    "button_danger": {"bg": "button_danger", "color": "red", "border": "border"},
    "button_success": {"bg": "button_success", "color": "green", "border": "border"},
    "button_blue": {"bg": "blue_soft", "color": "blue", "border": "border"},
    "card": {"bg": "card", "color": "text", "border": "border"},
    "modal": {"bg": "bg", "color": "text", "border": "border"},
    "badge": {"bg": "accent_soft", "color": "accent", "border": "border"},
}

_NAMED_COLORS = {
    "white": "#ffffff",
    "black": "#000000",
    "red": "#ff0000",
    "green": "#008000",
    "blue": "#0000ff",
    "yellow": "#ffff00",
    "gray": "#808080",
    "grey": "#808080",
    "orange": "#ffa500",
    "purple": "#800080",
    "pink": "#ffc0cb",
    "cyan": "#00ffff",
    "teal": "#008080",
}

_COLOR_TOKEN_RE = re.compile(
    r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|"
    r"\b(?:white|black|red|green|blue|yellow|gray|grey|orange|purple|pink|cyan|teal)\b",
    re.IGNORECASE,
)
_VAR_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)")

EXAMPLE_CSS = '''/* Пример CSS-темы в стиле Hydra для Sunshine Launcher.
   Меняйте цвета, шрифт и радиусы — интерфейс перестроится после «Применить CSS». */
:root {
  --bg: #101014;
  --sidebar: #0a0a0d;
  --panel: #17171c;
  --card: #16161b;
  --card-alt: #22222a;
  --card-hover: #2b2b35;
  --border: #2a2a33;
  --text: #f0f1f7;
  --muted: #9799a6;
  --dim: #6a6c78;
  --accent: #a855f7;
  --accent-hover: #b975ff;
  --accent-soft: #2a1840;
  --accent-text: #12061f;
  --yellow: #ffc107;
  --radius-button: 10px;
  --radius-input: 10px;
  --radius-card: 20px;
  --font-family: "Segoe UI";
}

body { background: var(--bg); color: var(--text); }
.sidebar { background: var(--sidebar); color: var(--muted); }
.sidebar__menu-item--active { background: var(--card-hover); color: #ffffff; }
.title-bar { background: var(--sidebar); }
.header__search, .text-field-container__text-field--dark {
  background-color: var(--panel);
  border-color: var(--border);
  color: var(--text);
}
.container__content { background: var(--bg); }
.button--primary { background-color: var(--accent); color: var(--accent-text); }
.button--outline { background-color: var(--card-alt); color: var(--text); }
.button--danger { background-color: #3a1820; color: #ff6b81; }
.game-card, .game-item, .library-game-card__wrapper {
  background-color: var(--card);
  border-color: var(--border);
  border-radius: var(--radius-card);
}
'''


def _strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css or "", flags=re.S)


def _parse_blocks(css):
    blocks = []
    errors = []
    i = 0
    n = len(css)
    while i < n:
        while i < n and css[i] in " \t\r\n;":
            i += 1
        if i >= n:
            break
        start = i
        while i < n and css[i] not in "{;":
            i += 1
        if i >= n:
            rest = css[start:].strip()
            if rest:
                errors.append("строка {}: не найдено «{{»".format(css[:start].count("\n") + 1))
            break
        if css[i] == ";":
            i += 1
            continue
        selector = css[start:i].strip()
        line = css[:start].count("\n") + 1
        depth = 1
        j = i + 1
        while j < n and depth:
            ch = css[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        if depth:
            errors.append("строка {}: не закрыта «}}»".format(line))
            break
        body = css[i + 1:j - 1]
        i = j
        if selector:
            blocks.append((selector, body, line))
    return blocks, errors


def _split_declarations(body):
    parts = []
    buf = []
    depth = 0
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == ";" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        parts.append("".join(buf))
    result = []
    for part in parts:
        if ":" not in part:
            continue
        prop, value = part.split(":", 1)
        prop = prop.strip().lower()
        value = re.sub(r"\s*!important\s*$", "", value.strip(), flags=re.I).strip()
        if prop and value:
            result.append((prop, value))
    return result


def _resolve_vars(value, variables, depth=0):
    if not value or "var(" not in value or depth > 8:
        return value

    def repl(match):
        name = match.group(1)
        fallback = match.group(2)
        if name in variables:
            return _resolve_vars(variables[name], variables, depth + 1)
        if fallback is not None:
            return _resolve_vars(fallback.strip(), variables, depth + 1)
        return match.group(0)

    return _VAR_RE.sub(repl, value)


def _hex_to_rgb(hex_color):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _blend(rgb, alpha, base):
    try:
        br, bg_, bb = _hex_to_rgb(base)
    except Exception:
        br, bg_, bb = 18, 18, 18
    return _rgb_to_hex((
        rgb[0] * alpha + br * (1 - alpha),
        rgb[1] * alpha + bg_ * (1 - alpha),
        rgb[2] * alpha + bb * (1 - alpha),
    ))


def parse_color(value, base="#121212"):
    """Возвращает цвет #rrggbb из CSS-значения или None."""
    text = (value or "").strip()
    if not text:
        return None
    match = _COLOR_TOKEN_RE.search(text)
    if not match:
        return None
    token = match.group(0).strip()
    low = token.lower()
    if low in _NAMED_COLORS:
        return _NAMED_COLORS[low]
    if token.startswith("#"):
        h = token[1:]
        if len(h) in (3, 4):
            if len(h) == 4:
                alpha = int(h[3] * 2, 16) / 255.0
                return _blend(_hex_to_rgb("#" + h[:3]), alpha, base)
            return "#" + "".join(ch * 2 for ch in h).lower()
        if len(h) == 6:
            return token.lower()
        if len(h) == 8:
            alpha = int(h[6:8], 16) / 255.0
            return _blend(_hex_to_rgb("#" + h[:6]), alpha, base)
        return None
    if low.startswith("rgb"):
        nums = re.findall(r"[-+]?\d*\.?\d+%?", token)
        if len(nums) >= 3:
            vals = []
            for part in nums[:3]:
                try:
                    vals.append(float(part[:-1]) * 2.55 if part.endswith("%") else float(part))
                except Exception:
                    vals.append(0.0)
            alpha = 1.0
            if len(nums) >= 4:
                try:
                    a = nums[3]
                    alpha = float(a[:-1]) / 100.0 if a.endswith("%") else float(a)
                except Exception:
                    alpha = 1.0
            if alpha < 0.999:
                return _blend(tuple(vals), max(0.0, alpha), base)
            return _rgb_to_hex(vals)
    return None


def parse_radius(value):
    match = re.search(r"(\d+(?:\.\d+)?)", value or "")
    if not match:
        return None
    try:
        return max(0, min(40, int(round(float(match.group(1))))))
    except Exception:
        return None


def parse_font_family(value):
    text = re.sub(r"\s*!important\s*$", "", (value or "").strip(), flags=re.I)
    first = text.split(",")[0].strip().strip("\"'")
    if not first or len(first) > 60:
        return None
    return first


def _target_base(target):
    attr = {
        "body": "bg", "content": "bg", "sidebar": "sidebar", "titlebar": "titlebar",
        "input": "panel", "card": "card", "modal": "card", "badge": "accent_soft",
        "button_primary": "accent", "button_outline": "button_secondary",
        "button_danger": "button_danger", "button_success": "button_success",
        "button_blue": "blue_soft",
    }.get(target)
    return getattr(C, attr, C.bg) if attr else C.bg


def _selector_target(selector):
    sel = (selector or "").strip().lower()
    if not sel or sel.startswith("@"):
        return None
    sel = re.sub(r"::?[a-z-]+(?:\([^)]*\))?", "", sel).strip()
    if sel in SELECTOR_TARGETS:
        return SELECTOR_TARGETS[sel]
    parts = sel.split()
    if parts and parts[-1] in SELECTOR_TARGETS:
        return SELECTOR_TARGETS[parts[-1]]
    return None


def _apply_rule(target, prop, value, variables, result):
    prop = (prop or "").strip().lower()
    if not prop or prop.startswith("--"):
        return False
    resolved = _resolve_vars(value, variables)
    if prop == "font-family":
        family = parse_font_family(resolved)
        if family:
            theme.FONT_FAMILY = family
            result["applied"] += 1
            return True
        result["ignored"] += 1
        return False
    if prop == "border-radius":
        if target == "card":
            attr = "radius_card"
        elif target == "input":
            attr = "radius_input"
        elif target.startswith("button_"):
            attr = "radius_button"
        else:
            attr = None
        if attr:
            radius = parse_radius(resolved)
            if radius is not None:
                setattr(C, attr, radius)
                result["applied"] += 1
                return True
        result["ignored"] += 1
        return False
    if prop in ("background", "background-color", "color", "border-color", "border", "outline-color"):
        rules = _TARGET_COLORS.get(target) or {}
        if prop in ("background", "background-color"):
            attr = rules.get("bg")
        elif prop == "color":
            attr = rules.get("color")
        else:
            attr = rules.get("border")
        if attr:
            color = parse_color(resolved, _target_base(target))
            if color:
                setattr(C, attr, color)
                result["applied"] += 1
                return True
        result["ignored"] += 1
        return False
    result["ignored"] += 1
    return False


def apply_css(css_text, base_reset=True):
    """Применяет CSS к палитре/шрифту/радиусам. Возвращает словарь-отчёт."""
    if base_reset:
        theme.reset_defaults()
    result = {"ok": True, "applied": 0, "ignored": 0, "errors": [], "variables": 0, "message": ""}
    text = _strip_comments(css_text or "")
    if not text.strip():
        result["message"] = "CSS пуст — стандартная тема Hydra"
        return result
    blocks, errors = _parse_blocks(text)
    if errors:
        result["ok"] = False
        result["errors"] = errors
        result["message"] = "Ошибка CSS: " + "; ".join(errors[:3])
        return result
    variables = {}
    parsed_blocks = []
    for selector_list, body, _line in blocks:
        selectors = [part.strip() for part in selector_list.split(",") if part.strip()]
        decls = _split_declarations(body)
        parsed_blocks.append((selectors, decls))
        for prop, value in decls:
            if prop.startswith("--"):
                variables[prop] = value
    # переменные :root → палитра
    for name, raw_value in variables.items():
        attr = COLOR_VARS.get(name)
        if attr:
            resolved = _resolve_vars(raw_value, variables)
            color = parse_color(resolved, getattr(C, attr, C.bg))
            if color:
                setattr(C, attr, color)
                result["applied"] += 1
            else:
                result["ignored"] += 1
        elif name == "--font-family":
            family = parse_font_family(_resolve_vars(raw_value, variables))
            if family:
                theme.FONT_FAMILY = family
                result["applied"] += 1
        elif name in ("--radius-button", "--radius-input", "--radius-card"):
            radius = parse_radius(_resolve_vars(raw_value, variables))
            if radius is not None:
                setattr(C, name[2:].replace("-", "_"), radius)
                result["applied"] += 1
    # обычные правила
    for selectors, decls in parsed_blocks:
        for selector in selectors:
            target = _selector_target(selector)
            if target is None:
                result["ignored"] += len([d for d in decls if not d[0].startswith("--")])
                continue
            for prop, value in decls:
                if prop.startswith("--"):
                    continue
                _apply_rule(target, prop, value, variables, result)
    result["variables"] = len(variables)
    if result["applied"] == 0 and result["ignored"] == 0:
        result["message"] = "Стандартная тема Hydra"
    else:
        parts = ["Применено изменений: {}".format(result["applied"])]
        if result["variables"]:
            parts.append("переменных: {}".format(result["variables"]))
        if result["ignored"]:
            parts.append("пропущено: {}".format(result["ignored"]))
        result["message"] = "  ·  ".join(parts)
    return result


def apply_custom_css_file(store):
    """Сбрасывает тему и применяет custom.css из папки данных (если включён)."""
    theme.reset_defaults()
    try:
        settings = getattr(store, "settings", {}) or {}
    except Exception:
        settings = {}
    enabled = bool(settings.get("custom_css_enabled", True))
    try:
        code = store.load_custom_css() if hasattr(store, "load_custom_css") else ""
    except Exception:
        code = ""
    if not enabled:
        return {
            "ok": True, "applied": 0, "ignored": 0, "errors": [], "variables": 0,
            "message": "Пользовательский CSS выключен — стандартная тема Hydra",
        }
    if not (code or "").strip():
        theme.reset_defaults()
        return {
            "ok": True, "applied": 0, "ignored": 0, "errors": [], "variables": 0,
            "message": "Стандартная тема Hydra",
        }
    return apply_css(code, base_reset=False)
