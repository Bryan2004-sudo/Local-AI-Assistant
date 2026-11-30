"""Planner, user-approved actions, reminders and web requests."""

import json
import threading
import time
from datetime import date
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QListWidgetItem
from jarvis_local.security.permissions import propose, dispatch
from jarvis_local.plugins.registry import REGISTERED
from jarvis_local.tools import planner, web, system
from .common import notice, ask


class Productivity:
    def review(self, proposal):
        return notice(
            self,
            "Approve " + proposal.name,
            "Make this change?\n\n"
            + json.dumps(json.loads(proposal.encoded), indent=2, ensure_ascii=False),
            True,
        )

    def perform(self, name, a):
        if name == "briefing":
            return planner.briefing(self.v)
        if name == "new_goal":
            planner.add_plan(self.v, a["title"], a["due"], a["milestones"])
        elif name in ("new_task", "add_note", "remember"):
            kind = {"new_task": "Task", "add_note": "Note", "remember": "Memory"}[name]
            title = a.get("text", a.get("title"))
            body = (
                planner.encode({"due": a["due"], "done": False})
                if name == "new_task"
                else ""
            )
            self.v.change(
                lambda db: db.execute(
                    "insert into records(kind,title,body) values(?,?,?)",
                    (kind, title, body),
                ),
                kind + " saved",
            )
        elif name == "focus":
            self.deadline = time.monotonic() + a["minutes"] * 60
            self.activity("Focus timer started")
        elif name == "clipboard":
            QApplication.clipboard().setText(a["text"])
            self.activity("Clipboard updated")
        else:
            raise ValueError("Unavailable action.")
        self.refresh()
        return {
            "new_goal": "Goal and milestones saved.",
            "new_task": "Task saved.",
            "add_note": "Note saved.",
            "remember": "Approved memory saved.",
            "focus": "Focus timer started.",
            "clipboard": "Copied to clipboard.",
        }[name]

    def add_entry(self, kind):
        if kind == "Check-in":
            today = date.today().isoformat()
            if any(t == today for _, t, _ in self.v.rows("Check-in")):
                self.status("Already checked in today.")
                return
            if notice(self, "Check in", "Record today's check-in?", True):
                self.v.add(kind, today, "")
                self.refresh()
            return
        name = {
            "Goal": "new_goal",
            "Task": "new_task",
            "Note": "add_note",
            "Memory": "remember",
            "Focus timer": "focus",
        }[kind]
        if kind == "Focus timer":
            a = {"minutes": int(ask(self, kind, "Minutes (1–180)", value="25"))}
        elif kind in ("Note", "Memory"):
            a = {"text": ask(self, kind, "Text to save", True)}
        else:
            a = {
                "title": ask(self, kind, "Title"),
                "due": ask(
                    self, kind, "Due date (YYYY-MM-DD)", value=date.today().isoformat()
                ),
            }
            if kind == "Goal":
                raw = ask(
                    self,
                    "Milestones",
                    "One milestone per line. End each line with | YYYY-MM-DD.",
                    True,
                    "First milestone | " + a["due"],
                )
                a["milestones"] = []
                for line in raw.splitlines():
                    t, d = line.rsplit("|", 1)
                    a["milestones"].append({"title": t.strip(), "due": d.strip()})
        dispatch(
            propose(name, a, REGISTERED), REGISTERED, False, self.review, self.perform
        )

    def refresh_entries(self):
        self.entries.clear()
        for kind in ("Goal", "Task", "Note", "Memory", "Check-in"):
            for ident, title, body in self.v.rows(kind):
                data = planner.info(body)
                prefix = "✓ " if data.get("done") else ""
                row = QListWidgetItem(
                    prefix + kind + " · " + title + "  " + data.get("due", "")
                )
                row.setData(Qt.UserRole, (kind, ident, title))
                self.entries.addItem(row)
        self.brief.setPlainText(
            planner.briefing(self.v)
            + "".join(
                "\n\nWeb · " + host + "\n" + value
                for host, value in self.brief_web.items()
            )
        )

    def edit_entry(self, delete=False):
        item = self.entries.currentItem()
        if not item:
            return
        kind, ident, title = item.data(Qt.UserRole)
        if delete:
            if kind == "Goal" and any(
                planner.info(b).get("parent") == ident
                for _, _, b in self.v.rows("Task")
            ):
                raise ValueError("Remove this goal's milestones first.")
            if (
                notice(
                    self,
                    "Delete entry",
                    f"Permanently delete this {kind.lower()}?\n{title}",
                    True,
                )
                and ask(self, "Confirm deletion", "Type DELETE to confirm") == "DELETE"
            ):
                self.v.change(
                    lambda db: db.execute(
                        "delete from records where id=? and kind=?", (ident, kind)
                    ),
                    "Planner entry deleted",
                )
        elif kind in ("Goal", "Task") and notice(
            self, "Complete entry", "Mark complete?\n" + title, True
        ):
            planner.complete(self.v, kind, ident)
        self.refresh()

    def reminders(self):
        if self.deadline:
            left = max(0, int(self.deadline - time.monotonic()))
            self.focus_label.setText(f"Focus timer · {left // 60:02}:{left % 60:02}")
            if not left:
                self.deadline = 0
                self.notify("Focus session complete.")
        if time.monotonic() < self.next_reminder:
            return
        self.next_reminder = time.monotonic() + 60
        today = date.today()
        if self.prefs.get("reminders") and self.reminded != today:
            self.reminded = today
            due = sum(
                1
                for _, _, b in self.v.rows("Task")
                if not planner.info(b).get("done")
                and planner.info(b).get("due", "9999") <= today.isoformat()
            )
            if due:
                self.notify(
                    f"{due} task(s) due today or overdue. Open Planner to review."
                )
            freq = self.prefs.get("checkin", "Off")
            if (
                freq == "Daily" or freq == "Weekly (Monday)" and today.weekday() == 0
            ) and not any(
                t == today.isoformat() for _, t, _ in self.v.rows("Check-in")
            ):
                self.notify("Time for your goal check-in.")
        if self.folder and self.prefs.get("hiring"):
            matches = {name for name, _ in system.hiring(self.folder)}
            if matches - self.seen_mail:
                self.notify(
                    "A workspace email mentions hiring. Open Files → Hiring emails."
                )
            self.seen_mail = matches

    def online(self):
        if self.net_running or time.monotonic() < self.net_after:
            self.status("Wait a moment before another web request.")
            return
        mode = self.web_mode.currentText()
        query = self.query.text().strip()
        if mode == "Read URL":
            web.target(query, web.READ_HOSTS)
        if mode in ("Search web", "Search Wikipedia") and not 0 < len(query) <= 200:
            raise ValueError("Enter a query of up to 200 characters.")
        if mode == "Weather":
            coords = tuple(map(float, query.split(",")))
            if len(coords) != 2 or not (
                -90 <= coords[0] <= 90 and -180 <= coords[1] <= 180
            ):
                raise ValueError("Enter latitude, longitude.")
        host = {
            "Search web": "html.duckduckgo.com",
            "Search Wikipedia": "en.wikipedia.org",
            "World headlines": "feeds.bbci.co.uk",
            "Weather": "api.open-meteo.com",
            "Read URL": query,
        }.get(mode)
        sent = "" if mode == "World headlines" else query
        if not notice(
            self, "Send online", "Send this request to " + host + "?\n" + sent, True
        ):
            return
        if (
            ask(self, "Confirm online request", "Type SEND to contact " + host)
            != "SEND"
        ):
            return
        self.net_running = True
        self.net_after = time.monotonic() + 4
        self.web_data = None
        self.web_result.setPlainText("Contacting " + host + "…")

        def fetch():
            try:
                if mode == "Weather":
                    result = web.weather(*coords)
                elif mode == "Read URL":
                    result = web.read(query)
                else:
                    items = (
                        web.search(query)
                        if mode == "Search web"
                        else web.encyclopedia(query)
                        if mode == "Search Wikipedia"
                        else web.headlines()
                    )
                    result = "\n\n".join(
                        f"[{i}] {t}\n{u}" for i, (t, u) in enumerate(items, 1)
                    )
                self.events.put(("web", (host, result, True)))
            except Exception:
                self.events.put(
                    (
                        "web",
                        (
                            host,
                            "Source unavailable. Check the connection, try a shorter query or use Wikipedia.",
                            False,
                        ),
                    )
                )

        threading.Thread(target=fetch, daemon=True).start()
