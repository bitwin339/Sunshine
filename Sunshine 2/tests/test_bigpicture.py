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

    def test_library_view_with_rail_and_topbar(self):
        m = bigpicture.compute_grid(1366 - 78, 768, 1.0, header_h=54, hero_h=0, footer_h=44, left=78)
        self.assertEqual(m["grid_top"], 54)
        self.assertGreaterEqual(m["start_x"], 78)
        self.assertGreater(m["tile_w"], 150)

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


class HomeLayoutTests(unittest.TestCase):
    def test_home_layout_hd(self):
        m = bigpicture.compute_home_layout(1600, 900, min(1600 / 1366.0, 900 / 768.0))
        self.assertGreaterEqual(m["rail_w"], 80)
        self.assertGreater(m["hero_w"], 900)
        self.assertGreater(m["hero_h"], 250)
        self.assertAlmostEqual(m["hero_x"], m["rail_w"] + m["margin"], delta=1)
        self.assertLess(m["hero_y"] + m["hero_h"], m["rows_y"])
        self.assertGreaterEqual(m["poster_w"], 180)
        self.assertGreater(m["poster_h"], m["poster_w"])
        self.assertLess(m["view_bottom"], 900)
        self.assertEqual(m["content_right"], 1600 - m["margin"])

    def test_home_layout_small_does_not_crash(self):
        m = bigpicture.compute_home_layout(640, 480, 0.5)
        self.assertGreaterEqual(m["rail_w"], 50)
        self.assertGreater(m["hero_h"], 100)
        self.assertGreater(m["poster_w"], 80)

    def test_row_scroll_keeps_selected_poster_visible(self):
        m = bigpicture.compute_home_layout(1600, 900, 1.17)
        count = 20
        limit = bigpicture.max_row_scroll(m, count)
        self.assertGreater(limit, 0)
        self.assertEqual(bigpicture.row_scroll_target_for_index(0, 0, m, count), 0.0)
        target = bigpicture.row_scroll_target_for_index(0, count - 1, m, count)
        self.assertGreater(target, 0.0)
        self.assertLessEqual(target, limit)
        # при прокрутке вправо к началу возвращаемся к нулю
        self.assertEqual(bigpicture.row_scroll_target_for_index(target, 0, m, count), 0.0)
        self.assertEqual(bigpicture.max_row_scroll(m, 2), 0)

    def test_page_scroll_for_second_row(self):
        m = bigpicture.compute_home_layout(1600, 900, 1.17)
        self.assertEqual(bigpicture.page_scroll_target_for_row(0, m, 2), 0.0)
        target = bigpicture.page_scroll_target_for_row(1, m, 2)
        self.assertGreater(target, 0.0)
        self.assertLessEqual(target, bigpicture.max_page_scroll(m, 2))
        # строка 1 после прокрутки должна оказаться в видимой области
        row_bottom = m["rows_y"] + m["row_h"] + m["row_head_h"] + m["poster_h"] + m["card_text_h"]
        self.assertLessEqual(row_bottom - target, 900 - m["footer_h"])
        self.assertEqual(bigpicture.max_page_scroll(m, 0), 0)


class BigPictureDownloadsTests(unittest.TestCase):
    def test_downloads_layout(self):
        m = bigpicture.compute_downloads_layout(1600, 900, 1.17, rail_w=91, top_h=63, footer_h=52)
        self.assertEqual(m["content_x"], 91 + m["margin"])
        self.assertGreater(m["content_w"], 1000)
        self.assertEqual(m["row_h"], m["card_h"] + m["gap"])
        self.assertGreater(m["view_h"], 300)
        small = bigpicture.compute_downloads_layout(640, 480, 0.5, 50, 40, 36)
        self.assertGreater(small["view_h"], 0)

    def test_format_bytes(self):
        self.assertEqual(bigpicture.format_bytes(0), "0 Б")
        self.assertEqual(bigpicture.format_bytes(512), "512 Б")
        self.assertEqual(bigpicture.format_bytes(1024 * 1024), "1.0 МБ")
        self.assertEqual(bigpicture.format_bytes(5 * 1024 ** 3), "5.0 ГБ")
        self.assertEqual(bigpicture.format_bytes("bad"), "0 Б")

    def test_download_status_and_meta(self):
        info = bigpicture.BigPictureWindow._download_status_info
        self.assertEqual(info({"status": "finished"})[0], "Завершено")
        self.assertEqual(info({"status": "paused"})[0], "Пауза")
        self.assertEqual(info({"status": "error"})[0], "Ошибка")
        meta = bigpicture.BigPictureWindow._download_meta_text
        text = meta({"status": "downloading", "progress": 0.5, "done_bytes": 5 * 1024 ** 2,
                     "total_bytes": 10 * 1024 ** 2, "download_rate": 1024 ** 2})
        self.assertIn("50%", text)
        self.assertIn("МБ/с", text)
        finished = meta({"status": "finished", "total_bytes": 10 * 1024 ** 2, "game_id": "g1"})
        self.assertIn("игра в библиотеке", finished)
        hint = bigpicture.BigPictureWindow._download_action_hint
        self.assertIn("пауза", hint({"status": "downloading"}))
        self.assertIn("играть", hint({"status": "finished", "game_id": "g1"}))
        self.assertIn("повторить", hint({"status": "error"}))


class GamepadTests(unittest.TestCase):
    def _pad(self):
        pad = bigpicture.GamepadPoller()
        pad.available = True
        return pad

    def test_buttons_edges(self):
        pad = self._pad()
        pad._read = lambda: (0x1000, 0, 0)  # A
        self.assertEqual(pad.poll_actions(now=1.0), ["launch"])
        self.assertEqual(pad.poll_actions(now=1.1), [])
        pad._read = lambda: (0x2000, 0, 0)  # B
        self.assertEqual(pad.poll_actions(now=1.2), ["back"])
        pad._read = lambda: (0x4000, 0, 0)  # X
        self.assertEqual(pad.poll_actions(now=1.3), ["details"])
        pad._read = lambda: (0x8000, 0, 0)  # Y
        self.assertEqual(pad.poll_actions(now=1.4), ["favorite"])
        pad._read = lambda: (0x0010, 0, 0)  # Start
        self.assertEqual(pad.poll_actions(now=1.5), ["toggle"])
        pad._read = lambda: (0x0020, 0, 0)  # Back
        self.assertEqual(pad.poll_actions(now=1.6), ["exit"])
        pad._read = lambda: None
        self.assertEqual(pad.poll_actions(now=1.7), [])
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

    def test_plural_sources(self):
        self.assertEqual(bigpicture.plural_sources(1), "1 источник")
        self.assertEqual(bigpicture.plural_sources(2), "2 источника")
        self.assertEqual(bigpicture.plural_sources(5), "5 источников")
        self.assertEqual(bigpicture.plural_sources(11), "11 источников")
        self.assertEqual(bigpicture.plural_sources(21), "21 источник")
        self.assertEqual(bigpicture.plural_sources(0), "0 источников")

    def test_normalize_title(self):
        self.assertEqual(bigpicture.normalize_title("  The  Battle for Wesnoth "), "the battle for wesnoth")
        self.assertEqual(bigpicture.normalize_title(None), "")

    def test_palette_deterministic(self):
        a = bigpicture._palette_for("0 A.D.")
        b = bigpicture._palette_for("0 A.D.")
        self.assertEqual(a, b)

    def test_bigpicture_window_class_exists(self):
        self.assertTrue(callable(bigpicture.BigPictureWindow))


if __name__ == "__main__":
    unittest.main(verbosity=2)
