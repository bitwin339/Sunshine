# -*- coding: utf-8 -*-
"""Тесты клиента публичного API официального Hydra Launcher."""

import os
import shutil
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import hydra_api  # noqa: E402


class HydraNormalizeTests(unittest.TestCase):
    def test_normalize_search_edge(self):
        edge = {
            "objectId": "1091500",
            "title": "Cyberpunk 2077",
            "shop": "steam",
            "genres": ["RPG", ""],
            "libraryImageUrl": "https://cdn/header.jpg",
            "releaseYear": 2020,
            "id": "D0d4",
            "stores": [{"shop": "steam", "objectId": "1091500"}, {"shop": "epic", "objectId": "abc"}],
            "deckCompatibility": "verified",
            "downloadSources": ["FitGirl"],
            "searchVector": "should be ignored",
        }
        game = hydra_api.normalize_search_edge(edge)
        self.assertEqual(game["title"], "Cyberpunk 2077")
        self.assertEqual(game["shop"], "steam")
        self.assertEqual(game["object_id"], "1091500")
        self.assertEqual(game["genres"], ["RPG"])
        self.assertEqual(game["image"], "https://cdn/header.jpg")
        self.assertEqual(game["release_year"], 2020)
        self.assertEqual(game["hydra_id"], "D0d4")
        self.assertEqual(game["hydra_url"], "https://hydra.la/game/D0d4")
        self.assertEqual(game["stores"][1], {"shop": "epic", "object_id": "abc"})
        self.assertEqual(game["download_sources"], ["FitGirl"])
        self.assertEqual(hydra_api.normalize_search_edge({"title": ""}), None)
        self.assertEqual(hydra_api.normalize_search_edge(None), None)

    def test_normalize_game_details_and_stats(self):
        data = {
            "objectId": "1091500",
            "shop": "steam",
            "title": "Cyberpunk 2077",
            "developer": "CD PROJEKT RED",
            "publisher": "CD PROJEKT RED",
            "genres": ["RPG"],
            "releaseYear": 2020,
            "releaseDate": "2020-12-09T00:00:00.000Z",
            "coverImageUrl": "https://cdn/cover.jpg",
            "libraryImageUrl": "https://cdn/header.jpg",
            "libraryHeroImageUrl": "https://cdn/hero.jpg",
            "logoImageUrl": "https://cdn/logo.png",
            "iconUrl": "https://cdn/icon.ico",
            "installCount": 718696,
            "achievementCount": 57,
            "achievementsPointsTotal": 88660,
            "averageReviewScore": 5,
            "reviewCount": 932,
            "availableShops": ["steam"],
            "stores": [{"shop": "steam", "objectId": "1091500"}],
        }
        details = hydra_api.normalize_game_details(data)
        self.assertEqual(details["title"], "Cyberpunk 2077")
        self.assertEqual(details["developer"], "CD PROJEKT RED")
        self.assertEqual(details["release_year"], 2020)
        self.assertEqual(details["cover_image"], "https://cdn/cover.jpg")
        self.assertEqual(details["hero_image"], "https://cdn/hero.jpg")
        self.assertEqual(details["install_count"], 718696)
        self.assertEqual(details["average_score"], 5.0)
        stats = hydra_api.normalize_game_stats({
            "playerCount": 278, "downloadCount": 718696, "averageScore": 4.9, "reviewCount": 932,
        })
        self.assertEqual(stats["player_count"], 278)
        self.assertEqual(stats["download_count"], 718696)
        self.assertEqual(stats["average_score"], 4.9)
        self.assertEqual(stats["review_count"], 932)
        self.assertEqual(hydra_api.normalize_game_stats(None)["player_count"], 0)
        assets = hydra_api.normalize_game_assets({"objectId": "1", "libraryHeroImageUrl": "h", "shortUrl": "u"})
        self.assertEqual(assets["hero_image"], "h")
        self.assertEqual(assets["short_url"], "u")
        self.assertEqual(hydra_api.normalize_game_assets(None), {})

    def test_pick_best_catalogue_game(self):
        games = [
            {"title": "Cyberpunk 2077: Phantom Liberty", "shop": "steam", "object_id": "1"},
            {"title": "Cyberpunk 2077", "shop": "steam", "object_id": "2"},
            {"title": "Totally Different", "shop": "steam", "object_id": "3"},
        ]
        best = hydra_api.pick_best_catalogue_game("Cyberpunk 2077", games)
        self.assertEqual(best["object_id"], "2")
        self.assertIsNone(hydra_api.pick_best_catalogue_game("Cyberpunk 2077", games[2:]))


class HydraApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hydra_api_")
        self.api = hydra_api.HydraApi(data_dir=self.tmp)
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_search_catalogue_body_and_cache(self):
        def fake_http(method, path, body=None):
            self.calls.append((method, path, body))
            return {
                "count": 42,
                "edges": [{
                    "objectId": "1091500", "title": "Cyberpunk 2077", "shop": "steam",
                    "genres": ["RPG"], "libraryImageUrl": "https://cdn/header.jpg",
                    "releaseYear": 2020, "id": "D0d4",
                }],
            }

        self.api._http_json = fake_http
        games, count = self.api.search_catalogue("Cyberpunk", take=2)
        self.assertEqual(count, 42)
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0]["title"], "Cyberpunk 2077")
        method, path, body = self.calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/catalogue/search")
        self.assertEqual(body["take"], 5)  # API требует take >= 5
        self.assertEqual(body["title"], "Cyberpunk")
        self.assertEqual(body["sortBy"], "popularity")
        self.assertIn("protondbSupportBadges", body)
        # повторный вызов берётся из памяти — HTTP не вызывается
        self.api.search_catalogue("Cyberpunk", take=2)
        self.assertEqual(len(self.calls), 1)

    def test_game_details_stats_and_disk_cache(self):
        def fake_http(method, path, body=None):
            self.calls.append((method, path))
            if path == "/games/steam/1091500":
                return {"objectId": "1091500", "shop": "steam", "title": "Cyberpunk 2077", "releaseYear": 2020}
            if path == "/games/steam/1091500/stats":
                return {"playerCount": 278, "downloadCount": 1000, "averageScore": 4.9, "reviewCount": 10}
            if path.startswith("/catalogue/search/suggestions"):
                return [{"title": "Cyberpunk 2077", "objectId": "1091500", "shop": "steam", "iconUrl": "i"}]
            raise AssertionError(path)

        self.api._http_json = fake_http
        details = self.api.game_details("steam", "1091500")
        self.assertEqual(details["title"], "Cyberpunk 2077")
        stats = self.api.game_stats("steam", "1091500")
        self.assertEqual(stats["download_count"], 1000)
        suggestions = self.api.suggestions("cyber", limit=3)
        self.assertEqual(suggestions[0]["object_id"], "1091500")
        self.assertEqual(len(self.calls), 3)
        # новый экземпляр видит дисковый кэш и не делает HTTP-запросов
        api2 = hydra_api.HydraApi(data_dir=self.tmp)
        api2._http_json = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
        self.assertEqual(api2.game_details("steam", "1091500")["title"], "Cyberpunk 2077")
        self.assertEqual(api2.game_stats("steam", "1091500")["player_count"], 278)

    def test_find_game_and_errors(self):
        def fake_http(method, path, body=None):
            if path == "/catalogue/search":
                return {"count": 1, "edges": [{
                    "objectId": "1091500", "title": "Cyberpunk 2077", "shop": "steam",
                    "libraryImageUrl": "https://cdn/header.jpg", "id": "D0d4",
                }]}
            if path == "/games/steam/1091500/stats":
                return {"playerCount": 5, "downloadCount": 10, "averageScore": 4.5, "reviewCount": 2}
            raise AssertionError(path)

        self.api._http_json = fake_http
        found = self.api.find_game("Cyberpunk 2077 [v2.1] PC | Repack")
        self.assertEqual(found["hydra_id"], "D0d4")
        self.assertEqual(found["stats"]["download_count"], 10)
        self.assertIsNone(self.api.find_game(""))

        api3 = hydra_api.HydraApi(data_dir=self.tmp)
        def boom(*args, **kwargs):
            raise hydra_api.HydraApiError("Hydra API HTTP 500")
        api3._http_json = boom
        self.assertIsNone(api3.find_game("Some Unknown Game"))
        with self.assertRaises(hydra_api.HydraApiError):
            api3.game_details("steam", "1")
        with self.assertRaises(hydra_api.HydraApiError):
            api3.game_details("steam", "")

    def test_run_async(self):
        import time
        done = threading.Event()
        box = {}

        class DummyWidget(object):
            def __init__(self):
                self.jobs = []

            def after(self, _ms, func):
                self.jobs.append(func)

        widget = DummyWidget()

        def callback(result, error):
            box["result"] = result
            box["error"] = error
            done.set()

        hydra_api.run_async(widget, lambda: 21 * 2, callback, poll_ms=5)
        deadline = time.time() + 3
        while not done.is_set() and time.time() < deadline:
            jobs, widget.jobs = widget.jobs, []
            for job in jobs:
                job()
            time.sleep(0.01)
        self.assertTrue(done.is_set())
        self.assertEqual(box["result"], 42)
        self.assertIsNone(box["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
