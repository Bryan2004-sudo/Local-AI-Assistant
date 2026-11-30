"""Nova's desktop shell. Long-running model and network requests use background workers."""

import os
import queue
import sys
from pathlib import Path
from PySide6.QtCore import (
    Qt,
    QTimer,
    QEvent,
    QLockFile,
    QStandardPaths,
    QAbstractNativeEventFilter,
)
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtTextToSpeech import QTextToSpeech
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QTabWidget,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QListWidget,
    QInputDialog,
    QFileDialog,
    QPushButton,
    QCheckBox,
    QSpinBox,
    QSystemTrayIcon,
    QMenu,
    QStyle,
    QScrollArea,
)
from setup.doctor import MODEL_IDS
from jarvis_local.security import workspace
from jarvis_local.storage.vault import Vault
from jarvis_local.tools import system
from jarvis_local.voice import english_accuracy
from jarvis_local.voice.english_accuracy import Listener
from jarvis_local.plugins.registry import REGISTERED
from . import actions
from .common import DARK, Prompt, Transcript, notice, ask, Cancelled, label, button, bar
from .chat import Chat
from .productivity import Productivity


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.registered = False
        if os.name == "nt":
            import ctypes

            self.registered = bool(
                ctypes.windll.user32.RegisterHotKey(None, 0x4E56, 0x4002, 0x20)
            )
            if self.registered:
                QApplication.instance().installNativeEventFilter(self)

    def nativeEventFilter(self, event_type, message):
        if self.registered:
            from ctypes.wintypes import MSG

            msg = MSG.from_address(int(message))
            if msg.message == 0x312 and msg.wParam == 0x4E56:
                QTimer.singleShot(0, self.window.hotmic)
                return True, 0
        return False, 0

    def release(self):
        if self.registered:
            import ctypes

            QApplication.instance().removeNativeEventFilter(self)
            ctypes.windll.user32.UnregisterHotKey(None, 0x4E56)
            self.registered = False


