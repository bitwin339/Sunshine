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

from sunshine import cover_service, game_info  # noqa: E402


class GameInfoTests(unittest.TestCase):
    def test_format_size_gb(self):
        cases = {
            "70 GB": "70 GB",
            "1.5 GB": "1.5 GB",
            "70 ГБ": "70 GB",
            "1,5 GB": "1.5 GB",
            "70000 MB": "68.4 GB",
            "1.5 TB": "1536 GB",
            "512 MB": "0.5 GB",
            "": "",
            "неизвестно": "неизвестно",
        }
        for raw, expected in cases.items():
            self.assertEqual(game_info.format_size_gb(raw), expected, raw)
        self.assertEqual(game_info.format_size_gb(70 * 1024 ** 3), "70 GB")
        self.assertEqual(game_info.format_size_gb(None), "")
        self.assertEqual(game_info.format_size_gb(True), "")

    def test_requirements_html(self):
        html = (
            "<strong>Minimum:</strong><br><ul class=\"bb_ul\">"
            "<li><strong>OS:</strong> Windows 7<br></li>"
            "<li><strong>Storage:</strong> 70 GB available space</li></ul>"
        )
        req = game_info.normalize_requirements({"minimum": html})
        self.assertEqual(req["minimum"], ["OS: Windows 7", "Storage: 70 GB available space"])
        self.assertEqual(req["recommended"], [])
        self.assertEqual(game_info.extract_storage_size(req), "70 GB")
        both = game_info.normalize_requirements(
            "Минимальные: ОС: Windows 7; Рекомендуемые: ОС: Windows 10"
        )
        self.assertEqual(both["minimum"], ["Минимальные: ОС: Windows 7;"])
        self.assertEqual(both["recommended"], ["Рекомендуемые: ОС: Windows 10"])
        rec = game_info.normalize_requirements({
            "minimum": "OS: Windows 7\nRAM: 4 GB",
            "recommended": "OS: Windows 10\nRAM: 8 GB",
        })
        self.assertEqual(rec["minimum"], ["OS: Windows 7", "RAM: 4 GB"])
        self.assertEqual(rec["recommended"], ["OS: Windows 10", "RAM: 8 GB"])
        self.assertEqual(game_info.normalize_requirements(None), {"minimum": [], "recommended": []})
        preview = game_info.requirements_preview({"minimum": ["a", "b", "c"]}, limit=2)
        self.assertEqual(preview, ["a", "b"])
        rich = game_info.requirements_preview({"minimum": [
            "Requires a 64-bit processor and operating system",
            "Additional Notes: SSD",
            "DirectX: Version 12",
            "Graphics: GeForce GTX 1060",
            "Memory: 12 GB RAM",
            "Processor: Core i7-6700",
            "OS: Windows 10",
            "Storage: 70 GB available space",
        ]})
        self.assertEqual(rich, [
            "OS: Windows 10",
            "Processor: Core i7-6700",
            "Memory: 12 GB RAM",
            "Graphics: GeForce GTX 1060",
            "Storage: 70 GB available space",
            "DirectX: Version 12",
        ])

    def test_normalize_screenshots(self):
        shots = game_info.normalize_screenshots([
            "https://example.org/1.jpg",
            {"thumb": "https://example.org/2.jpg"},
            {"path_thumbnail": "https://example.org/t3.jpg", "path_full": "https://example.org/3.jpg"},
            "https://example.org/1.jpg",
        ])
        self.assertEqual(len(shots), 3)
        self.assertEqual(shots[0]["full"], "https://example.org/1.jpg")
        self.assertEqual(shots[1]["full"], "https://example.org/2.jpg")
        self.assertEqual(shots[2]["thumb"], "https://example.org/t3.jpg")
        self.assertEqual(shots[2]["full"], "https://example.org/3.jpg")
        self.assertEqual(game_info.normalize_screenshots(""), [])
        self.assertEqual(game_info.normalize_screenshots(None), [])


