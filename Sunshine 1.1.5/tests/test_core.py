# -*- coding: utf-8 -*-
"""Тесты основной логики Sunshine Launcher (без запуска GUI)."""

import ast
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sunshine import sources, torrents  # noqa: E402
from sunshine.storage import LauncherStore, format_playtime  # noqa: E402


class StorageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.store = LauncherStore(os.path.join(self.tmp, "data"))
        self.exe = os.path.join(self.tmp, "game.exe")
        with open(self.exe, "wb") as fh:
            fh.write(b"MZ" + b"0" * 2048)
        self.cover = os.path.join(self.tmp, "cover.png")
        with open(self.cover, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + b"0" * 32)

    def tearDown(self):
        self._tmp.cleanup()

    def test_settings_persist(self):
        self.store.save_settings({"download_dir": os.path.join(self.tmp, "dl"), "auto_add_downloads": False})
        reloaded = LauncherStore(os.path.join(self.tmp, "data"))
        self.assertEqual(reloaded.settings["download_dir"], os.path.join(self.tmp, "dl"))
        self.assertFalse(reloaded.settings["auto_add_downloads"])
        self.assertTrue(reloaded.settings["external_fallback"])

    def test_add_update_delete_game(self):
        game = self.store.add_game("Test Game", self.exe, args="--windowed", description="Desc", cover_source=self.cover)
        self.assertTrue(os.path.isfile(self.store.cover_path(game)))
        reloaded = LauncherStore(os.path.join(self.tmp, "data"))
        self.assertEqual(len(reloaded.library), 1)
        self.assertEqual(reloaded.library[0]["title"], "Test Game")
        self.assertEqual(reloaded.library[0]["args"], "--windowed")

        task = reloaded.add_download("Test Game", "magnet:?xt=urn:btih:abc", "magnet", self.tmp, task_id="fixed")
        reloaded.update_download("fixed", game_id=game["id"])
        self.assertEqual(reloaded.get_download("fixed")["game_id"], game["id"])

        updated = reloaded.update_game(game["id"], {"title": "New Title", "description": "New"})
        self.assertEqual(updated["title"], "New Title")
        self.assertEqual(updated["description"], "New")
        with self.assertRaises(ValueError):
            reloaded.update_game(game["id"], {"title": "   "})

        reloaded.touch_game(game["id"])
        self.assertTrue(reloaded.get_game(game["id"])["last_played"])

        reloaded.update_game(game["id"], {}, remove_cover=True)
        self.assertEqual(reloaded.get_game(game["id"])["cover"], "")
        self.assertEqual(reloaded.cover_path(reloaded.get_game(game["id"])), "")

        reloaded.add_game("With cover", self.exe, cover_source=self.cover)
        self.assertTrue(reloaded.delete_game(game["id"]))
        self.assertIsNone(reloaded.get_game(game["id"]))
        self.assertIsNone(reloaded.get_download("fixed")["game_id"])
        self.assertFalse(reloaded.delete_game("missing"))

    def test_download_crud_persist(self):
        task = self.store.add_download(
            "Game", "magnet:?xt=urn:btih:abc", "magnet", os.path.join(self.tmp, "dl"),
            task_id="t1", auto_add=False,
        )
        self.assertEqual(task["mode"], "engine")
        self.store.update_download("t1", status="finished", progress=1.0)
        self.store.update_download("t1", persist=False, download_rate=123)
        # persist=False не пишет на диск, но меняет объект в памяти
        self.assertEqual(self.store.get_download("t1")["download_rate"], 123)
        reloaded = LauncherStore(os.path.join(self.tmp, "data"))
        restored = reloaded.get_download("t1")
        self.assertEqual(restored["status"], "finished")
        self.assertTrue(restored["auto_add"] is False)
        self.assertEqual(restored["download_rate"], 0)
        self.assertTrue(reloaded.delete_download("t1"))
        self.assertIsNone(reloaded.get_download("t1"))

    def test_cyrillic_roundtrip(self):
        game = self.store.add_game("Игра Тест", self.exe, description="Описание на русском")
        store = LauncherStore(os.path.join(self.tmp, "data"))
        loaded = store.get_game(game["id"])
        self.assertEqual(loaded["title"], "Игра Тест")
        self.assertEqual(loaded["description"], "Описание на русском")

    def test_favorites_collections_playtime(self):
        game = self.store.add_game("RPG Game", self.exe, collection="  RPG  ")
        self.assertEqual(game["collection"], "RPG")
        self.assertFalse(game["favorite"])
        self.assertEqual(game["playtime_seconds"], 0)

        self.assertTrue(self.store.toggle_favorite(game["id"])["favorite"])
        self.store.add_playtime(game["id"], 125)
        self.store.add_playtime(game["id"], 0.2)  # минимум 1 секунда
        self.assertEqual(self.store.get_game(game["id"])["playtime_seconds"], 126)

        second_exe = os.path.join(self.tmp, "second.exe")
        with open(second_exe, "wb") as fh:
            fh.write(b"MZ" + b"0" * 2048)
        self.store.add_game("Action Game", second_exe, collection="Action")
        self.store.add_game("No Collection", self.exe + ".copy")
        self.assertEqual(self.store.collections(), ["Action", "RPG"])

        reloaded = LauncherStore(os.path.join(self.tmp, "data"))
        restored = reloaded.get_game(game["id"])
        self.assertTrue(restored["favorite"])
        self.assertEqual(restored["playtime_seconds"], 126)
        self.assertEqual(restored["collection"], "RPG")

        updated = reloaded.update_game(game["id"], {"collection": "  Strategy  "})
        self.assertEqual(updated["collection"], "Strategy")
        self.assertFalse(reloaded.toggle_favorite(game["id"])["favorite"])

    def test_export_import_library(self):
        game = self.store.add_game(
            "Игра Для Бэкапа", self.exe, description="Описание", collection="RPG", cover_source=self.cover,
        )
        self.store.toggle_favorite(game["id"])
        self.store.add_playtime(game["id"], 3720)

        backup_path = os.path.join(self.tmp, "backup.json")
        self.assertEqual(self.store.export_library(backup_path), 1)
        with open(backup_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        self.assertEqual(payload["version"], 2)
        self.assertIn("cover_base64", payload["games"][0])
        self.assertEqual(payload["games"][0]["collection"], "RPG")
        self.assertTrue(payload["games"][0]["favorite"])

        target = LauncherStore(os.path.join(self.tmp, "data2"))
        result = target.import_library(backup_path)
        self.assertEqual(result, {"added": 1, "skipped": 0, "total": 1})
        imported = target.library[0]
        self.assertEqual(imported["title"], "Игра Для Бэкапа")
        self.assertEqual(imported["collection"], "RPG")
        self.assertTrue(imported["favorite"])
        self.assertEqual(imported["playtime_seconds"], 3720)
        self.assertTrue(os.path.isfile(target.cover_path(imported)))

        # Повторный импорт пропускает дубликат по пути к exe.
        self.assertEqual(target.import_library(backup_path)["added"], 0)
        self.assertEqual(target.import_library(backup_path)["skipped"], 1)

        # Простой список игр: без exe и дубликаты пропускаются.
        exe2 = os.path.join(self.tmp, "plain.exe")
        with open(exe2, "wb") as fh:
            fh.write(b"MZ" + b"0" * 2048)
        plain_path = os.path.join(self.tmp, "plain.json")
        with open(plain_path, "w", encoding="utf-8") as fh:
            json.dump([
                {"title": "Plain Game", "exe": exe2, "collection": "Indie"},
                {"title": "No Exe"},
                {"title": "Duplicate", "exe": self.exe},
            ], fh)
        result = target.import_library(plain_path)
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["skipped"], 2)
        self.assertEqual(target.collections(), ["Indie", "RPG"])

        bad_path = os.path.join(self.tmp, "bad.json")
        with open(bad_path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaises(ValueError):
            target.import_library(bad_path)
        with self.assertRaises(ValueError):
            target.import_library(os.path.join(self.tmp, "missing.json"))
        bad_shape = os.path.join(self.tmp, "shape.json")
        with open(bad_shape, "w", encoding="utf-8") as fh:
            fh.write("123")
        with self.assertRaises(ValueError):
            target.import_library(bad_shape)

    def test_format_playtime(self):
        self.assertEqual(format_playtime(0), "0 мин")
        self.assertEqual(format_playtime(None), "0 мин")
        self.assertEqual(format_playtime(30), "меньше минуты")
        self.assertEqual(format_playtime(60), "1 мин")
        self.assertEqual(format_playtime(3600), "1 ч")
        self.assertEqual(format_playtime(7500), "2 ч 5 мин")
        self.assertEqual(format_playtime(3720), "1 ч 2 мин")

    def test_corrupt_json_backup(self):
        path = os.path.join(self.tmp, "data", "library.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{broken json")
        reloaded = LauncherStore(os.path.join(self.tmp, "data"))
        self.assertEqual(reloaded.library, [])
        self.assertTrue(os.path.isfile(path + ".broken"))

    def test_sources_crud_and_cache(self):
        source = self.store.add_source("Мой фид", "https://example.com/feed.json", "url")
        self.assertEqual(source["status"], "never")
        self.store.update_source(source["id"], status="loading")
        reloaded = LauncherStore(os.path.join(self.tmp, "data"))
        restored = reloaded.get_source(source["id"])
        self.assertEqual(restored["status"], "never")  # зависший loading сбрасывается
        self.assertEqual(restored["name"], "Мой фид")

        items = [{"title": "Game", "uris": ["magnet:?xt=urn:btih:abc"], "upload_date": "", "file_size": ""}]
        reloaded.save_source_items(source["id"], items)
        self.assertTrue(os.path.isfile(str(reloaded.source_cache_path(source["id"]))))
        self.assertEqual(reloaded.load_source_items(source["id"]), items)

        reloaded.update_source(source["id"], status="ok", count=1, updated_at="2026-01-01 12:00")
        self.assertTrue(reloaded.delete_source(source["id"]))
        self.assertIsNone(reloaded.get_source(source["id"]))
        self.assertEqual(reloaded.load_source_items(source["id"]), [])
        self.assertFalse(os.path.isfile(str(reloaded.source_cache_path(source["id"]))))
        self.assertFalse(reloaded.delete_source(source["id"]))


class TorrentHelperTests(unittest.TestCase):
    def test_detect_kind(self):
        self.assertEqual(torrents.detect_kind("magnet:?xt=urn:btih:abc"), "magnet")
        self.assertEqual(torrents.detect_kind("https://example.com/a.torrent"), "url")
        self.assertEqual(torrents.detect_kind("http://example.com/a.torrent"), "url")
        self.assertIsNone(torrents.detect_kind(""))
        self.assertIsNone(torrents.detect_kind("not a link"))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "file.torrent")
            with open(path, "wb") as fh:
                fh.write(b"d4:infod4:name4:testee")
            self.assertEqual(torrents.detect_kind(path), "torrent")

    def test_names(self):
        uri = "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567&dn=My%20Game&tr=udp%3A%2F%2Ftracker"
        self.assertEqual(torrents.magnet_display_name(uri), "My Game")
        self.assertEqual(torrents.magnet_display_name("magnet:?xt=urn:btih:abc"), "Торрент-загрузка")
        self.assertEqual(
            torrents.display_name_for_source("https://example.com/files/Super%20Game.torrent?token=1"),
            "Super Game",
        )
        self.assertEqual(
            torrents.display_name_for_source(r"C:\Downloads\My.Game.torrent", "torrent"),
            "My.Game",
        )
        self.assertEqual(torrents.display_name_for_source(uri), "My Game")

    def test_human_size_and_rate(self):
        self.assertEqual(torrents.human_size(0), "0 Б")
        self.assertEqual(torrents.human_size(512), "512 Б")
        self.assertEqual(torrents.human_size(1024), "1 КБ")
        self.assertEqual(torrents.human_size(1536), "1,5 КБ")
        self.assertEqual(torrents.human_size(1024 ** 2 * 2.5), "2,5 МБ")
        self.assertEqual(torrents.human_rate(0), "0 Б/с")
        self.assertEqual(torrents.human_rate(1536), "1,5 КБ/с")

    def test_finished_detection(self):
        self.assertTrue(torrents.is_torrent_finished(1.0, 100))
        self.assertTrue(torrents.is_torrent_finished(0.9999999, 100))
        self.assertFalse(torrents.is_torrent_finished(1.0, 0))
        self.assertFalse(torrents.is_torrent_finished(0.99, 100))

    def test_find_game_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            def make(rel, size):
                path = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as fh:
                    fh.write(b"0" * size)
                return path

            game = make("game.exe", 300000)
            helper = make(os.path.join("bin", "helper.exe"), 100000)
            make(os.path.join("_CommonRedist", "DirectX", "dxsetup.exe"), 900000)
            make("unins000.exe", 800000)
            make("Setup.exe", 700000)
            make("tiny.exe", 1000)

            found = torrents.find_executables(tmp)
            self.assertEqual([os.path.normcase(p) for p in found], [os.path.normcase(game), os.path.normcase(helper)])
            self.assertEqual(os.path.normcase(torrents.find_game_executable(tmp)), os.path.normcase(game))

            empty = os.path.join(tmp, "empty")
            os.makedirs(empty)
            self.assertIsNone(torrents.find_game_executable(empty))
            self.assertIsNone(torrents.find_game_executable(os.path.join(tmp, "missing")))


