"""HTTP integration checks against an isolated temporary state directory."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

import serve

API = "/api/profile"
PANEL = {"X-Skills-Panel": "1"}


class TestServer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "skills.local.json"
        env = patch.dict(os.environ, SKILLS_PANEL_FILE=str(self.path), SKILLS_PANEL_DEVICE="test-private",
                         HOME=tmp.name, USERPROFILE=tmp.name, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.data = dict(version=1, device="test-private", agents={"agy": {"extra": "copy"}})
        self.server = serve.server(0)
        self.addCleanup(self.server.server_close)
        Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def get(self, status, path=API, headers=PANEL, method="GET"):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            client.request(method, path, headers=headers)
            response = client.getresponse()
            self.assertEqual(response.status, status)
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            if method == "GET":
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                self.assertEqual(response.getheader("Cross-Origin-Resource-Policy"), "same-origin")
            return response.read()
        finally:
            client.close()

    def test_default_path(self):
        del os.environ["SKILLS_PANEL_FILE"]
        self.get(404)
        self.assertFalse(list(self.home.iterdir()))
        root = self.home if os.name == "nt" else self.home / ".local/state"
        path = root / "skills-panel/skills.local.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(self.data))
        self.assertEqual(json.loads(self.get(200))["agents"], self.data["agents"])

    def test_read_and_refresh(self):
        self.get(404)
        self.assertFalse(self.path.exists())
        for state in ("copy", "symlink"):
            self.data["agents"]["agy"]["extra"] = state
            raw = json.dumps(self.data).encode("utf-8-sig")
            self.path.write_bytes(raw)
            self.path.chmod(0o400)
            try:
                result = json.loads(self.get(200))
                self.assertEqual(result["agents"], self.data["agents"])
                self.assertEqual(result["version"], 2)
                self.assertEqual(result["installations"], [
                    dict(agent="agy", skill="extra", scope="unknown", method=state)])
                self.assertEqual(self.path.read_bytes(), raw)
            finally:
                self.path.chmod(0o600)
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_bad_files(self):
        for raw in (b"{", b" " * 1048577, b'{"version":1,"version":1,"device":"","agents":{}}',
                    json.dumps(dict(self.data, version=True)).encode(),
                    json.dumps(self.data).replace("copy", "x").encode()):
            self.path.write_bytes(raw)
            self.assertNotIn(b"test-private", self.get(422))
            self.assertEqual(self.path.read_bytes(), raw)
        self.path.write_text(json.dumps(dict(self.data, device="other")))
        self.get(409)
        with patch.object(serve.registrar, "read_profile", side_effect=PermissionError):
            self.assertIn("权限", json.loads(self.get(403)))
        self.path.unlink()
        self.path.symlink_to(serve.HERE / "skills.example.json")
        self.get(422)
        os.environ["SKILLS_PANEL_FILE"] = "relative.json"
        self.get(422)

    def test_routes(self):
        self.path.write_text(json.dumps(self.data))
        page = self.get(200, "/", {})
        self.assertNotIn(b"test-private", page)
        self.assertIn(b"connect-src 'self'", page)
        self.assertEqual(page, self.get(200, "/index.html"))
        for route in ("/../", "/%2e%2e/.git/config", "/serve.py", "/skills.local.json",
                      "/api/profile?file=/etc/passwd", "/api/", "/.git/HEAD"):
            self.get(404, route)
        for headers in ({}, PANEL | {"Origin": "null"}, PANEL | {"Sec-Fetch-Site": "cross-site"},
                        PANEL | {"Host": "example.org"}, PANEL | {"Origin": "http://127.0.0.1:8081"}):
            self.get(403, headers=headers)
        for method in ("POST", "PUT", "OPTIONS", "DELETE", "HEAD"):
            self.get(501, method=method)


if __name__ == "__main__":
    unittest.main()
