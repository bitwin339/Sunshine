"""Цвета, шрифты и стили интерфейса."""

from tkinter import ttk


class C:
    """Тёмная палитра лаунчера."""

    bg = "#0d0f16"
    sidebar = "#111420"
    panel = "#151927"
    card = "#1a1f30"
    card_alt = "#222840"
    card_hover = "#20263b"
    border = "#272e47"
    accent = "#7b61ff"
    accent_hover = "#6a50ef"
    accent_soft = "#2a2350"
    text = "#f1f3fa"
    muted = "#8d95ad"
    dim = "#5f6780"
    green = "#3ddc97"
    red = "#ff5f7e"
    yellow = "#ffc857"
    blue = "#4cc9f0"
    white = "#ffffff"


FONT_FAMILY = "Segoe UI"


def font(size=10, weight="normal"):
    """Возвращает кортеж шрифта для Tkinter."""
    return (FONT_FAMILY, size, weight)


def init_styles(root):
    """Настраивает ttk-виджеты (скроллбары) под тёмную тему."""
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
    return style