class SourceFeedTests(unittest.TestCase):
    def test_hydra_format(self):
        feed = {
            "name": "Test Feed",
            "downloads": [
                {
                    "title": "Game A",
                    "uris": ["magnet:?xt=urn:btih:abc", "https://example.com/a.torrent"],
                    "uploadDate": "2026-01-02T03:04:05.000Z",
                    "fileSize": "1.50 GB",
                },
                {
                    "title": "Game B",
                    "urls": ["https://host.example/file"],
                    "uploadDate": "2025-12-31",
                },
            ],
        }
        raw = json.dumps(feed).encode("utf-8")
        parsed = sources.parse_source_bytes(
            {"url": "https://example.com/feed.json", "kind": "url"}, raw
        )
        self.assertEqual(parsed["name"], "Test Feed")
        self.assertEqual(parsed["skipped"], 0)
        self.assertEqual(len(parsed["items"]), 2)
        first = parsed["items"][0]
        self.assertEqual(first["title"], "Game A")
        self.assertEqual(first["uris"], ["magnet:?xt=urn:btih:abc", "https://example.com/a.torrent"])
        self.assertEqual(first["upload_date"], "2026-01-02T03:04:05.000Z")
        self.assertEqual(first["file_size"], "1.50 GB")
        self.assertEqual(parsed["items"][1]["file_size"], "")

    def test_alternative_shapes(self):
        # Корень — массив, поле magnet вместо uris.
        raw = json.dumps([{"name": "Game X", "magnet": "magnet:?xt=urn:btih:abc"}]).encode("utf-8")
        parsed = sources.parse_source_bytes({"url": "/tmp/my-feed.json", "kind": "file"}, raw)
        self.assertEqual(parsed["name"], "my-feed")
        self.assertEqual(parsed["items"][0]["title"], "Game X")
        self.assertEqual(parsed["items"][0]["uris"], ["magnet:?xt=urn:btih:abc"])

        # Объект с games и вложенными объектами-ссылками.
        raw = json.dumps({
            "name": "Nested",
            "games": [
                {"title": "Game Y", "links": [{"url": "https://example.com/y.torrent"}]},
                {"title": "Broken"},
                {"uris": ["magnet:?xt=urn:btih:no-title"]},
            ],
        }).encode("utf-8")
        parsed = sources.parse_source_bytes({"kind": "file", "url": "x.json"}, raw)
        self.assertEqual(parsed["name"], "Nested")
        self.assertEqual(len(parsed["items"]), 1)
        self.assertEqual(parsed["skipped"], 2)

        # Одиночная запись в корне.
        raw = json.dumps({"title": "Solo", "uris": ["magnet:?xt=urn:btih:abc"]}).encode("utf-8")
        parsed = sources.parse_source_bytes({"kind": "file", "url": "x.json"}, raw)
        self.assertEqual(parsed["name"], "Solo")
        self.assertEqual(len(parsed["items"]), 1)

        # Пустой, но валидный фид.
        raw = json.dumps({"name": "Empty", "downloads": []}).encode("utf-8")
        parsed = sources.parse_source_bytes({"kind": "file", "url": "x.json"}, raw)
        self.assertEqual(parsed["items"], [])
        self.assertEqual(parsed["name"], "Empty")

    def test_invalid_feeds(self):
        with self.assertRaises(sources.SourceFormatError):
            sources.decode_json_bytes(b"not a json")
        with self.assertRaises(sources.SourceFormatError):
            sources.parse_source_bytes({"kind": "file", "url": "x.json"}, b"{}")
        with self.assertRaises(sources.SourceFormatError):
            sources.parse_source_bytes(
                {"kind": "file", "url": "x.json"},
                json.dumps([{"title": "No links"}]).encode("utf-8"),
            )
        with self.assertRaises(sources.SourceFormatError):
            sources.parse_source_bytes({"kind": "file", "url": "x.json"}, b"123")

    def test_encodings(self):
        payload = {"name": "Кириллица", "downloads": [{"title": "Игра", "uris": ["magnet:?xt=urn:btih:abc"]}]}
        utf8_bom = json.dumps(payload, ensure_ascii=False).encode("utf-8-sig")
        parsed = sources.parse_source_bytes({"kind": "file", "url": "x.json"}, utf8_bom)
        self.assertEqual(parsed["name"], "Кириллица")
        self.assertEqual(parsed["items"][0]["title"], "Игра")

        cp1251 = json.dumps(payload, ensure_ascii=False).encode("cp1251")
        parsed = sources.parse_source_bytes({"kind": "file", "url": "x.json"}, cp1251)
        self.assertEqual(parsed["items"][0]["title"], "Игра")

    def test_classify_uri(self):
        self.assertEqual(sources.classify_uri("magnet:?xt=urn:btih:abc"), "magnet")
        self.assertEqual(sources.classify_uri("https://example.com/a.torrent?token=1"), "torrent")
        self.assertEqual(sources.classify_uri("https://gofile.io/d/abc"), "http")
        self.assertEqual(sources.classify_uri("ftp://example.com/file"), "other")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "file.torrent")
            open(path, "wb").close()
            self.assertEqual(sources.classify_uri(path), "file")
            self.assertTrue(sources.is_torrent_uri(path))
        self.assertFalse(sources.is_torrent_uri("https://gofile.io/d/abc"))

    def test_local_file_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "local-feed.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"name": "Local", "downloads": [{"title": "G", "uris": ["magnet:?xt=urn:btih:abc"]}]}, fh)
            parsed = sources.load_source_feed(path, "file")
            self.assertEqual(parsed["name"], "Local")
            self.assertEqual(len(parsed["items"]), 1)
            self.assertEqual(sources.derive_source_name(path, "file"), "local-feed")
            with self.assertRaises(sources.SourceFetchError):
                sources.fetch_source_bytes(os.path.join(tmp, "missing.json"), "file")


