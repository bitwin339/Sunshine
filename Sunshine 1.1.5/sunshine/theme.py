"""Тема Sunshine Launcher в стиле Hydra Launcher: графитовая палитра и бирюзовый акцент."""

from tkinter import ttk


class C:
    """Тёмная графитовая палитра в стиле Hydra Launcher (акцент — фирменный бирюзовый)."""

    bg = "#121212"
    sidebar = "#0d0d0d"
    titlebar = "#0d0d0d"
    panel = "#1b1b1e"
    card = "#1a1a1c"
    card_alt = "#26262a"
    card_hover = "#2c2c31"
    border = "#2a2a2e"
    border_light = "#3d3d43"
    accent = "#16b195"
    accent_hover = "#1fc4a6"
    accent_pressed = "#129780"
    accent_soft = "#123a34"
    accent_text = "#041712"
    text = "#f0f1f7"
    muted = "#9a9ca5"
    dim = "#6d6f78"
    green = "#2ecc8f"
    red = "#e11d48"
    yellow = "#ffc107"
    blue = "#7f9cff"
    white = "#ffffff"
    button_secondary = "#242428"
    button_secondary_hover = "#303035"
    button_danger = "#3a1820"
    button_danger_hover = "#4a1f29"
    button_success = "#15382a"
    button_success_hover = "#1d4a38"
    blue_soft = "#1b294c"
    blue_soft_hover = "#24376a"
    radius_button = 10
    radius_input = 10
    radius_card = 20


DEFAULT_FONT_FAMILY = "Segoe UI"
FONT_FAMILY = DEFAULT_FONT_FAMILY
DEFAULT_PALETTE = {
    "bg": C.bg,
    "sidebar": C.sidebar,
    "titlebar": C.titlebar,
    "panel": C.panel,
    "card": C.card,
    "card_alt": C.card_alt,
    "card_hover": C.card_hover,
    "border": C.border,
    "border_light": C.border_light,
    "accent": C.accent,
    "accent_hover": C.accent_hover,
    "accent_pressed": C.accent_pressed,
    "accent_soft": C.accent_soft,
    "accent_text": C.accent_text,
    "text": C.text,
    "muted": C.muted,
    "dim": C.dim,
    "green": C.green,
    "red": C.red,
    "yellow": C.yellow,
    "blue": C.blue,
    "white": C.white,
    "button_secondary": C.button_secondary,
    "button_secondary_hover": C.button_secondary_hover,
    "button_danger": C.button_danger,
    "button_danger_hover": C.button_danger_hover,
    "button_success": C.button_success,
    "button_success_hover": C.button_success_hover,
    "blue_soft": C.blue_soft,
    "blue_soft_hover": C.blue_soft_hover,
    "radius_button": C.radius_button,
    "radius_input": C.radius_input,
    "radius_card": C.radius_card,
}


def reset_defaults():
    """Сбрасывает палитру, радиусы и шрифт к стандартной теме Hydra."""
    global FONT_FAMILY
    for name, value in DEFAULT_PALETTE.items():
        setattr(C, name, value)
    FONT_FAMILY = DEFAULT_FONT_FAMILY


def font(size=10, weight="normal"):
    """Кортеж шрифта для Tkinter (Segoe UI есть в Windows 7+)."""
    return (FONT_FAMILY, size, weight)


def init_styles(root):
    """Стили ttk: тонкий скроллбар и тёмный выпадающий список в стиле Hydra."""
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
        arrowsize=11,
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
