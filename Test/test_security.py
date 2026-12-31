"""Security cases. Each one simulates an attack that must be refused."""

from __future__ import annotations

import io
import os
import unittest
from unittest import mock

from support import AppTestCase

import security


class SecurityTests(AppTestCase):
    def test_other_websites_cannot_change_data(self):
        before = self.snapshot()
        data = {"nombre": "Intruso", "unidad": "kg"}
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://localhost:8080"},
                        {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.client.post("/insumos", data=data, headers=headers).status_code, 403)
                self.assertEqual(self.client.post("/ocr", headers=headers).status_code, 403)
        self.assertEqual(self.snapshot(), before)

    def test_own_pages_can_change_data(self):
        headers = {"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin"}
        self.assertEqual(self.client.post("/insumos", data={"nombre": "Harina", "unidad": "kg"}, headers=headers).status_code, 302)

    def test_unknown_host_names_are_refused(self):
        # A site can point its own domain at 127.0.0.1 to read local pages.
        for host, status in (("evil.example", 400), ("evil.example:5000", 400), ("127.0.0.1:5000", 200), ("localhost:5000", 200)):
            with self.subTest(host=host):
                self.assertEqual(self.client.get("/", headers={"Host": host}).status_code, status)
        with mock.patch.dict(os.environ, {"GUIMARKFOOD_TRUSTED_HOSTS": "192.0.2.10"}):
            client = self.new_client()
        self.assertEqual(client.get("/", headers={"Host": "192.0.2.10:5000"}).status_code, 200)

    def test_responses_carry_protection_headers_and_cookie_flags(self):
        response = self.client.get("/")
        for name, value in security.HEADERS.items():
            self.assertEqual(response.headers[name], value)
        cookie = self.client.post("/insumos", data={"nombre": "Harina", "unidad": "kg"}).headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)

    def test_session_key_is_random_unless_configured(self):
        import app

        def key():
            root = self.db_path.parent
            return app.create_app({"DATABASE": str(self.db_path), "DATA_FOLDER": str(root / "d"), "UPLOAD_FOLDER": str(root / "u")}).config["SECRET_KEY"]

        with mock.patch.dict(os.environ, {"GUIMARKFOOD_SECRET": ""}):
            first, second = key(), key()
        self.assertGreaterEqual(len(first), 64)
        self.assertNotEqual(first, second)
        with mock.patch.dict(os.environ, {"GUIMARKFOOD_SECRET": "configured-for-test"}):
            self.assertEqual(key(), "configured-for-test")

    def test_debugger_is_never_offered_to_the_network(self):
        for host in ("0.0.0.0", "::", "192.0.2.10", "shop-pc"):
            with self.subTest(host=host), self.assertRaises(SystemExit):
                security.check_run_options(host, True)
            security.check_run_options(host, False)
        for host in ("127.0.0.1", "localhost", "::1"):
            security.check_run_options(host, True)

    def test_upload_names_and_disguised_formats_are_contained(self):
        from PIL import Image

        gif = io.BytesIO()
        Image.new("RGB", (5, 5)).save(gif, "GIF")
        with self.assertLogs("app", "ERROR"):
            response = self.client.post("/ocr", data={"file": (io.BytesIO(gif.getvalue()), "../../../outside.png")})
        self.assertEqual(response.status_code, 500)
        root = self.db_path.parent
        self.assertEqual([path.parent.name for path in root.rglob("*outside*")], ["uploads"])
        self.assertEqual(self.client.post("/ocr", data={"file": (io.BytesIO(b"0" * (16 * 1024 * 1024)), "big.png")}).status_code, 413)


if __name__ == "__main__":
    unittest.main(verbosity=2)
