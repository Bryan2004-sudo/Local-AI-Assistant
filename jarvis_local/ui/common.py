"""Shared native controls. All untrusted content is displayed as plain text or inert markdown."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
)

DARK = """
QWidget { background:#13232f; color:#e6eff3; font-family:"Segoe UI",sans-serif; font-size:14px; }
QMainWindow,QTabWidget::pane {background:#13232f;}
QTabBar::tab {padding:10px 14px;background:#172d3c;}
QTabBar::tab:selected {color:#82e8cf;border-bottom:2px solid #58cbb2;}
QPushButton {background:#234354;border:1px solid #496878;border-radius:5px;padding:6px 10px;}
QPushButton:hover {background:#2e5368;} QPushButton:checked {border-color:#63d1b6;}
QPushButton:disabled {color:#87959b;background:#22333b;}
QLineEdit,QTextEdit,QPlainTextEdit,QTextBrowser,QListWidget,QComboBox,QSpinBox {
 background:#0f1e29;border:1px solid #395260;border-radius:5px;padding:5px;}
QLabel#micLive {color:#ffe0ac;background:#533722;padding:6px;}
QLabel#micOff {color:#a8b8bf;padding:6px;}
QToolTip {background:#233b4b;color:white;}
"""


class Cancelled(Exception):
    pass


def button(layout, label, fn):
    b = QPushButton(label)
    b.clicked.connect(lambda checked=False: fn())
    layout.addWidget(b)
    return b


def bar(parent):
    layout = QHBoxLayout()
    parent.addLayout(layout)
    return layout


def label(text):
    l = QLabel(text)
    l.setTextFormat(Qt.PlainText)
    l.setWordWrap(True)
    return l


def notice(parent, title, body, question=False):
    box = QMessageBox(parent)
    box.setTextFormat(Qt.PlainText)
    box.setWindowTitle(title)
    box.setText(body)
    if question:
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
    else:
        box.setStandardButtons(QMessageBox.Ok)
    return box.exec() == QMessageBox.Yes


def ask(parent, title, body, multiline=False, value=""):
    if multiline:
        text, ok = QInputDialog.getMultiLineText(parent, title, body, value)
    else:
        text, ok = QInputDialog.getText(parent, title, body, text=value)
    if not ok:
        raise Cancelled()
    return text.strip()


def choice(parent, title, items):
    if not items:
        raise ValueError("There are no matching entries.")
    value, ok = QInputDialog.getItem(parent, title, title, items, 0, False)
    if not ok:
        raise Cancelled()
    return value


class Prompt(QPlainTextEdit):
    def keyPressEvent(self, event):
        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and not event.modifiers() & Qt.ShiftModifier
        ):
            self.window().safe(self.window().send)
        else:
            super().keyPressEvent(event)


class Reader(QTextDocument):
    def loadResource(self, kind, url):
        return None


class Transcript(QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setDocument(Reader(self))
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)

    def draw(self, messages, answer="", source=""):
        def safe(value):
            # Image syntax stays literal. The document also has an empty resource loader.
            return value.replace("<", "&lt;").replace(">", "&gt;").replace("![", "!\\[")

        blocks = []
        for msg in messages:
            who = "You" if msg["role"] == "user" else "Nova"
            blocks.append("**" + who + "**\n\n" + safe(msg["content"]))
        if answer:
            blocks.append("**Nova**\n\n" + safe(answer))
        if source:
            blocks.append(safe(source))
        text = "\n\n---\n\n".join(blocks)
        self.document().setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownNoHTML)
        self.moveCursor(QTextCursor.End)
