# -*- coding: utf-8 -*-
"""Тесты встроенного каталога источников Hydra Launcher."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import source_catalog, sources  # noqa: E402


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
        entry = source_catalog.CATALOG[0]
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