class LinkExtractionTests(unittest.TestCase):
    def test_simple_links_in_text(self):
        magnet = "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567&dn=My%20Game"
        self.assertEqual(sources.extract_link(magnet), (magnet, "magnet"))
        self.assertEqual(
            sources.extract_link("Скачать тут: {} спасибо".format(magnet)),
            (magnet, "magnet"),
        )
        link, kind = sources.extract_link('Файл: "https://example.com/files/My%20Game.torrent?token=1", качай')
        self.assertEqual(link, "https://example.com/files/My%20Game.torrent?token=1")
        self.assertEqual(kind, "torrent")
        self.assertEqual(sources.extract_link("https://example.com/source.json"), ("https://example.com/source.json", "json"))
        self.assertEqual(sources.extract_link("просто текст"), (None, None))

    def test_hydra_install_source_links(self):
        feed = "https://raw.githubusercontent.com/example/repo/main/data/source.json"
        encoded = urllib.parse.quote(feed, safe="")
        self.assertEqual(
            sources.extract_link("hydralauncher://install-source?urls=" + encoded),
            (feed, "json"),
        )
        # Ссылка Hydra может не заканчиваться на .json — всё равно считаем её JSON-источником.
        feed2 = "https://example.com/api/download-source?id=42"
        encoded2 = urllib.parse.quote(feed2, safe="")
        self.assertEqual(
            sources.extract_link("hydralauncher://install-source?urls=" + encoded2),
            (feed2, "json"),
        )
        # Незакодированная ссылка в параметре.
        self.assertEqual(
            sources.extract_link("hydralauncher://install-source?urls=" + feed),
            (feed, "json"),
        )

    def test_other_hydra_deep_links(self):
        torrent = "https://example.com/game.torrent"
        encoded = urllib.parse.quote(torrent, safe="")
        self.assertEqual(
            sources.extract_link("hydra://open?url=" + encoded),
            (torrent, "torrent"),
        )
        magnet = "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"
        encoded_magnet = urllib.parse.quote(magnet, safe="")
        self.assertEqual(
            sources.extract_link("hydralauncher://open?magnet=" + encoded_magnet),
            (magnet, "magnet"),
        )
        # run/profile/install-theme не содержат ссылки на скачивание.
        self.assertEqual(
            sources.extract_link("hydralauncher://run?shop=steam&objectId=123"),
            (None, None),
        )
        self.assertEqual(
            sources.extract_link("hydralauncher://profile?userId=abc"),
            (None, None),
        )


