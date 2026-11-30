import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from docx import Document
from openpyxl import Workbook
from PySide6.QtWidgets import QApplication
from jarvis_local.storage.vault import Vault
from jarvis_local.tools import documents
from jarvis_local.ui.window import Window
from jarvis_local.brain.client import Request
from jarvis_local.security import workspace


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.v = Vault(Path(self.tmp.name) / "vault", "desktop test password")
        self.addCleanup(self.v.db.close)
        self.w = Window(self.v)
        self.w.show()
        self.app.processEvents()
        self.addCleanup(self.w.close)

    def test_default_and_offline_planner(self):
        self.assertEqual(self.w.tabs.count(), 7)
        self.assertEqual(self.w.model.currentText(), "qwen3:1.7b")
        self.assertFalse(self.w.listener.active())
        self.assertFalse(self.w.prefs.get("tools"))
        self.w.perform("new_task", {"title": "Finish portfolio", "due": "2027-01-01"})
        self.assertIn("Finish portfolio", self.w.entries.item(0).text())

    def test_render_and_source_history(self):
        with patch("jarvis_local.ui.chat.notice", return_value=True):
            self.w.attach("Web", "Official source", "untrusted content")
        self.w.prefs["tools"] = ["remember"]
        with patch("jarvis_local.ui.chat.client.stream", return_value=[]) as response:
            self.w.prompt.setPlainText("Summarize")
            self.w.send()
            tag, data = self.w.events.get(timeout=5)
            self.assertEqual(tag, "done")
            self.w.finish(data)
            self.assertFalse(response.call_args.args[2])
        self.w.new()
        self.w.open_chat(self.w.history.item(0))
        self.assertEqual(self.w.source["origin"], "Web")
        self.w.job = Request()
        self.w.finish(
            (
                [{"function": {"name": "remember", "arguments": {"text": "unsafe"}}}],
                False,
                ("remember",),
            )
        )
        self.assertFalse(self.v.rows("Memory"))

    def test_stream_finish_cancel_and_storage(self):
        self.w.prompt.setPlainText("Test chat")

        def fake(model, messages, enabled, req, emit):
            emit("A **local** reply.")
            return []

        with patch("jarvis_local.ui.chat.client.stream", side_effect=fake):
            self.w.send()
            for _ in range(100):
                self.w.poll()
                if not self.w.job:
                    break
                import time

                time.sleep(0.01)
        self.assertEqual(self.w.last_reply(), "A **local** reply.")
        self.assertIn("local", self.w.view.toPlainText())
        self.assertEqual(len(self.v.rows("Chat")), 1)
        req = Request()
        self.w.job = req
        self.w.stop()
        self.w.finish(
            (
                [{"function": {"name": "remember", "arguments": {"text": "x"}}}],
                False,
                ("remember",),
            )
        )
        self.assertFalse(self.v.rows("Memory"))

    def test_text_and_word_conversions(self):
        data = documents.word("# Heading\nFirst paragraph.")
        out = documents.edit_word(data, "Replace paragraph", 1, "New paragraph.")
        self.assertIn("First paragraph", documents.text("src.docx", data))
        self.assertIn("New paragraph", documents.text("out.docx", out))
        bold = documents.edit_word(data, "Bold headings")
        self.assertTrue(Document(io.BytesIO(bold)).paragraphs[0].runs[0].bold)
        field = documents.edit_word(data, "Insert contents field")
        self.assertIn("contents", documents.text("toc.docx", field))
        outputs = [documents.text_pdf("A portfolio"), documents.word_pdf(data)]
        self.assertIn("Heading", documents.text("result.pdf", outputs[1]))
        merged = documents.pdf([(b, 0, None) for b in outputs], True)
        self.assertIn(
            "portfolio", documents.text("result.pdf", documents.pdf([(merged, 0, 1)]))
        )
        book = Workbook()
        book.active["A1"] = "Status"
        stream = io.BytesIO()
        book.save(stream)
        self.assertIn("Status", documents.text("example.xlsx", stream.getvalue()))

    def test_natural_edit_requires_preview(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory(dir=Path.home() if os.name == "nt" else None) as folder:
            self.w.folder = Path(folder)
            data = documents.word("# Introduction\nHello")
            (Path(folder) / "Draft.docx").write_bytes(data)
            self.w.source = {
                "origin": "Document",
                "title": "Draft.docx",
                "excerpt": "Introduction",
                "digest": __import__("hashlib").sha256(data).hexdigest(),
            }
            for accept in (False, True):
                self.w.prompt.setPlainText("make the headings bold")
                with patch("jarvis_local.ui.actions.notice", return_value=accept):
                    self.w.safe(self.w.send)
                self.assertEqual(
                    len(workspace.enumerate_files(folder)), 2 if accept else 1
                )
                self.assertEqual(workspace.snapshot(folder, "Draft.docx"), data)

    def test_no_crossing_approval(self):
        self.w.messages = [{"role": "user", "content": "Save a note"}]
        self.w.prefs["tools"] = ["add_note"]
        self.w.job = Request()
        with patch.object(self.w, "review", return_value=False):
            self.w.finish(
                (
                    [{"function": {"name": "add_note", "arguments": {"text": "note"}}}],
                    False,
                    ("add_note",),
                )
            )
        self.assertFalse(self.v.rows("Note"))
