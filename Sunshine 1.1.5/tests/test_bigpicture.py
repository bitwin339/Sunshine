# -*- coding: utf-8 -*-
"""Тесты логики режима Big Picture (без запуска полноэкранного окна)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import bigpicture  # noqa: E402


class NavigationTests(unittest.TestCase):
    def test_left_right_bounds(self):
        self.assertEqual(bigpicture.navigate_index(0, 4, 10, "left"), 0)
        self.assertEqual(bigpicture.navigate_index(0, 4, 10, "right"), 1)
        self.assertEqual(bigpicture.navigate_index(3, 4, 10, "right"), 4)
        self.assertEqual(bigpicture.navigate_index(9, 4, 10, "right"), 9)

    def test_up_down_rows(self):
        # cols=4, 10 игр: индексы 0..9
        self.assertEqual(bigpicture.navigate_index(6, 4, 10, "up"), 2)
        self.assertEqual(bigpicture.navigate_index(2, 4, 10, "up"), 2)
        self.assertEqual(bigpicture.navigate_index(5, 4, 10, "down"), 9)
        self.assertEqual(bigpicture.navigate_index(6, 4, 10, "down"), 6)  # неполный последний ряд
        self.assertEqual(bigpicture.navigate_index(9, 4, 10, "down"), 9)

    def test_home_end_and_empty(self):
        self.assertEqual(bigpicture.navigate_index(5, 4, 10, "home"), 0)
        self.assertEqual(bigpicture.navigate_index(5, 4, 10, "end"), 9)
        self.assertEqual(bigpicture.navigate_index(0, 4, 0, "right"), 0)
        self.assertEqual(bigpicture.navigate_index(0, 4, 0, "down"), 0)


class GridMetricsTests(unittest.TestCase):
    def test_hd_ready_layout(self):
        m = bigpicture.compute_grid(1366, 768, 1.0)
        self.assertGreaterEqual(m["cols"], 4)
        self.assertGreaterEqual(m["tile_w"], 200)
        self.assertAlmostEqual(m["cover_h"], int(round(m["tile_w"] * 4 / 3.0)), delta=2)
        self.assertEqual(m["grid_top"], m["header_h"] + m["hero_h"])
        self.assertGreater(m["grid_view_h"], 300)

    def test_full_hd_tiles_larger(self):
        m_hd = bigpicture.compute_grid(1366, 768, 1.0)
        scale = min(1920 / 1366.0, 1080 / 768.0)
        m_fhd = bigpicture.compute_grid(1920, 1080, scale)
        self.assertGreater(m_fhd["tile_w"], m_hd["tile_w"])
        self.assertGreater(m_fhd["cover_h"], m_hd["cover_h"])
        self.assertGreaterEqual(m_fhd["cols"], 4)

    def test_small_window_does_not_crash(self):
        m = bigpicture.compute_grid(640, 480, 0.5)
        self.assertGreaterEqual(m["cols"], 2)
        self.assertGreater(m["tile_w"], 0)
        self.assertGreater(m["grid_view_h"], 0)

    def test_scroll_limits_and_target(self):
        m = bigpicture.compute_grid(1366, 768, 1.0)
        count = 40
        limit = bigpicture.max_scroll_for(m, count)
        self.assertGreater(limit, 0)
        self.assertEqual(bigpicture.scroll_target_for_index(0, 0, m, count), 0.0)
        target = bigpicture.scroll_target_for_index(0, count - 1, m, count)
        self.assertGreater(target, 0.0)
        self.assertLessEqual(target, limit)
        self.assertEqual(bigpicture.max_scroll_for(m, 0), 0)


class GamepadTests(unittest.TestCase):
    def _pad(self):
        pad = bigpicture.GamepadPoller()
        pad.available = True
        return pad

    def test_a_launches_b_exits_with_edge_detection(self):
        pad = self._pad()
        pad._read = lambda: (0x1000, 0, 0)  # A нажата
        self.assertEqual(pad.poll_actions(now=1.0), ["launch"])
        self.assertEqual(pad.poll_actions(now=1.1), [])
        pad._read = lambda: (0x2000, 0, 0)  # B нажата
        self.assertEqual(pad.poll_actions(now=1.2), ["exit"])
        pad._read = lambda: None
        self.assertEqual(pad.poll_actions(now=1.3), [])
        self.assertFalse(pad.connected)

    def test_dpad_and_stick_navigation_with_repeat(self):
        pad = self._pad()
        pad._read = lambda: (0x0002, 0, 0)  # D-pad вниз
        self.assertEqual(pad.poll_actions(now=2.0), ["down"])
        self.assertEqual(pad.poll_actions(now=2.1), [])
        self.assertEqual(pad.poll_actions(now=2.4), ["down"])  # повтор после задержки
        pad._read = lambda: (0, 0, 30000)  # левый стик вверх
        self.assertEqual(pad.poll_actions(now=2.5), ["up"])
        pad._read = lambda: (0, 0, 1000)  # в пределах мёртвой зоны
        self.assertEqual(pad.poll_actions(now=2.6), [])
        pad._read = lambda: (0, 30000, 0)  # стик вправо
        self.assertEqual(pad.poll_actions(now=2.7), ["right"])


class TextAndHelpersTests(unittest.TestCase):
    def test_initials_and_wrap(self):
        self.assertEqual(bigpicture.initials_for_title("The Battle for Wesnoth"), "TB")
        self.assertEqual(bigpicture.initials_for_title("0 A.D."), "0A")
        self.assertEqual(bigpicture.initials_for_title(""), "?")
        lines = bigpicture.wrap_text("Очень длинное название игры для маленькой плитки", ("Segoe UI", 12), 120, 2)
        self.assertLessEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…") or len(lines) < 2)
        self.assertEqual(bigpicture.wrap_text("", ("Segoe UI", 12), 120), [])

    def test_bigpicture_window_class_exists(self):
        self.assertTrue(callable(bigpicture.BigPictureWindow))


if __name__ == "__main__":
    unittest.main(verbosity=2)
