"""Offline download destination regression tests, isolated from user settings and files."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class DownloadDirTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name).resolve()
        cls.default = cls.base / "downloads"
        source = Path(__file__).resolve().parents[1]
        # Load app.py from a private copy, so even registration uses temporary paths.
        script = shutil.copy(source / "app.py", cls.base)
        sys.path.insert(0, str(source))
        cls.addClassCleanup(sys.path.remove, str(source))
        spec = importlib.util.spec_from_file_location("isolated_download_app", script)
        cls.server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.server)
        cls.server.app.testing = True
        cls.client = cls.server.app.test_client()
        cls.library = cls.server.local_library
        probe = patch.object(cls.library, "_ffprobe_duration", return_value="")
        probe.start()
        cls.addClassCleanup(probe.stop)

    def setUp(self):
        self.custom = self.base / ("测试 目录 " + self._testMethodName)
        self.custom.mkdir()
        self.choose("")

    def choose(self, path):
        response = self.client.post("/api/settings", json={"downloadDir": str(path)})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["settings"]["downloadDir"], str(path or self.default))

    def test_validation(self):
        state = self.client.get("/api/settings").json
        self.assertEqual(state["defaults"]["downloadDir"], str(self.default))
        self.choose(self.custom)
        self.assertEqual(self.server.settings_store._load_from_disk()["downloadDir"], str(self.custom))
        for path in (True, None, [], "relative", "//server/test", "a\0b", str(self.custom / "missing"),
                     str(self.base / "app.py")):
            response = self.client.post("/api/settings", json={"downloadDir": path})
            self.assertEqual(response.status_code, 400, path)
            self.assertTrue(response.json["error"])
        with patch("download_paths.tempfile.NamedTemporaryFile", side_effect=PermissionError):
            self.assertEqual(self.client.post("/api/settings", json={"downloadDir": ""}).status_code, 400)
        self.assertEqual(self.client.get("/api/library").json["dir"], str(self.custom))
        if sys.platform.startswith("win"):
            with patch("os.startfile") as start:
                self.assertTrue(self.client.post("/api/library/reveal").json["ok"])
                start.assert_called_once_with(str(self.custom))
        self.choose("")

    def test_local_only(self):
        for headers in ({"Origin": "https://example.invalid"}, {"Sec-Fetch-Site": "same-site"},
                        {"Host": "example.invalid:4444"}):
            res = self.client.post("/api/settings", json={"downloadDir": str(self.custom)}, headers=headers)
            self.assertEqual(res.status_code, 403)
        good = {"Origin": "http://127.0.0.1:4200", "Sec-Fetch-Site": "same-origin"}
        self.assertEqual(self.client.get("/api/settings", base_url=good["Origin"], headers=good).status_code, 200)

    def download(self, switch=None, ext="mp3"):
        song = SimpleNamespace(download_url="http://example.invalid/audio", song_name="Song",
                               singers="Artist", lyric="Test", ext=ext)
        entry = dict(song_info=song, source="QQMusicClient", headers={}, cookies={})
        with patch.object(self.server.REGISTRY, "get", return_value=entry), \
             patch.object(self.server.REGISTRY, "ensure_resolved", return_value=entry), \
             patch.object(self.server.requests, "get") as mock_get, \
             patch.object(self.server.threading, "Thread") as thread:
            result = self.client.post("/api/download", json={"token": "test"})
            self.assertEqual(result.status_code, 200)
            mock_get.return_value.__enter__.return_value.iter_content.return_value = [b"mock-file"]
            if switch is not None:
                self.choose(switch)
            job = thread.call_args.kwargs
            job["target"](*job["args"])
            task = result.json["download_id"]
            return task, self.server._get_dl(task)

    def test_history_and_collision(self):
        self.choose(self.custom)
        folder = self.custom / "QQ"
        folder.mkdir()
        existing = folder / "Song - Artist.mp3"
        existing.write_bytes(b"private")
        old = self.default / "QQ" / existing.name
        old.parent.mkdir(exist_ok=True)
        old.write_bytes(b"legacy")
        old_id = self.library._enc("QQ/" + existing.name)
        task, record = self.download(switch="")
        self.assertEqual(record["status"], "done", record)
        path = Path(record["path"])
        self.assertEqual(path, folder / "Song - Artist (2).mp3")
        self.assertEqual(existing.read_bytes(), b"private")
        self.assertFalse(list(folder.glob("*.part")))
        current_id = record["item_id"]
        self.assertTrue(current_id.startswith("x."))
        ids = {i["id"] for i in self.client.get("/api/library").json["items"]}
        self.assertTrue({current_id, old_id} <= ids)
        self.assertNotIn(self.library._enc(str(existing)), ids)
        for token in (self.library._enc(str(existing)), self.library._enc("../" + existing.name),
                      "x.unknown"):
            self.assertEqual(self.client.delete("/api/library/" + token).status_code, 404)
        for url, data in (("/api/local/" + old_id, b"legacy"), ("/api/local/" + current_id, b"mock-file"),
                          ("/api/file/" + task, b"mock-file")):
            with self.client.get(url) as response:
                self.assertEqual(response.data, data)
        self.assertEqual(self.client.get("/api/library/" + current_id + "/lyric").json["lyric"], "Test")
        with self.client.get("/api/local/" + current_id, headers={"Range": "bytes=1-3"}) as response:
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response.data, b"ock")
        entries = [dict(id=str(i), localId=lid, title="Song", artist="Artist")
                   for i, lid in enumerate((old_id, current_id))]
        with patch.object(self.server.playlists, "_data", {"playlists": [{"id": "p", "items": entries}]}):
            for item in entries:
                response = self.client.get("/api/playlist/stream/p/" + item["id"])
                self.assertEqual(response.location, "/api/local/" + item["localId"])
        self.assertEqual(self.client.delete("/api/library/" + current_id).status_code, 200)
        self.assertFalse(path.exists())
        self.assertEqual(old.read_bytes(), b"legacy")
        self.assertEqual(existing.read_bytes(), b"private")

    def test_replaced_file_and_extension(self):
        self.choose(self.custom)
        task, rec = self.download()
        self.assertEqual(rec["status"], "done", rec)
        path = Path(rec["path"])
        path.write_bytes(b"somebody else's file")
        self.assertEqual(self.client.get("/api/file/" + task).status_code, 404)
        self.assertEqual(self.client.delete("/api/library/" + rec["item_id"]).status_code, 404)
        self.assertTrue(path.exists())
        self.assertEqual(self.download(ext="exe")[1]["status"], "error")
        self.assertEqual(self.download(ext="../../x.mp3")[1]["status"], "error")


if __name__ == "__main__":
    unittest.main()
