"""Тема Sunshine Launcher 1.1.5 в стиле Windows 11 Fluent Design."""

from tkinter import ttk


class C:
    """Тёмная палитра Windows 11 (Mica Dark) с акцентом #60CDFF."""

    bg = "#1c1c1c"            # фон окна (Mica Dark)
    sidebar = "#202020"       # боковая панель
    panel = "#2d2d2d"         # поля ввода
    card = "#272727"          # карточки
    card_alt = "#333333"      # вторичные плашки / обложки-заглушки
    card_hover = "#323232"    # hover карточек
    border = "#3d3d3d"        # тонкие границы
    border_light = "#4a4a4a"
    accent = "#60cdff"        # системный акцент Windows 11 (тёмная тема)
    accent_hover = "#7ad7ff"
    accent_pressed = "#4db8e8"
    accent_soft = "#1b3a4a"   # мягкая акцентная подложка
    accent_text = "#061a24"   # текст на акцентной кнопке
    text = "#ffffff"
    muted = "#b0b0b0"
    dim = "#7c7c7c"
    green = "#6ccb5f"
    red = "#ff6b6b"
    yellow = "#fce100"
    blue = "#60cdff"
    white = "#ffffff"


FONT_FAMILY = "Segoe UI"


def font(size=10, weight="normal"):
    """Кортеж шрифта для Tkinter (Segoe UI есть в Windows 7+)."""
    return (FONT_FAMILY, size, weight)


def init_styles(root):
    """Стили ttk: тонкий скроллбар и Fluent-подобный выпадающий список."""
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
        arrowcolor=C.bg,
        arrowsize=1,
        relief="flat",
        width=8,
    )
    style.map(
        "Sunshine.Vertical.TScrollbar",
        background=[("active", C.dim), ("pressed", C.accent)],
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
        padding=6,
        relief="flat",
        arrowsize=13,
    )
    style.map(
        "Sunshine.TCombobox",
        fieldbackground=[("readonly", C.panel), ("disabled", C.panel)],
        foreground=[("readonly", C.text), ("disabled", C.dim)],
        selectbackground=[("readonly", C.panel)],
        selectforeground=[("readonly", C.text)],
        bordercolor=[("focus", C.accent), ("active", C.border_light)],
        arrowcolor=[("active", C.text)],
    )
    root.option_add("*TCombobox*Listbox.background", C.card)
    root.option_add("*TCombobox*Listbox.foreground", C.text)
    root.option_add("*TCombobox*Listbox.selectBackground", C.accent)
    root.option_add("*TCombobox*Listbox.selectForeground", C.accent_text)
    root.option_add("*TCombobox*Listbox.font", font(10))
    return style
