"""用一个假的 GitHub 接口测试存档同步。不会连真的 GitHub。"""

import base64
import hashlib
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import github_store  # noqa: E402
from little_companion.storage import GameError  # noqa: E402


class FakeGitHub(BaseHTTPRequestHandler):
    files: dict = {}
    commits: list = []

    def log_message(self, *args):
        pass

    def _send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer good-token":
            return self._send(401, {})
        path = self.path.split("?")[0]
        if path == "/repos/me/memory":
            return self._send(200, {})
        if path not in self.files:
            return self._send(404, {})
        text = self.files[path]
        self._send(200, {"sha": hashlib.sha1(text.encode()).hexdigest(),
                         "content": base64.encodebytes(text.encode()).decode()})

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        current = self.files.get(self.path)
        current_sha = hashlib.sha1(current.encode()).hexdigest() if current is not None else None
        if body.get("sha") != current_sha:
            return self._send(409, {})
        text = base64.b64decode(body["content"]).decode()
        self.files[self.path] = text
        self.commits.append(body["message"])
        self._send(200 if current is not None else 201, {"content": {"sha": hashlib.sha1(text.encode()).hexdigest()}})


class GitHubStoreTests(unittest.TestCase):
    KEY = "/repos/me/memory/contents/tottori/pet_state.json"

    def setUp(self):
        FakeGitHub.files, FakeGitHub.commits = {}, []
        self.httpd = HTTPServer(("127.0.0.1", 0), FakeGitHub)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.api = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def store(self, token="good-token"):
        return github_store.GitHubStore("me/memory", "tottori/pet_state.json", token, api=self.api)

    def test_missing_file_then_create_then_update(self):
        s = self.store()
        s.pull()
        self.assertFalse(s.local.exists())
        self.assertFalse(s.push())  # 没有东西可写

        s.local.write_text('{"鸟": 1}', encoding="utf-8")
        self.assertTrue(s.push())
        self.assertEqual(FakeGitHub.files[self.KEY], '{"鸟": 1}')

        self.assertFalse(s.push())  # 没变化就不提交
        s.local.write_text('{"鸟": 2}', encoding="utf-8")
        self.assertTrue(s.push())
        self.assertEqual(FakeGitHub.commits, ["little companion", "little companion"])

    def test_pull_gets_what_someone_else_wrote(self):
        FakeGitHub.files[self.KEY] = '{"鸟": "别处写的"}'
        s = self.store()
        s.pull()
        self.assertEqual(s.local.read_text(encoding="utf-8"), '{"鸟": "别处写的"}')

    def test_conflict_is_refused_not_overwritten(self):
        FakeGitHub.files[self.KEY] = "v1"
        s = self.store()
        s.pull()
        FakeGitHub.files[self.KEY] = "别人抢先写的"
        s.local.write_text("我的", encoding="utf-8")
        with self.assertRaises(GameError) as cm:
            s.push()
        self.assertEqual(cm.exception.code, "save_conflict")
        self.assertEqual(FakeGitHub.files[self.KEY], "别人抢先写的")

    def test_wrong_repo_is_an_error_not_an_empty_nest(self):
        s = github_store.GitHubStore("me/typo", "tottori/pet_state.json", "good-token", api=self.api)
        with self.assertRaises(GameError) as cm:
            s.pull()
        self.assertEqual(cm.exception.code, "storage_error")

    def test_bad_token_is_an_error_not_an_empty_nest(self):
        FakeGitHub.files[self.KEY] = "v1"
        with self.assertRaises(GameError) as cm:
            self.store(token="wrong").pull()
        self.assertEqual(cm.exception.code, "storage_error")


if __name__ == "__main__":
    unittest.main()