class _TorrentHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ok.torrent":
            data = b"d4:infod4:name4:testee"
            status = 200
        elif self.path == "/feed.json":
            data = json.dumps({
                "name": "HTTP Feed",
                "downloads": [{"title": "Net Game", "uris": ["magnet:?xt=urn:btih:abc"]}],
            }).encode("utf-8")
            status = 200
        elif self.path == "/page":
            data = b"<html>not a torrent</html>"
            status = 200
        else:
            data = b"not found"
            status = 404
        self.send_response(status)
        if self.path == "/feed.json":
            self.send_header("Content-Type", "application/json")
        else:
            self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


class _CloudflareHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>challenges.cloudflare.com</body></html>"
        self.send_response(403)
        self.send_header("Content-Type", "text/html; charset=UTF-8")
        self.send_header("Server", "cloudflare")
        self.send_header("CF-Mitigated", "challenge")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class CloudflareDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _CloudflareHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_cloudflare_403_raises_helpful_error(self):
        url = "http://127.0.0.1:{}/sources/fitgirl.json".format(self.port)
        with self.assertRaises(sources.CloudflareBlockedError) as ctx:
            sources.fetch_source_bytes(url, "url")
        message = str(ctx.exception)
        self.assertIn("Cloudflare", message)
        self.assertIn("браузере", message)
        self.assertIn("вставьте", message)

    def test_bom_in_json_string(self):
        data = sources.decode_json_bytes('\ufeff{"name": "Test", "downloads": []}')
        self.assertEqual(data["name"], "Test")

    def test_backup_mirrors_for_hydralinks(self):
        mirrors = sources.backup_mirrors("https://hydralinks.cloud/sources/fitgirl.json")
        self.assertEqual(len(mirrors), 2)
        self.assertTrue(mirrors[0].endswith("/voip1337/hydralinks-backup/main/fitgirl.json"))
        self.assertTrue(mirrors[1].startswith("https://cdn.jsdelivr.net/gh/voip1337/hydralinks-backup@main/"))
        self.assertEqual(sources.backup_mirrors("https://example.com/sources/fitgirl.json"), [])
        self.assertEqual(sources.backup_mirrors("https://hydralinks.cloud/sources/../secret.json"), [])
        self.assertEqual(sources.backup_mirrors("https://www.hydralinks.cloud/sources/fitgirl.json"), mirrors)


class TorrentDownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _TorrentHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def url(self, path):
        return "http://127.0.0.1:{}/{}".format(self.port, path)

    def test_download_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "nested", "file.torrent")
            result = torrents.download_torrent_file(self.url("ok.torrent"), dest)
            self.assertEqual(result, dest)
            with open(dest, "rb") as fh:
                self.assertEqual(fh.read(), b"d4:infod4:name4:testee")

    def test_download_rejects_html_and_404(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(torrents.SourceError):
                torrents.download_torrent_file(self.url("page"), os.path.join(tmp, "a.torrent"))
            with self.assertRaises(torrents.SourceError):
                torrents.download_torrent_file(self.url("missing"), os.path.join(tmp, "b.torrent"))

    def test_source_feed_over_http(self):
        parsed = sources.load_source_feed(self.url("feed.json"), "url")
        self.assertEqual(parsed["name"], "HTTP Feed")
        self.assertEqual(parsed["items"][0]["title"], "Net Game")
        with self.assertRaises(sources.SourceFetchError):
            sources.fetch_source_bytes(self.url("missing.json"), "url")


class SyntaxTests(unittest.TestCase):
    def test_python38_syntax(self):
        """Код должен разбираться парсером Python 3.8 (для Windows 7)."""
        skip_dirs = {".git", ".venv", ".venv_win7", "build", "dist", "__pycache__"}
        checked = 0
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for filename in files:
                if not filename.endswith(".py"):
                    continue
                path = os.path.join(base, filename)
                with open(path, "r", encoding="utf-8") as fh:
                    source = fh.read()
                try:
                    ast.parse(source, filename=path, feature_version=(3, 8))
                except TypeError:
                    ast.parse(source, filename=path, feature_version=8)
                checked += 1
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