class Window(QMainWindow, Chat, Productivity):
    def __init__(self, vault):
        super().__init__()
        self.v = vault
        self.prefs = vault.settings()
        self.events = queue.Queue(maxsize=512)
        self.listener = Listener(self.events)
        self.voice_pending = False
        self.barge_session = False
        self.brief_web = {}
        self.tts = QTextToSpeech(self)
        self.default_voice = self.tts.voice()
        self.job = None
        self.chat_id = None
        self.messages = []
        self.source = None
        self.answer = ""
        self.folder = None
        self.deadline = 0
        self.next_reminder = 0
        self.reminded = None
        self.seen_mail = set()
        self.net_running = False
        self.net_after = 0
        self.web_data = None
        self.setWindowTitle("Nova | JARVIS-Local")
        self.resize(950, 740)
        host = QWidget()
        self.setCentralWidget(host)
        layout = QVBoxLayout(host)
        self.mic = label("Microphone off")
        layout.addWidget(self.mic)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        chat = self.page("Chat")
        self.origin = label("Local model")
        chat.addWidget(self.origin)
        self.view = Transcript()
        chat.addWidget(self.view, 1)
        self.prompt = Prompt()
        self.prompt.setMaximumHeight(90)
        self.prompt.setPlaceholderText("Message Nova · Shift+Enter for a new line")
        chat.addWidget(self.prompt)
        row = bar(chat)
        for title, fn in (
            ("Send", self.send),
            ("Stop", self.stop),
            ("Copy reply", self.copy_reply),
            ("New chat", self.new),
            ("Edit Word copy", lambda: actions.run(self, "Edit Word copy")),
        ):
            self.btn(row, title, fn)
        row = bar(chat)
        self.btn(row, "Dictate", self.hotmic)
        hold = QPushButton("Hold to talk")
        row.addWidget(hold)
        hold.pressed.connect(lambda: self.safe(lambda: self.record(hold=True)))
        hold.released.connect(lambda: self.listener.stop())
        self.btn(row, "Listen for “Hey Nova”", lambda: self.record(wake=True))
        self.btn(row, "Mic off", self.disarm)
        hist = self.page("History")
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Search messages")
        hist.addWidget(self.filter)
        self.history = QListWidget()
        hist.addWidget(self.history)
        self.history.itemDoubleClicked.connect(
            lambda item: self.safe(lambda: self.open_chat(item))
        )
        self.filter.textChanged.connect(self.refresh_history)
        self.btn(hist, "Delete selected conversation", self.delete_chat)
        plan = self.page("Planner")
        self.brief = self.output_box(plan)
        self.brief.setMinimumHeight(110)
        row = bar(plan)
        self.btn(
            row,
            "Add headlines to briefing",
            lambda: self.brief_request("World headlines"),
        )
        self.btn(row, "Add weather to briefing", lambda: self.brief_request("Weather"))
        self.entries = QListWidget()
        plan.addWidget(self.entries)
        row = bar(plan)
        for k in ("Goal", "Task", "Note", "Memory", "Check-in", "Focus timer"):
            self.btn(row, k, lambda k=k: self.add_entry(k))
        row = bar(plan)
        self.btn(row, "Mark complete", self.edit_entry)
        self.btn(row, "Delete selected", lambda: self.edit_entry(True))
        self.focus_label = label("Focus timer ready")
        plan.addWidget(self.focus_label)
        files = self.page("Files")
        self.workspace_label = label("")
        files.addWidget(self.workspace_label)
        self.btn(files, "Choose workspace", self.choose_folder)
        row = bar(files)
        self.action = QComboBox()
        self.action.addItems(
            [
                *actions.ACTIONS,
                "Hiring emails",
                "Open workspace",
                "Open Calculator",
                "Open Notepad",
            ]
        )
        row.addWidget(self.action, 1)
        self.btn(row, "Run", self.file_action)
        self.output = self.output_box(files)
        web_page = self.page("Web")
        row = bar(web_page)
        self.web_mode = QComboBox()
        self.web_mode.addItems(
            ["Search web", "Search Wikipedia", "Read URL", "World headlines", "Weather"]
        )
        row.addWidget(self.web_mode)
        self.query = QLineEdit()
        self.query.setPlaceholderText(
            "Search, allowed HTTPS URL, or latitude, longitude"
        )
        row.addWidget(self.query)
        self.btn(row, "Go", self.online)
        self.web_result = self.output_box(web_page)
        self.btn(web_page, "Discuss result locally", self.discuss_web)
        prefs = self.page("Settings", scroll=True)
        self.settings_workspace = label("")
        prefs.addWidget(self.settings_workspace)
        self.btn(prefs, "Change document workspace", self.choose_folder)
        self.model = self.setting_combo(prefs, "Installed Ollama model", MODEL_IDS)
        self.tone = self.setting_combo(
            prefs, "Conversation tone", ["Friendly", "Professional", "Concise"]
        )
        self.theme = self.setting_combo(prefs, "Theme", ["Dark", "System"])
        self.input_mic = self.setting_combo(prefs, "Input microphone", english_accuracy.input_names())
        self.speech_model = self.setting_combo(prefs, "Speech recognition", [english_accuracy.AUTO_MODEL, english_accuracy.SMALL_MODEL])
        self.auto_voice = self.check(
            prefs, "Send finished dictation to local chat automatically"
        )
        self.speech = self.check(prefs, "Speak replies aloud using the device")
        self.barge = self.check(
            prefs,
            "Hands-free voice turns after I arm the mic (use headphones to interrupt speech)",
        )
        voices = ["System default", *(v.name() for v in self.tts.availableVoices())]
        self.voice = self.setting_combo(prefs, "Speaking voice", voices)
        row = bar(prefs)
        row.addWidget(label("Speech rate (−10 to 10)"))
        self.rate = QSpinBox()
        self.rate.setRange(-10, 10)
        row.addWidget(self.rate)
        row.addWidget(label("Volume (%)"))
        self.volume = QSpinBox()
        self.volume.setRange(0, 100)
        row.addWidget(self.volume)
        self.remind = self.check(
            prefs, "Show due-task and check-in notifications while Nova is running"
        )
        self.checkin = self.setting_combo(
            prefs, "Check-in reminder", ["Off", "Daily", "Weekly (Monday)"]
        )
        self.watch = self.check(
            prefs,
            "Notify about hiring subjects in workspace .eml files (once per session)",
        )
        self.startup = self.check(prefs, "Open Nova at Windows sign-in")
        self.startup.setEnabled(os.name == "nt")
        prefs.addWidget(
            label(
                "Actions Nova may propose in a source-free chat. Each change still needs your approval."
            )
        )
        self.grants = {
            n: self.check(prefs, n + " · " + t.tier) for n, t in REGISTERED.items()
        }
        self.btn(prefs, "Apply settings", self.save_prefs)
        act = self.page("Activity")
        self.log = self.output_box(act)
        self.tray = QSystemTrayIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon), self
        )
        self.tray.setToolTip("Nova")
        menu = QMenu(self)
        menu.addAction("Show Nova", self.showNormal)
        menu.addAction("Quit", self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: (
                self.showNormal()
                if reason == QSystemTrayIcon.ActivationReason.Trigger
                else None
            )
        )
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.keys = []
        self.hotkey = Hotkey(self)
        if not self.hotkey.registered:
            self.shortcut("Ctrl+Space", self.hotmic)
        self.shortcut("Escape", self.stop)
        self.read_prefs()
        self.refresh()
        self.clock = QTimer(self)
        self.clock.timeout.connect(lambda: self.safe(self.poll))
        self.clock.start(65)

    def shortcut(self, key, fn):
        s = QShortcut(QKeySequence(key), self)
        s.activated.connect(lambda: self.safe(fn))
        self.keys.append(s)

    def check(self, layout, title):
        widget = QCheckBox(title)
        layout.addWidget(widget)
        return widget

    def setting_combo(self, layout, title, options):
        row = bar(layout)
        row.addWidget(label(title))
        widget = QComboBox()
        widget.addItems(list(options))
        row.addWidget(widget)
        return widget

    def output_box(self, layout):
        box = QPlainTextEdit()
        box.setReadOnly(True)
        layout.addWidget(box, 1)
        return box

    def btn(self, layout, title, fn):
        return button(layout, title, lambda: self.safe(fn))

    def safe(self, fn):
        try:
            return fn()
        except Cancelled:
            pass
        except Exception:
            self.status(
                "Could not finish. Check the selected file, permissions, input format or available space."
            )
        return None

    def page(self, title, scroll=False):
        inner = QWidget()
        layout = QVBoxLayout(inner)
        if scroll:
            holder = QScrollArea()
            holder.setWidgetResizable(True)
            holder.setWidget(inner)
            self.tabs.addTab(holder, title)
        else:
            self.tabs.addTab(inner, title)
        return layout

    def status(self, message):
        self.statusBar().showMessage(message)

    def notify(self, message):
        self.status(message)
        if self.tray.isVisible():
            self.tray.showMessage("Nova", message)

    def activity(self, message):
        self.v.change(lambda db: None, message)
        self.refresh()

    def refresh(self):
        self.refresh_history()
        self.refresh_entries()
        self.log.setPlainText(
            "\n".join(t + "  " + b for _, t, b in self.v.rows("Activity")[:200])
        )

    def delete_chat(self):
        item = self.history.currentItem()
        if not item or self.job:
            return
        ident, _ = item.data(Qt.UserRole)
        if (
            notice(
                self,
                "Delete conversation",
                "Permanently delete this conversation?\n" + item.text(),
                True,
            )
            and ask(self, "Confirm deletion", "Type DELETE") == "DELETE"
        ):
            self.v.change(
                lambda db: db.execute(
                    "delete from records where id=? and kind='Chat'", (ident,)
                ),
                "Conversation deleted",
            )
            if self.chat_id == ident:
                self.new()
            self.refresh()

    def choose_folder(self):
        if self.job or self.listener.active():
            return
        candidate = QFileDialog.getExistingDirectory(
            self, "Choose a dedicated local workspace"
        )
        if not candidate:
            return
        root = workspace.validate(candidate)
        if notice(
            self,
            "Approve workspace",
            "Allow Nova to read supported files directly inside this folder? Writes ask separately.\n"
            + str(root),
            True,
        ):
            self.prefs = {**self.prefs, "workspace": str(root), "hiring": False}
            self.v.apply_settings(self.prefs)
            self.seen_mail.clear()
            self.read_prefs()
            self.refresh()

    def file_action(self):
        a = self.action.currentText()
        if a == "Restore encrypted backup" and self.net_running:
            raise ValueError("Web request active.")
        if a == "Hiring emails":
            self.output.setPlainText(
                "\n".join(t + " · " + n for n, t in system.hiring(self.folder))
                or "No matching hiring subjects."
            )
            return
        if a == "Open workspace":
            root = workspace.validate(self.folder)
            if os.name == "nt" and notice(
                self, a, "Show this approved folder in Explorer?\n" + str(root), True
            ):
                import subprocess

                with workspace.pinned(root):
                    subprocess.Popen(
                        [
                            str(Path(os.environ["SystemRoot"]) / "explorer.exe"),
                            str(root),
                        ],
                        shell=False,
                    )
            return
        if a.startswith("Open "):
            if notice(self, a, "Launch " + a[5:] + "?", True):
                system.open_app(a[5:])
                self.activity("Approved app opened")
            return
        actions.run(self, a)

    def read_prefs(self):
        p = self.prefs
        try:
            self.folder = workspace.validate(p.get("workspace"))
        except (OSError, ValueError):
            self.folder = None
        self.workspace_label.setText(
            "Workspace · " + str(self.folder)
            if self.folder
            else "Choose a dedicated folder containing documents you want Nova to access."
        )
        self.settings_workspace.setText(self.workspace_label.text())
        self.model.setCurrentText(p.get("model", "qwen3:1.7b"))
        self.tone.setCurrentText(p.get("tone", "Friendly"))
        self.theme.setCurrentText(p.get("theme", "Dark"))
        QApplication.instance().setStyleSheet(
            DARK if self.theme.currentText() == "Dark" else ""
        )
        chosen_input = p.get("input_mic", english_accuracy.DEFAULT_INPUT)
        if self.input_mic.findText(chosen_input) < 0:
            self.input_mic.addItem(chosen_input)
        self.input_mic.setCurrentText(chosen_input)
        self.speech_model.setCurrentText(p.get("speech_model", english_accuracy.AUTO_MODEL))
        self.auto_voice.setChecked(bool(p.get("auto_voice")))
        self.speech.setChecked(bool(p.get("speaker")))
        self.barge.setChecked(bool(p.get("barge")))
        self.watch.setChecked(bool(p.get("hiring")))
        self.remind.setChecked(bool(p.get("reminders")))
        self.checkin.setCurrentText(p.get("checkin", "Off"))
        self.startup.setChecked(bool(p.get("startup")))
        self.rate.setValue(p.get("rate", 0))
        self.volume.setValue(p.get("volume", 80))
        self.voice.setCurrentText(p.get("voice", "System default"))
        if self.voice.currentText() == "System default":
            self.tts.setVoice(self.default_voice)
        for v in self.tts.availableVoices():
            if v.name() == self.voice.currentText():
                self.tts.setVoice(v)
                break
        self.tts.setRate(self.rate.value() / 10)
        self.tts.setVolume(self.volume.value() / 100)
        for n, cb in self.grants.items():
            cb.setChecked(n in p.get("tools", []))
        self.indicator(False)

    def save_prefs(self):
        if self.listener.active() or self.job:
            self.status(
                "Finish the current turn or recording before applying settings."
            )
            return
        p = {
            **self.prefs,
            "model": self.model.currentText(),
            "tone": self.tone.currentText(),
            "theme": self.theme.currentText(),
            "input_mic": self.input_mic.currentText(),
            "speech_model": self.speech_model.currentText(),
            "auto_voice": self.auto_voice.isChecked(),
            "speaker": self.speech.isChecked(),
            "barge": self.barge.isChecked(),
            "voice": self.voice.currentText(),
            "rate": self.rate.value(),
            "volume": self.volume.value(),
            "reminders": self.remind.isChecked(),
            "checkin": self.checkin.currentText(),
            "hiring": self.watch.isChecked(),
            "startup": self.startup.isChecked(),
            "tools": [n for n, c in self.grants.items() if c.isChecked()],
        }
        import json

        if not notice(
            self,
            "Save settings",
            "Apply these preferences?\n" + json.dumps(p, indent=2, ensure_ascii=False),
            True,
        ):
            return
        startup_change = os.name == "nt" and p["startup"] != bool(
            self.prefs.get("startup")
        )
        if (
            startup_change
            and ask(
                self,
                "Windows sign-in",
                "Type APPLY to change the Windows sign-in entry",
            )
            != "APPLY"
        ):
            return
        if startup_change:
            system.startup(p["startup"])
        try:
            self.v.apply_settings(p)
        except Exception:
            if startup_change:
                system.startup(bool(self.prefs.get("startup")))
            raise
        self.prefs = p
        self.read_prefs()
        self.refresh()
        self.tts.stop()
        self.next_reminder = 0
        self.status("Settings saved")

    def after_restore(self):
        if self.prefs.get("startup") and os.name == "nt":
            system.startup(False)
        self.prefs = self.v.settings()
        self.deadline = 0
        self.seen_mail.clear()
        self.output.clear()
        self.web_result.clear()
        self.web_data = None
        self.brief_web.clear()
        self.new()
        self.read_prefs()
        self.refresh()

    def brief_request(self, mode):
        self.web_mode.setCurrentText(mode)
        if mode == "Weather":
            self.query.setText(
                ask(self, "Weather", "Enter latitude, longitude (e.g. 14.60, 120.98)")
            )
        self.online()

    def discuss_web(self):
        if self.web_data:
            self.attach("Web", *self.web_data)

    def indicator(self, on, text="Microphone live"):
        self.mic.setObjectName("micLive" if on else "micOff")
        self.mic.setText(text if on else "Microphone off")
        self.mic.style().unpolish(self.mic)
        self.mic.style().polish(self.mic)
        self.mic.repaint()

    def hotmic(self):
        if self.listener.active():
            self.listener.stop()
            return
        self.showNormal()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(120, lambda: self.safe(self.record))

    def disarm(self):
        self.barge_session = False
        self.listener.stop(discard=True)

    def record(self, wake=False, hold=False, during_reply=False):
        if (
            not self.isVisible()
            or not self.isActiveWindow()
            or self.isMinimized()
            or self.listener.active()
            or self.voice_pending
            or self.job
        ):
            return
        if during_reply and (not self.barge_session or not self.isActiveWindow()):
            return
        if not during_reply:
            self.tts.stop()
        path = (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share"))
            / "JARVIS-Local"
            / "voice"
            / "vosk-model-small-en-us-0.15"
        )
        path = english_accuracy.model_path(path, self.prefs.get("speech_model"))
        self.listener.device = self.prefs.get("input_mic", english_accuracy.DEFAULT_INPUT)
        if not (path / "am/final.mdl").is_file():
            self.status("Install the offline speech model using the setup guide.")
            return
        self.indicator(
            True,
            "Opening microphone…",
        )
        self.voice_pending = True
        self.listening_for_wake = wake
        if not during_reply:
            self.barge_session = not hold and bool(
                self.prefs.get("barge") and self.prefs.get("speaker")
            )
        self.listener.start(path, wake, hold, interrupt=during_reply)

    def event(self, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate) and hasattr(
            self, "listener"
        ):
            self.disarm()
        return super().event(event)

    def changeEvent(self, event):
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and hasattr(self, "listener")
        ):
            self.listener.stop(discard=True)
        super().changeEvent(event)

    def poll(self):
        changed = False
        for _ in range(150):
            try:
                tag, data = self.events.get_nowait()
            except queue.Empty:
                break
            if tag == "text" and self.job and not self.job.cancelled.is_set():
                self.answer += data
                changed = True
            elif tag == "done":
                self.finish(data)
                changed = False
            elif tag == "speaking":
                self.tts.stop()
            elif tag == "awake":
                self.tts.stop()
                self.indicator(True, "Microphone live · say your message")
            elif tag == "mic_ready":
                mode = "waiting for Hey Nova" if self.listening_for_wake else "listening"
                self.indicator(True, "Microphone live · " + mode + " · " + data)
            elif tag == "mic_level":
                if not self.listener.stop_flag.is_set():
                    self.status("Microphone input · " + data)
            elif tag == "mic_closed":
                self.indicator(False)
                self.status("Finishing local transcription…")
            elif tag in ("voice", "voice_preview"):
                self.voice_pending = False
                self.indicator(False)
                phrase, error = data
                if self.listener.cancel_flag.is_set():
                    phrase, error = "", ""
                if tag == "voice_preview":
                    self.barge_session = False
                if phrase:
                    self.tabs.setCurrentIndex(0)
                    self.prompt.setPlainText(phrase)
                    if tag == "voice" and self.prefs.get("auto_voice"):
                        self.safe(self.send)
                    else:
                        self.status(error or "Transcript ready. Review it and press Enter.")
                else:
                    self.barge_session = False
                    if error:
                        self.status(error)
            elif tag == "web":
                host, result, ok = data
                self.net_running = False
                self.web_result.setPlainText(
                    result or "No results. Try Wikipedia or a different query."
                )
                self.web_data = (host, result) if ok and result else None
                if self.web_data and host in ("feeds.bbci.co.uk", "api.open-meteo.com"):
                    self.brief_web[host] = result
                if self.web_data:
                    self.activity("Web request completed")
        if changed:
            self.redraw()
        self.reminders()

    def closeEvent(self, event):
        self.clock.stop()
        self.stop()
        self.hotkey.release()
        self.tray.hide()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS-Local")
    app.setStyle("Fusion")
    app.setStyleSheet(DARK)

    def unexpected(*args):
        notice(
            None,
            "Nova",
            "The operation could not finish. Review the settings and retry.",
        )

    sys.excepthook = unexpected
    root = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / "instance.lock"))
    if not lock.tryLock(0):
        notice(None, "Nova", "Another Nova instance is using this vault.")
        return
    path = root / "nova.vault"
    creating = not path.exists()
    prompt = (
        "Create a passphrase of at least 10 characters. Nova saves sent messages and replies in this encrypted vault. Keep the passphrase for future unlocks."
        if creating
        else "Enter your vault passphrase."
    )
    password, ok = QInputDialog.getText(
        None, "Unlock Nova", prompt, QLineEdit.EchoMode.Password
    )
    if not ok:
        return
    if creating:
        if len(password) < 10:
            notice(None, "Nova", "Use at least 10 characters.")
            return
        repeated, ok = QInputDialog.getText(
            None,
            "Confirm passphrase",
            "Enter the new passphrase again.",
            QLineEdit.EchoMode.Password,
        )
        if not ok or repeated != password:
            notice(None, "Nova", "Passphrases did not match.")
            return
    try:
        vault = Vault(path, password)
    except Exception:
        notice(
            None,
            "Nova",
            "Unable to unlock the vault. Check your passphrase and disk space.",
        )
        return
    win = Window(vault)
    win.show()
    app.exec()
    vault.db.close()
