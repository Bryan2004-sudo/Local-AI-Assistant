import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from cryptography.fernet import InvalidToken
from jarvis_local.security import workspace
from jarvis_local.security.permissions import propose, dispatch, Proposal
from jarvis_local.plugins.registry import REGISTERED
from jarvis_local.storage.vault import Vault
from jarvis_local.tools import web, planner
from jarvis_local.brain.client import local_model


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        # Windows TEMP is within LocalAppData, an explicitly denied workspace.
        self.work = (Path.home() if os.name == "nt" else self.base) / (
            "NovaTests-" + os.urandom(6).hex()
        )
        self.work.mkdir()
        import shutil

        self.addCleanup(shutil.rmtree, self.work)

    def vault(self):
        v = Vault(self.base / "vault", "a test passphrase")
        self.addCleanup(v.db.close)
        return v

    def test_no_general_tool(self):
        for name in ("shell", "exec", "open_url", "overwrite_file"):
            with self.assertRaises(ValueError):
                propose(name, {}, REGISTERED)

    def test_exact_schema(self):
        for args in (
            {"minutes": True},
            {"minutes": 0},
            {"minutes": 2, "command": "x"},
            {},
        ):
            with self.assertRaises(ValueError):
                propose("focus", args, REGISTERED)
        with self.assertRaises(ValueError):
            propose("new_task", {"title": "x", "due": "2026-02-31"}, REGISTERED)

    def test_approval_revalidation(self):
        p = propose("focus", {"minutes": 2}, REGISTERED)
        execute = Mock()
        self.assertIsNone(dispatch(p, REGISTERED, False, lambda _: False, execute))
        execute.assert_not_called()
        with self.assertRaises(ValueError):
            dispatch(p, [], False, lambda _: True, execute)
        with self.assertRaises(ValueError):
            dispatch(
                Proposal("focus", '{"minutes":false}'),
                REGISTERED,
                False,
                lambda _: True,
                execute,
            )
        dispatch(
            propose("briefing", {}, REGISTERED),
            REGISTERED,
            True,
            lambda _: False,
            execute,
        )
        execute.assert_not_called()
        dispatch(p, REGISTERED, False, lambda _: True, execute)
        execute.assert_called_once_with("focus", {"minutes": 2})

    def test_file_policy(self):
        for path in (
            "../x.txt",
            "sub/x.txt",
            "C:\\x.txt",
            "NUL.txt",
            "x.txt:extra",
            "x.txt.",
            "file\n.txt",
        ):
            with self.assertRaises(ValueError):
                workspace.snapshot(self.work, path)
        with self.assertRaises(ValueError):
            workspace.validate(Path.home())
        with self.assertRaises(ValueError):
            workspace.validate(Path(self.work.anchor))
        with self.assertRaises(ValueError):
            workspace.new_copy(self.work, "original.md", b"a")

    def test_preserves_original_and_copies(self):
        src = self.work / "note.md"
        src.write_text("first")
        name = workspace.output_name(".md")
        workspace.new_copy(self.work, name, b"second")
        with self.assertRaises(FileExistsError):
            workspace.new_copy(self.work, name, b"third")
        self.assertEqual(workspace.snapshot(self.work, name), b"second")
        self.assertEqual(workspace.snapshot(self.work, src.name), b"first")
        self.assertEqual(set(workspace.enumerate_files(self.work)), {src.name, name})

    def test_hardlink(self):
        original = self.work / "one.txt"
        original.write_text("private")
        os.link(original, self.work / "two.txt")
        with self.assertRaises((ValueError, OSError)):
            workspace.snapshot(self.work, "two.txt")

    def test_symlink_and_linked_parent(self):
        original = self.base / "outside.txt"
        original.write_text("secret")
        try:
            (self.work / "source.txt").symlink_to(original)
        except OSError:
            self.skipTest("Symlinks unavailable for this Windows account")
        with self.assertRaises((ValueError, OSError)):
            workspace.snapshot(self.work, "source.txt")
        inner = self.work / "sub"
        inner.mkdir()
        (self.work / "alias").symlink_to(inner, target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            workspace.validate(self.work / "alias")

    def test_authenticated_vault_and_rollback(self):
        v = self.vault()
        v.add("Note", "sensitive marker", "private")
        blob = v.encrypted_backup()
        self.assertNotIn(b"sensitive marker", blob)
        self.assertNotIn(b"SQLite format", blob)
        with self.assertRaises(InvalidToken):
            Vault(v.path, "wrong password")
        with patch.object(v, "save", side_effect=OSError()):
            with self.assertRaises(OSError):
                v.add("Note", "should roll back", "")
        self.assertEqual(len(v.rows("Note")), 1)
        with self.assertRaises(InvalidToken):
            v.restore(
                blob[:80] + (b"A" if blob[80:81] != b"A" else b"B") + blob[81:],
                "a test passphrase",
            )
        self.assertEqual(v.encrypted_backup(), blob)

    def test_restore_resets_permissions(self):
        v = self.vault()
        v.apply_settings({"tools": ["remember"], "hiring": True})
        v.add("Note", "original", "")
        backup = v.encrypted_backup()
        v.add("Note", "later", "")
        v.restore(backup, "a test passphrase")
        self.assertEqual([r[1] for r in v.rows("Note")], ["original"])
        self.assertEqual(v.settings(), {})

    def test_atomic_plan(self):
        v = self.vault()
        g = planner.add_plan(
            v, "portfolio", "2027-01-15", [{"title": "draft", "due": "2027-01-01"}]
        )
        with self.assertRaises(ValueError):
            planner.complete(v, "Goal", g)
        planner.complete(v, "Task", v.rows("Task")[0][0])
        planner.complete(v, "Goal", g)
        self.assertIn("1/1 milestones", planner.briefing(v))
        self.assertNotIn("portfolio", str(v.rows("Activity")))

    def test_url_allowlist(self):
        for url in (
            "http://en.wikipedia.org/x",
            "https://en.wikipedia.org.localhost/x",
            "https://example.org",
            "https://user@en.wikipedia.org/a",
            "https://en.wikipedia.org:444/a",
        ):
            with self.assertRaises(ValueError):
                web.target(url, web.READ_HOSTS)
        self.assertEqual(
            web.target("https://en.wikipedia.org/wiki/Test", web.READ_HOSTS),
            ("en.wikipedia.org", "/wiki/Test"),
        )

    def test_dns_private_rejected(self):
        with patch(
            "socket.getaddrinfo",
            return_value=[
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
            ],
        ):
            with self.assertRaises(ValueError):
                web.PublicHTTPS("en.wikipedia.org").connect()

    def test_refuse_cloud_and_wrong_digest(self):
        with (
            patch("jarvis_local.brain.engine.ensure"),
            patch("jarvis_local.brain.client.request_json") as request,
        ):
            request.return_value = {
                "models": [{"name": "qwen3:1.7b", "digest": "f" * 64}]
            }
            with self.assertRaises(Exception):
                local_model("qwen3:1.7b")
            request.side_effect = [
                {
                    "models": [
                        {"name": "qwen3:1.7b", "digest": "8f68893c685c" + "0" * 52}
                    ]
                },
                {"remote_host": "cloud", "details": {"format": "gguf"}},
            ]
            with self.assertRaises(ValueError):
                local_model("qwen3:1.7b")
