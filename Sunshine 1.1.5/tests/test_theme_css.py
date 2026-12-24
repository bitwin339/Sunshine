# -*- coding: utf-8 -*-
"""Тесты CSS-тем в стиле Hydra (theme_css)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import theme, theme_css  # noqa: E402
from sunshine.theme import C  # noqa: E402


class FakeStore(object):
    def __init__(self, code="", enabled=True):
        self.code = code
        self.settings = {"custom_css_enabled": enabled}

    def load_custom_css(self):
        return self.code


class ThemeCssTests(unittest.TestCase):
    def tearDown(self):
        theme.reset_defaults()

    def test_parse_color(self):
        self.assertEqual(theme_css.parse_color("#abc"), "#aabbcc")
        self.assertEqual(theme_css.parse_color("#FF0000"), "#ff0000")
        self.assertEqual(theme_css.parse_color("rgb(255, 0, 128)"), "#ff0080")
        self.assertEqual(theme_css.parse_color("white"), "#ffffff")
        self.assertEqual(theme_css.parse_color("#101014"), "#101014")
        self.assertEqual(theme_css.parse_color("rgba(0, 0, 0, 0.5)", "#ffffff"), "#808080")
        self.assertIsNone(theme_css.parse_color("url(image.png) no-repeat"))
        self.assertIsNone(theme_css.parse_color(""))
        self.assertEqual(theme_css.parse_radius("14px"), 14)
        self.assertEqual(theme_css.parse_radius("100px"), 40)
        self.assertIsNone(theme_css.parse_radius("none"))
        self.assertEqual(theme_css.parse_font_family('"Tahoma", sans-serif'), "Tahoma")

    def test_hydra_selectors_and_vars(self):
        css = """
        :root {
          --my-accent: #abcdef;
          --accent-hover: var(--my-accent);
          --bg: var(--missing, #020202);
          --radius-card: 16px;
          --font-family: "Tahoma";
        }
        body { background: var(--bg); color: var(--nope, #fefefe) !important; }
        .sidebar { background: #000000; }
        .sidebar__menu-item--active { background: #222222; }
        .header__search { background-color: #333333; border-color: #444444; }
        .button--primary { background-color: #ff0000; color: #00ff00; border-radius: 14px; }
        .button--outline { background-color: #101010; }
        .button--outline:hover { background-color: #151515; }
        .button--danger { background-color: #200000; color: #ff0000; }
        .game-card { background-color: #0a0b0c; border-radius: 11px; }
        .container__content .button--outline { background-color: #202020; }
        .unknown-block { color: #ffffff; }
        """
        result = theme_css.apply_css(css)
        self.assertTrue(result["ok"], result)
        self.assertEqual(C.bg, "#020202")
        self.assertEqual(C.text, "#fefefe")
        self.assertEqual(theme.FONT_FAMILY, "Tahoma")
        self.assertEqual(C.accent_hover, "#abcdef")
        self.assertEqual(C.accent, "#ff0000")
        self.assertEqual(C.sidebar, "#000000")
        self.assertEqual(C.card_hover, "#222222")
        self.assertEqual(C.panel, "#333333")
        self.assertEqual(C.border, "#444444")
        self.assertEqual(C.accent_text, "#00ff00")
        self.assertEqual(C.radius_button, 14)
        self.assertEqual(C.radius_card, 11)
        self.assertEqual(C.button_secondary, "#202020")
        self.assertEqual(C.button_danger, "#200000")
        self.assertEqual(C.card, "#0a0b0c")
        self.assertGreater(result["ignored"], 0)
        self.assertGreater(result["applied"], 10)

    def test_example_css(self):
        result = theme_css.apply_css(theme_css.EXAMPLE_CSS)
        self.assertTrue(result["ok"], result)
        self.assertEqual(C.bg, "#101014")
        self.assertEqual(C.sidebar, "#0a0a0d")
        self.assertEqual(C.accent, "#a855f7")
        self.assertEqual(C.accent_text, "#12061f")
        self.assertEqual(C.radius_card, 20)
        self.assertIn("Применено", result["message"])
        # после сброса — стандартная палитра Hydra
        theme.reset_defaults()
        self.assertEqual(C.bg, theme.DEFAULT_PALETTE["bg"])
        self.assertEqual(theme.FONT_FAMILY, theme.DEFAULT_FONT_FAMILY)

    def test_invalid_css_resets_theme(self):
        theme_css.apply_css("body { background: #010101; }")
        self.assertEqual(C.bg, "#010101")
        result = theme_css.apply_css("body { background: #111111;")
        self.assertFalse(result["ok"])
        self.assertTrue(result["errors"])
        self.assertIn("Ошибка CSS", result["message"])
        self.assertEqual(C.bg, theme.DEFAULT_PALETTE["bg"])

    def test_unsupported_properties_ignored(self):
        result = theme_css.apply_css("body { backdrop-filter: blur(8px); }")
        self.assertTrue(result["ok"])
        self.assertEqual(result["applied"], 0)
        self.assertEqual(result["ignored"], 1)

    def test_apply_custom_css_file(self):
        theme_css.apply_custom_css_file(FakeStore("body { background: #010203; }", True))
        self.assertEqual(C.bg, "#010203")
        res = theme_css.apply_custom_css_file(FakeStore("body { background: #010203; }", False))
        self.assertEqual(C.bg, theme.DEFAULT_PALETTE["bg"])
        self.assertIn("выключен", res["message"])
        res = theme_css.apply_custom_css_file(FakeStore("", True))
        self.assertIn("Стандартная тема Hydra", res["message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