class SteamDetailsTests(unittest.TestCase):
    def test_parse_steam_details(self):
        data = {
            "name": "Test Game",
            "short_description": "<p>Короткое описание</p>",
            "genres": [{"description": "Экшен"}, {"description": "RPG"}],
            "release_date": {"date": "10 дек. 2020"},
            "developers": ["CD PROJEKT RED"],
            "screenshots": [
                {"path_thumbnail": "https://cdn/t1.jpg", "path_full": "https://cdn/f1.jpg"},
                {"path_thumbnail": "https://cdn/t2.jpg", "path_full": "https://cdn/f2.jpg"},
            ],
            "pc_requirements": {
                "minimum": "<strong>Minimum:</strong><br><ul><li><strong>OS:</strong> Windows 7</li>"
                           "<li><strong>Storage:</strong> 70 GB available space</li></ul>",
                "recommended": "<strong>Recommended:</strong><br><ul><li><strong>OS:</strong> Windows 10</li></ul>",
            },
        }
        parsed = cover_service.parse_steam_details(1091500, data)
        self.assertEqual(parsed["appid"], 1091500)
        self.assertEqual(parsed["storage"], "70 GB")
        self.assertEqual(parsed["description"], "Короткое описание")
        self.assertEqual(len(parsed["screenshots"]), 2)
        self.assertEqual(parsed["screenshots"][0]["thumb"], "https://cdn/t1.jpg")
        self.assertEqual(parsed["screenshots"][0]["full"], "https://cdn/f1.jpg")
        self.assertEqual(parsed["requirements"]["minimum"], ["OS: Windows 7", "Storage: 70 GB available space"])
        self.assertEqual(parsed["requirements"]["recommended"], ["OS: Windows 10"])
        self.assertEqual(parsed["genres"], ["Экшен", "RPG"])
        self.assertIsNone(cover_service.parse_steam_details(1, None))

    def test_details_service_cache_and_cover_map(self):
        tmp = tempfile.mkdtemp(prefix="details_svc_")
        try:
            cache_dir = os.path.join(tmp, "catalog_covers")
            os.makedirs(cache_dir, exist_ok=True)
            key = cover_service.SteamDetailsService._key("Cyberpunk 2077")
            with open(os.path.join(cache_dir, "map.json"), "w", encoding="utf-8") as fh:
                import json
                json.dump({"version": 1, "titles": {key: {"appid": 1091500, "ts": time.time()}}}, fh)
            service = cover_service.SteamDetailsService(None, tmp)
            calls = {"search": 0, "fetch": 0}

            def fake_search(query):
                calls["search"] += 1
                return 0, ""

            def fake_fetch(appid):
                calls["fetch"] += 1
                return cover_service.parse_steam_details(appid, {
                    "name": "Cyberpunk 2077",
                    "screenshots": [{"path_thumbnail": "https://cdn/t.jpg", "path_full": "https://cdn/f.jpg"}],
                    "pc_requirements": {"minimum": "<ul><li>Storage: 70 GB available space</li></ul>"},
                })

            service._search_appid = fake_search
            service._fetch_details = fake_fetch
            details = service._resolve(key, "Cyberpunk 2077")
            self.assertIsNotNone(details)
            self.assertEqual(details["storage"], "70 GB")
            self.assertEqual(calls["search"], 0)  # appid взят из кэша обложек
            self.assertEqual(calls["fetch"], 1)
            # повторный вызов берёт данные с диска
            again = service._resolve(key, "Cyberpunk 2077")
            self.assertEqual(again["appid"], 1091500)
            self.assertEqual(calls["fetch"], 1)
            # новый экземпляр сервиса видит кэш через peek
            fresh = cover_service.SteamDetailsService(None, tmp)
            peeked = fresh.peek("Cyberpunk 2077")
            self.assertIsNotNone(peeked)
            self.assertEqual(peeked["screenshots"][0]["full"], "https://cdn/f.jpg")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_details_service_search_and_not_found(self):
        tmp = tempfile.mkdtemp(prefix="details_svc2_")
        try:
            service = cover_service.SteamDetailsService(None, tmp)
            service._search_appid = lambda query: (555, "Found")
            service._fetch_details = lambda appid: {"appid": appid, "screenshots": [], "requirements": {"minimum": [], "recommended": []}, "storage": ""}
            key = service._key("Found Game")
            details = service._resolve(key, "Found Game")
            self.assertEqual(details["appid"], 555)
            service2 = cover_service.SteamDetailsService(None, tmp)
            service2._search_appid = lambda query: (0, "")
            self.assertIsNone(service2._resolve(service2._key("No Such Game"), "No Such Game"))
            self.assertEqual(service2.map[service2._key("No Such Game")]["appid"], 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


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
