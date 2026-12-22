"""Цвета, шрифты и стили интерфейса Sunshine Launcher 2."""

from tkinter import ttk


class C:
    """Тёмная палитра с бирюзовым акцентом (отличается от фиолетовой v1)."""

    bg = "#0b1016"
    sidebar = "#0f161f"
    panel = "#131c27"
    card = "#172230"
    card_alt = "#1f2e40"
    card_hover = "#1d2a3b"
    border = "#27384c"
    border_light = "#3a4f68"
    accent = "#17b8c9"
    accent_hover = "#109aa9"
    accent_pressed = "#0d8795"
    accent_soft = "#0f3a45"
    accent_text = "#04161b"
    text = "#f1f5fa"
    muted = "#8b9bb0"
    dim = "#5e7086"
    green = "#3ddc97"
    red = "#ff5f7e"
    yellow = "#ffc857"
    blue = "#5aa9ff"
    white = "#ffffff"


FONT_FAMILY = "Segoe UI"


def font(size=10, weight="normal"):
    """Возвращает кортеж шрифта для Tkinter."""
    return (FONT_FAMILY, size, weight)


def init_styles(root):
    """Настраивает ttk-виджеты (скроллбары, выпадающие списки) под тёмную тему."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "Sunshine.Vertical.TScrollbar",
        gripcount=0,
        background=C.border,
        darkcolor=C.border,
        lightcolor=C.border,
        troughcolor=C.bg,
        bordercolor=C.bg,
        arrowcolor=C.muted,
        arrowsize=12,
        relief="flat",
    )
    style.map(
        "Sunshine.Vertical.TScrollbar",
        background=[("active", C.dim), ("pressed", C.accent)],
        arrowcolor=[("active", C.text), ("pressed", C.white)],
    )
    style.configure(
        "Sunshine.TCombobox",
        fieldbackground=C.panel,
        background=C.panel,
        foreground=C.text,
        arrowcolor=C.muted,
        bordercolor=C.border,
        lightcolor=C.border,
        darkcolor=C.border,
        selectbackground=C.panel,
        selectforeground=C.text,
        padding=4,
        relief="flat",
    )
    style.map(
        "Sunshine.TCombobox",
        fieldbackground=[("readonly", C.panel), ("disabled", C.panel)],
        foreground=[("readonly", C.text), ("disabled", C.dim)],
        selectbackground=[("readonly", C.panel)],
        selectforeground=[("readonly", C.text)],
        bordercolor=[("focus", C.accent), ("active", C.accent)],
        arrowcolor=[("active", C.text)],
    )
    root.option_add("*TCombobox*Listbox.background", C.panel)
    root.option_add("*TCombobox*Listbox.foreground", C.text)
    root.option_add("*TCombobox*Listbox.selectBackground", C.accent)
    root.option_add("*TCombobox*Listbox.selectForeground", C.white)
    root.option_add("*TCombobox*Listbox.font", font(10))
    return style
