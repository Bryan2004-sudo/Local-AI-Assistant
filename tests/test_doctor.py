"""Exercise the local readiness checker with a loopback-only stand-in for Ollama."""

import contextlib
import io
import json
import os
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

from setup import doctor


MODEL = "qwen3:1.7b"
DIGEST = doctor.MODEL_IDS[MODEL] + "0" * 52


class LocalServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def handle_request(self):
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n)) if n else None
                self.server.calls.append((self.command, self.path, body))
                status, content_type, value = self.server.replies.get(
                    self.path, (404, "text/plain", b"")
                )
                data = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                if status == 302:
                    self.send_header("Location", "/unexpected")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = handle_request
            do_POST = handle_request

            def log_message(self, *args):
                pass

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.calls = []
        self.server.replies = {
            "/api/version": (200, "application/json", {"version": "0.40.18"}),
            "/api/tags": (
                200,
                "application/json",
                {"models": [{"name": MODEL, "digest": DIGEST}]},
            ),
            "/api/show": (200, "application/json", {"details": {"format": "gguf"}}),
            "/api/generate": (
                200,
                "application/json",
                {"model": MODEL, "done": True, "response": "PRIVATE_MARKER"},
            ),
        }
        port = patch.object(doctor, "PORT", self.server.server_port)
        port.start()
        self.addCleanup(port.stop)
        self.console = io.StringIO()
        for redirect in [contextlib.redirect_stdout, contextlib.redirect_stderr]:
            manager = redirect(self.console)
            manager.__enter__()
            self.addCleanup(manager.__exit__, None, None, None)

    def test_metadata_check_requires_no_generation(self):
        doctor.check_model(MODEL, False)
        self.assertEqual(
            [c[:2] for c in self.server.calls],
            [("GET", "/api/version"), ("GET", "/api/tags"), ("POST", "/api/show")],
        )

    def test_smoke_ignores_environment_proxy_and_host_and_keeps_output_private(self):
        with patch.dict(
            os.environ,
            {
                "HTTP_PROXY": "http://127.0.0.1:1",
                "NO_PROXY": "",
                "OLLAMA_HOST": "http://127.0.0.1:1",
            },
        ):
            doctor.check_model(MODEL, True)
        self.assertEqual(len(self.server.calls), 4)
        method, path, payload = self.server.calls[-1]
        self.assertEqual((method, path), ("POST", "/api/generate"))
        self.assertEqual(payload["prompt"], "Reply with the single word READY.")
        self.assertEqual(payload["model"], MODEL)
        self.assertFalse(payload["stream"])
        self.assertNotIn("tools", payload)
        self.assertNotIn("PRIVATE_MARKER", self.console.getvalue())

    def test_refuses_redirect_error_rate_limit_html_and_broken_json(self):
        for response in [
            (302, "text/html", b""),
            (500, "text/plain", b"PRIVATE_MARKER"),
            (429, "application/json", {}),
            (200, "text/html", b"hello"),
            (200, "application/json", b"{"),
            (200, "application/json", b"[]"),
        ]:
            with self.subTest(status=response[0], kind=response[1]):
                self.server.replies["/api/version"] = response
                self.server.calls.clear()
                with self.assertRaises(doctor.SetupError) as failure:
                    doctor.check_model(MODEL, True)
                self.assertEqual(len(self.server.calls), 1)
                self.assertNotIn("PRIVATE_MARKER", str(failure.exception))

    def test_size_limit(self):
        with patch.object(doctor, "MAX_BODY", 12), self.assertRaises(doctor.SetupError):
            doctor.check_model(MODEL, False)

    def test_untrusted_version_is_never_printed(self):
        self.server.replies["/api/version"] = (
            200,
            "application/json",
            {"version": "PRIVATE_MARKER"},
        )
        with self.assertRaises(doctor.SetupError):
            doctor.check_model(MODEL, True)
        self.assertNotIn("PRIVATE_MARKER", self.console.getvalue())

    def test_refuses_missing_changed_or_malformed_local_models(self):
        for entries in [
            None,
            [],
            [{"name": MODEL, "digest": "f" * 64}],
            [{"name": MODEL, "digest": doctor.MODEL_IDS[MODEL]}],
        ]:
            with self.subTest(entries=entries):
                self.server.replies["/api/tags"] = (
                    200,
                    "application/json",
                    {"models": entries},
                )
                with self.assertRaises(doctor.SetupError):
                    doctor.check_model(MODEL, True)
                self.assertFalse(
                    any(c[1] == "/api/generate" for c in self.server.calls)
                )

    def test_refuses_remote_alias_or_unidentified_format_before_generation(self):
        for details in [
            {"details": {"format": "gguf"}, "remote_host": "remote.invalid"},
            {"remote_model": "example"},
            {},
            {"details": {"format": "other"}},
        ]:
            with self.subTest(details=details):
                self.server.replies["/api/show"] = (200, "application/json", details)
                with self.assertRaises(doctor.SetupError):
                    doctor.check_model(MODEL, True)
                self.assertFalse(
                    any(c[1] == "/api/generate" for c in self.server.calls)
                )

    def test_refuses_empty_unfinished_wrong_model_or_remote_reply(self):
        for change in [
            {"response": " "},
            {"done": False},
            {"model": "other"},
            {"remote_host": "remote.invalid"},
        ]:
            with self.subTest(change=change):
                answer = {
                    "done": True,
                    "model": MODEL,
                    "response": "PRIVATE_MARKER",
                    **change,
                }
                self.server.replies["/api/generate"] = (200, "application/json", answer)
                with self.assertRaises(doctor.SetupError):
                    doctor.check_model(MODEL, True)
                self.assertNotIn("PRIVATE_MARKER", self.console.getvalue())

    def test_rejects_unknown_model_and_routes_before_network_access(self):
        with self.assertRaises(doctor.SetupError):
            doctor.check_model("other:cloud", True)
        for method, route in [
            ("POST", "/api/pull"),
            ("DELETE", "/api/tags"),
            ("GET", "http://example.invalid/api/tags"),
        ]:
            with self.assertRaises(doctor.SetupError):
                doctor.request_json(method, route)
        self.assertEqual(self.server.calls, [])

    def test_connection_refusal_and_timeout_have_private_cli_errors(self):
        for error in [
            ConnectionRefusedError("PRIVATE_MARKER"),
            TimeoutError("PRIVATE_MARKER"),
        ]:
            with (
                self.subTest(error=type(error).__name__),
                patch.object(doctor.sys, "prefix", "test-venv"),
            ):
                with patch.object(
                    doctor.http.client.HTTPConnection, "connect", side_effect=error
                ):
                    self.assertEqual(doctor.main(["--model", MODEL, "--smoke"]), 1)
                self.assertNotIn("PRIVATE_MARKER", self.console.getvalue())
                self.assertNotIn("Traceback", self.console.getvalue())

    def test_cli_invalid_argument_is_not_echoed(self):
        with self.assertRaises(SystemExit) as failure:
            doctor.main(["--model", "PRIVATE_MARKER"])
        self.assertEqual(failure.exception.code, 2)
        self.assertNotIn("PRIVATE_MARKER", self.console.getvalue())

    def test_cli_identifies_outside_venv_before_contacting_ollama(self):
        with patch.object(doctor.sys, "prefix", doctor.sys.base_prefix):
            self.assertEqual(doctor.main(["--model", MODEL]), 1)
        self.assertEqual(self.server.calls, [])
