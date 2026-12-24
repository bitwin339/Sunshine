# -*- coding: utf-8 -*-
"""Тесты встроенного каталога источников Hydra Launcher."""

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import catalog_page, source_catalog, sources  # noqa: E402
from sunshine.storage import LauncherStore  # noqa: E402


class SourceCatalogTests(unittest.TestCase):
    def test_catalog_not_empty_and_unique(self):
        entries = source_catalog.CATALOG
        self.assertGreaterEqual(len(entries), 8)
        ids = [e["id"] for e in entries]
        files = [e["file"] for e in entries]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(files), len(set(files)))
        for entry in entries:
            self.assertTrue(entry["name"])
            self.assertTrue(entry["description"])
            self.assertTrue(entry["file"].endswith(".json"))

    def test_catalog_urls(self):
        entry = [e for e in source_catalog.CATALOG if e["id"] == "fitgirl"][0]
        self.assertEqual(
            source_catalog.catalog_source_url(entry),
            "https://hydralinks.cloud/sources/" + entry["file"],
        )
        self.assertTrue(source_catalog.catalog_mirror_url(entry).startswith(
            "https://raw.githubusercontent.com/voip1337/hydralinks-backup/main/"
        ))

    def test_canonical_source_url(self):
        self.assertEqual(
            source_catalog.canonical_source_url("https://hydralinks.cloud/sources/fitgirl.json"),
            "https://hydralinks.cloud/sources/fitgirl.json",
        )
        self.assertEqual(
            source_catalog.canonical_source_url(
                "https://raw.githubusercontent.com/voip1337/hydralinks-backup/main/fitgirl.json"
            ),
            "https://hydralinks.cloud/sources/fitgirl.json",
        )
        self.assertEqual(
            source_catalog.canonical_source_url(
                "https://cdn.jsdelivr.net/gh/voip1337/hydralinks-backup@main/fitgirl.json"
            ),
            "https://hydralinks.cloud/sources/fitgirl.json",
        )
        self.assertEqual(
            source_catalog.canonical_source_url("https://example.com/custom.json"),
            "https://example.com/custom.json",
        )
        self.assertEqual(source_catalog.canonical_source_url(""), "")

    def test_entry_for_url(self):
        entry = source_catalog.catalog_entry_for_url("https://hydralinks.cloud/sources/xatab.json")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["name"], "Xatab (ByXatab)")
        mirror_entry = source_catalog.catalog_entry_for_url(
            "https://raw.githubusercontent.com/voip1337/hydralinks-backup/main/dodi.json"
        )
        self.assertIsNotNone(mirror_entry)
        self.assertEqual(mirror_entry["id"], "dodi")
        self.assertIsNone(source_catalog.catalog_entry_for_url("https://example.com/other.json"))
        self.assertIsNone(source_catalog.catalog_entry_for_url(""))

    def test_rutracker_dead_url_falls_back_to_mirror(self):
        old_url = "https://raw.githubusercontent.com/KekitU/rutracker-hydra-links/main/all_categories.json"
        self.assertEqual(source_catalog.canonical_source_url(old_url), source_catalog.RUTRACKER_URL)
        entry = source_catalog.catalog_entry_for_url(old_url)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["id"], "rutracker")
        self.assertEqual(source_catalog.catalog_source_url(entry), source_catalog.RUTRACKER_URL)
        mirrors = sources.backup_mirrors(old_url)
        self.assertEqual(mirrors[0], source_catalog.RUTRACKER_URL)
        self.assertTrue(any("jjERKE" in mirror for mirror in mirrors))

    def test_installed_ids_with_mirror(self):
        sources = [
            {"id": "1", "url": "https://raw.githubusercontent.com/voip1337/hydralinks-backup/main/fitgirl.json"},
            {"id": "2", "url": "https://hydralinks.cloud/sources/gog.json"},
            {"id": "3", "url": "https://example.com/custom.json"},
        ]
        installed = source_catalog.catalog_installed_ids(sources)
        self.assertEqual(installed, {"fitgirl", "gog"})
        self.assertEqual(source_catalog.catalog_installed_ids([]), set())
        self.assertEqual(source_catalog.catalog_installed_ids(None), set())


class SourceFeedDetectionTests(unittest.TestCase):
    def test_looks_like_source_feed(self):
        self.assertTrue(sources.looks_like_source_feed("https://hydralinks.cloud/sources/fitgirl.json"))
        self.assertTrue(sources.looks_like_source_feed("https://raw.githubusercontent.com/user/repo/main/all.json"))
        self.assertTrue(sources.looks_like_source_feed("https://cdn.jsdelivr.net/gh/voip1337/hydralinks-backup@main/gog.json"))
        self.assertFalse(sources.looks_like_source_feed("magnet:?xt=urn:btih:" + "a" * 40))
        self.assertFalse(sources.looks_like_source_feed("https://example.org/game.torrent"))
        self.assertFalse(sources.looks_like_source_feed("https://example.org/page"))
        self.assertFalse(sources.looks_like_source_feed(""))

    def test_raw_github_falls_back_to_jsdelivr(self):
        mirrors = sources.backup_mirrors(
            "https://raw.githubusercontent.com/user/repo/main/all_categories.json"
        )
        self.assertEqual(mirrors, ["https://cdn.jsdelivr.net/gh/user/repo@main/all_categories.json"])
        self.assertEqual(sources.backup_mirrors("https://example.org/a.json"), [])


