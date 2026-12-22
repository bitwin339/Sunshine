# -*- coding: utf-8 -*-
"""Тесты поиска обложек Steam для страницы «Каталог»."""

import os
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import cover_service  # noqa: E402


class CleanTitleTests(unittest.TestCase):
    def test_cleans_repack_titles(self):
        cases = {
            "Field of Glory: Kingdoms – Complete Bundle, v1.0.6 + Rajas and Tribes DLC": "Field of Glory: Kingdoms",
            "The Precinct Free Download (v1.4.18262)": "The Precinct",
            "Cubic Odyssey 1.0.1.15": "Cubic Odyssey",
            "Operation Flashpoint: Red River [v 1.02] (2011) PC | Repack": "Operation Flashpoint: Red River",
            "[DL] God of War: Ragnarök (Ragnarok) [P] [RUS + ENG + 22 / R]": "God of War: Ragnarök",
            "The Battle for Wesnoth": "The Battle for Wesnoth",
            "0 A.D.": "0 A.D.",
            "Left 4 Dead 2": "Left 4 Dead 2",
            "Cyberpunk 2077": "Cyberpunk 2077",
        }
        for raw, expected in cases.items():
            self.assertEqual(cover_service.clean_game_title(raw), expected, raw)
        self.assertEqual(cover_service.clean_game_title(""), "")
        self.assertEqual(cover_service.clean_game_title(None), "")

    def test_pick_best_appid(self):
        items = [
            {"type": "app", "id": 10, "name": "Cyberpunk 2077: Phantom Liberty"},
            {"type": "app", "id": 20, "name": "Cyberpunk 2077"},
            {"type": "app", "id": 30, "name": "Cyberpunk 2077 REDmod"},
            {"type": "dlc", "id": 40, "name": "Cyberpunk 2077"},
        ]
        self.assertEqual(cover_service.pick_best_appid("Cyberpunk 2077", items), 20)
        demo_items = [
            {"type": "app", "id": 1, "name": "The Precinct Demo"},
            {"type": "app", "id": 2, "name": "The Precinct"},
            {"type": "app", "id": 3, "name": "The Precinct Soundtrack"},
        ]
        self.assertEqual(cover_service.pick_best_appid("The Precinct Free Download", demo_items), 2)
        dlc_items = [
            {"type": "app", "id": 100, "name": "Field of Glory: Kingdoms - Rajas and Tribes"},
            {"type": "app", "id": 101, "name": "Field of Glory: Kingdoms"},
        ]
        self.assertEqual(cover_service.pick_best_appid("Field of Glory: Kingdoms – Complete Bundle", dlc_items), 101)
        self.assertEqual(cover_service.pick_best_appid("Something", []), 0)
        self.assertEqual(cover_service.pick_best_appid("", items), 0)
        self.assertEqual(cover_service.pick_best_appid("Cyberpunk", [{"type": "app", "id": 50, "name": "Totally Different"}]), 0)


class SteamCoverServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cover_svc_")
        self.service = cover_service.SteamCoverService(None, self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_disk_cache_peek(self):
        key = self.service._key("Test Game")
        self.assertTrue(key)
        self.assertIsNone(self.service.peek("Test Game"))
        self.service.map[key] = {"appid": 777, "name": "Test Game", "ts": time.time()}
        self.service._save_map()
        cover_dir = os.path.join(self.tmp, "catalog_covers")
        os.makedirs(cover_dir, exist_ok=True)
        with open(os.path.join(cover_dir, "777.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8FAKEJPEG\xff\xd9")
        self.assertEqual(self.service.peek("Test Game"), b"\xff\xd8FAKEJPEG\xff\xd9")
        fresh = cover_service.SteamCoverService(None, self.tmp)
        self.assertEqual(fresh.peek("Test Game"), b"\xff\xd8FAKEJPEG\xff\xd9")
        self.service.map[self.service._key("Missing Game")] = {"appid": 0, "ts": time.time()}
        self.service._save_map()
        self.assertIsNone(self.service.peek("Missing Game"))

    def test_resolve_caches_appid(self):
        calls = {"search": 0, "cover": 0}

        def fake_search(query):
            calls["search"] += 1
            return 4242, "Found Name"

        def fake_cover(appid):
            calls["cover"] += 1
            return b"COVER" if appid == 4242 else None

        service = self.service
        service._search_appid = fake_search
        service._load_or_download_cover = fake_cover
        key = service._key("Found Game")
        self.assertEqual(service._resolve(key, "Found Game"), b"COVER")
        self.assertEqual(service._resolve(key, "Found Game"), b"COVER")
        # второй раз appid берётся из кэша, поиск в Steam не повторяется
        self.assertEqual(calls["search"], 1)
        self.assertEqual(calls["cover"], 2)

    def test_resolve_not_found(self):
        service = self.service
        service._search_appid = lambda query: (0, "")
        self.assertIsNone(service._resolve(service._key("No Such Game"), "No Such Game"))
        self.assertEqual(service.map[service._key("No Such Game")]["appid"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
