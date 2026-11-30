"""Conversation lifecycle. Only a fresh, source-free turn can propose an action."""

import json
import threading
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QListWidgetItem
from jarvis_local.brain import client
from jarvis_local.security.permissions import propose, dispatch
from .common import notice


class Chat:
    def new(self):
        if self.job:
            return
        self.disarm()
        self.chat_id = None
        self.messages = []
        self.source = None
        self.answer = ""
        self.prompt.clear()
        self.redraw()

    def attach(self, origin, title, text, digest=None):
        if self.job:
            return
        if not text.strip():
            raise ValueError("The source has no readable text.")
        if not notice(
            self,
            "Discuss a source locally",
            "Start a conversation using this excerpt? Model tools are disabled in this conversation.\n\n"
            + title
            + "\n\n"
            + text[:700],
            True,
        ):
            return
        self.new()
        self.source = {"origin": origin, "title": title[:1700], "excerpt": text[:8000]}
        if digest:
            self.source["digest"] = digest
        self.tabs.setCurrentIndex(0)
        self.prompt.setPlainText(
            "Review this source. Quote the relevant evidence and suggest one improvement."
            if origin == "Document"
            else "Summarize the source and identify what it actually supports."
        )
        self.redraw()

    def redraw(self):
        title = (
            "Local model"
            if not self.source
            else self.source["origin"] + " · " + self.source["title"]
        )
        self.origin.setText(title)
        if self.source and self.source["origin"] == "Web":
            supplied = [
                line
                for line in self.source["excerpt"].splitlines()
                if line.startswith("https://")
            ][:5]
            if supplied:
                self.origin.setText(
                    title + "\nRetrieved sources: " + "  ·  ".join(supplied)
                )
        self.view.draw(self.messages[-32:], self.answer)

    def open_chat(self, item):
        if self.job:
            return
        self.disarm()
        self.chat_id, body = item.data(Qt.UserRole)
        self.messages = json.loads(body)
        self.source = next(
            (m["source"] for m in self.messages if m.get("source")), None
        )
        self.answer = ""
        self.prompt.clear()
        self.redraw()
        self.tabs.setCurrentIndex(0)

    def save_chat(self):
        if not self.messages:
            return
        body = json.dumps(self.messages, ensure_ascii=False)
        if self.chat_id:
            self.v.update(self.chat_id, body)
        else:
            self.chat_id = self.v.add("Chat", self.messages[0]["content"][:64], body)
        self.refresh()

    def last_reply(self):
        return next(
            (m["content"] for m in reversed(self.messages) if m["role"] == "assistant"),
            "",
        )

    def send(self):
        prompt = self.prompt.toPlainText().strip()
        if self.job or not prompt:
            return
        if len(prompt) > 4000 or len(self.messages) >= 160:
            self.status(
                "Use up to 4,000 characters per turn and 160 messages per conversation."
            )
            return
        question = " ".join(prompt.casefold().rstrip("?.!").split())
        if question in {"what are my task", "what are my tasks", "what is my task", "show my tasks", "list my tasks", "show my task list"}:
            if self.source:
                reply = "Open a new chat to read Planner tasks outside this source conversation."
            elif "briefing" not in self.prefs.get("tools", []):
                reply = "To see saved tasks here, enable Settings → briefing · Read and click Apply settings. You can also open Planner."
            else:
                from jarvis_local.tools.planner import info
                tasks = [(info(body).get("due") or "No date", title) for _, title, body in self.v.rows("Task") if not info(body).get("done")]
                tasks.sort()
                reply = "Your open Planner tasks:\n" + "\n".join(f"- {title} ({due})" for due, title in tasks) if tasks else "You have no open tasks in Planner."
            self.tts.stop()
            self.messages.extend([{"role":"user","content":prompt},{"role":"assistant","content":reply}])
            self.prompt.clear()
            self.redraw()
            self.save_chat()
            if self.prefs.get("speaker"):
                self.tts.say(reply[:3000])
            return
        if (
            self.source
            and self.source.get("origin") == "Document"
            and self.source["title"].lower().endswith(".docx")
        ):
            from . import actions
            import re

            instruction = prompt.strip().lower().strip(".!?")
            edit = None
            if re.fullmatch(
                r"(?:please )?(?:make (?:the |all )?headings bold|bold (?:the |all )?headings)",
                instruction,
            ):
                edit = "Bold headings"
            elif re.fullmatch(
                r"(?:please )?(?:add|insert) (?:a |the )?table of contents", instruction
            ):
                edit = "Insert contents field"
            elif instruction in ("apply the rewrite", "apply the suggested edit"):
                edit = "Replace paragraph"
            if edit:
                saved = actions.run(
                    self, "Edit Word copy", selected=self.source["title"], edit=edit
                )
                if saved:
                    msg = {"role": "user", "content": prompt}
                    if not self.messages:
                        msg["source"] = self.source
                    self.messages.extend(
                        [
                            msg,
                            {
                                "role": "assistant",
                                "content": "Saved the approved copy as " + saved + ".",
                            },
                        ]
                    )
                    self.prompt.clear()
                    self.redraw()
                    self.save_chat()
                return
        self.tts.stop()
        self.listener.stop(discard=True)
        msg = {"role": "user", "content": prompt}
        if self.source and not self.messages:
            msg["source"] = self.source
        self.messages.append(msg)
        self.prompt.clear()
        self.answer = ""
        self.redraw()
        self.save_chat()
        enabled = () if self.source else tuple(self.prefs.get("tools", []))
        request = client.Request()
        self.job = request
        self.status("Waiting for the local model…")
        model = self.prefs.get("model", "qwen3:1.7b")
        facts = [title for _, title, _ in self.v.rows("Memory")[:8]]
        msgs = client.context_messages(
            self.messages, self.prefs.get("tone", "Friendly"), facts, self.source
        )

        def work():
            calls = []
            error = False
            try:
                calls = client.stream(
                    model,
                    msgs,
                    enabled,
                    request,
                    lambda piece: self.events.put(("text", piece)),
                )
            except Exception:
                error = True
            self.events.put(("done", (calls, error, enabled)))

        threading.Thread(target=work, daemon=True).start()

    def finish(self, data):
        calls, error, enabled = data
        stopped = self.job.cancelled.is_set()
        self.job = None
        result = self.answer
        self.answer = ""
        if error and not stopped:
            result += "\nLocal generation unavailable. Check that Ollama is running on 127.0.0.1 and that the selected model is installed."
        if stopped:
            result += "\n[Stopped]"
        if not stopped and not error and calls and not self.source:
            try:
                tool = calls[0]["function"]
                # The actual action result replaces any prose the model may have guessed.
                proposal = propose(tool["name"], tool["arguments"], enabled)
                result = (
                    dispatch(
                        proposal,
                        self.prefs.get("tools", []),
                        False,
                        self.review,
                        self.perform,
                    )
                    or "Action canceled."
                )
            except (KeyError, TypeError, ValueError):
                result = "Nova could not validate that action. No action was taken."
        if result.strip():
            self.messages.append({"role": "assistant", "content": result.strip()})
        self.redraw()
        self.save_chat()
        self.status("Ready")
        if self.prefs.get("speaker") and not stopped and not error and result:
            self.tts.say(result[:3000])
            if self.barge_session:
                self.record(during_reply=True)

    def stop(self):
        self.tts.stop()
        self.disarm()
        if self.job:
            self.job.cancel()
        self.status("Stopped")

    def copy_reply(self):
        text = self.last_reply()
        if text and notice(
            self,
            "Copy reply",
            "Put this reply on the system clipboard?\n\n" + text,
            True,
        ):
            QApplication.clipboard().setText(text)
            self.activity("Reply copied")

    def refresh_history(self):
        self.history.clear()
        query = self.filter.text().casefold()
        for ident, title, body in self.v.rows("Chat"):
            if query in (title + body).casefold():
                item = QListWidgetItem(title)
                item.setData(Qt.UserRole, (ident, body))
                self.history.addItem(item)