class PlaceholderLibraryTests(unittest.TestCase):
    def test_add_game_without_exe_and_link_later(self):
        tmp = tempfile.mkdtemp(prefix="placeholder_test_")
        try:
            store = LauncherStore(os.path.join(tmp, "data"))
            with self.assertRaises(ValueError):
                store.add_game("No Exe", "")
            catalog_entry = {
                "uris": ["magnet:?xt=urn:btih:" + "a" * 40],
                "sources": ["Demo Source"],
                "file_size": "1.0 GB",
                "upload_date": "2026-12-22",
            }
            game = store.add_game(
                "Catalog Game", "", description="Из каталога", source="catalog",
                allow_missing_exe=True, catalog_entry=catalog_entry,
            )
            self.assertEqual(game["exe"], "")
            self.assertEqual(game["source"], "catalog")
            self.assertEqual(game["catalog_entry"]["uris"], catalog_entry["uris"])
            self.assertEqual(game["catalog_entry"]["sources"], ["Demo Source"])
            exe = os.path.join(tmp, "downloaded.exe")
            updated = store.update_game(game["id"], {"exe": exe, "workdir": ""})
            self.assertEqual(updated["exe"], os.path.abspath(exe))
            reloaded = LauncherStore(os.path.join(tmp, "data"))
            self.assertEqual(reloaded.get_game(game["id"])["exe"], os.path.abspath(exe))
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


class CatalogAggregationTests(unittest.TestCase):
    def test_parse_feed_keeps_cover_and_icon(self):
        data = {
            "name": "Feed",
            "downloads": [{
                "title": "Picture Game",
                "uris": ["magnet:?xt=urn:btih:" + "a" * 40],
                "coverUrl": "https://example.org/cover.jpg",
                "icon": "https://example.org/icon.png",
            }],
        }
        parsed = sources.parse_feed(data)
        item = parsed["items"][0]
        self.assertEqual(item.get("cover"), "https://example.org/cover.jpg")
        self.assertEqual(item.get("icon"), "https://example.org/icon.png")

    def test_parse_feed_keeps_screenshots_and_requirements(self):
        data = {
            "name": "Feed",
            "downloads": [{
                "title": "Rich Game",
                "uris": ["magnet:?xt=urn:btih:" + "a" * 40],
                "screenshots": ["https://example.org/1.jpg", {"url": "https://example.org/2.jpg"}],
                "requirements": {
                    "minimum": "<b>OS:</b> Windows 7<br><b>Storage:</b> 70 GB",
                    "recommended": "OS: Windows 10",
                },
            }],
        }
        parsed = sources.parse_feed(data)
        item = parsed["items"][0]
        self.assertEqual(len(item.get("screenshots") or []), 2)
        self.assertEqual(item["screenshots"][0]["full"], "https://example.org/1.jpg")
        self.assertEqual(item["requirements"]["minimum"], ["OS: Windows 7", "Storage: 70 GB"])
        self.assertEqual(item["requirements"]["recommended"], ["OS: Windows 10"])

    def test_aggregate_catalog_games_merges_and_filters(self):
        tmp = tempfile.mkdtemp(prefix="catalog_test_")
        try:
            store = LauncherStore(os.path.join(tmp, "data"))
            exe = os.path.join(tmp, "game.exe")
            with open(exe, "wb") as fh:
                fh.write(b"MZ" + b"0" * 128)
            store.add_game("Shared Game", exe)
            s1 = store.add_source("Source One", "https://example.org/one.json", "url")
            s2 = store.add_source("Source Two", "https://example.org/two.json", "url")
            store.save_source_items(s1["id"], [
                {
                    "title": "Shared Game",
                    "uris": ["magnet:?xt=urn:btih:" + "b" * 40],
                    "cover": "https://example.org/cover.jpg",
                    "icon": "https://example.org/icon.png",
                    "file_size": "2 GB",
                    "screenshots": [{"thumb": "https://example.org/t.jpg", "full": "https://example.org/f.jpg"}],
                    "requirements": {"minimum": ["OS: Windows 7"]},
                },
                {
                    "title": "Just Another Feed",
                    "uris": ["https://hydralinks.cloud/sources/fitgirl.json"],
                },
            ])
            store.save_source_items(s2["id"], [{
                "title": "Shared Game",
                "uris": ["https://example.org/game.torrent"],
                "description": "Shared description",
            }])
            entries = catalog_page.aggregate_catalog_games(store)
            titles = [entry["title"] for entry in entries]
            self.assertEqual(titles, ["Shared Game"])
            entry = entries[0]
            self.assertEqual(entry["source_count"], 2)
            self.assertEqual(set(entry["sources"]), {"Source One", "Source Two"})
            self.assertEqual(len(entry["uris"]), 2)
            self.assertEqual(entry["cover"], "https://example.org/cover.jpg")
            self.assertEqual(entry["icon"], "https://example.org/icon.png")
            self.assertEqual(entry["description"], "Shared description")
            self.assertIsNotNone(entry["library_game"])
            self.assertEqual(entry["file_size"], "2 GB")
            self.assertEqual(entry["screenshots"][0]["full"], "https://example.org/f.jpg")
            self.assertEqual(entry["requirements"]["minimum"], ["OS: Windows 7"])
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
