import hashlib
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit
from jarvis_local.security import workspace
from jarvis_local.tools import documents
from .common import ask, choice, notice, Cancelled

TEMPLATES = {
    "Resume": "# [Name]\n## Profile\n[Professional summary]\n## Experience\n[Role, result, date]\n## Education\n[Qualification]",
    "Cover letter": "[Date]\nDear [Hiring Manager],\nI am applying for [role].\n[Relevant experience and result]\nSincerely,\n[Name]",
    "Report": "# [Report title]\n## Purpose\n[Question]\n## Findings\n[Evidence]\n## Recommendations\n[Next steps]",
    "Letter": "[Date]\nDear [Recipient],\n[Purpose]\n[Details]\nKind regards,\n[Name]",
}
ACTIONS = (
    "Read and discuss",
    "Create document",
    "Edit Word copy",
    "Word to PDF",
    "PDF to Word",
    "Merge PDFs",
    "Split PDF",
    "Compress PDF",
    "OCR document or image",
    "Screenshot to text",
    "Search files",
    "Export conversation",
    "Export planner",
    "Back up encrypted vault",
    "Restore encrypted backup",
)


def run(w, action, selected=None, edit=None):
    if action not in ACTIONS:
        raise ValueError("Unknown action.")
    root = w.folder
    if not root:
        raise ValueError("Select a workspace in Settings.")

    def pick(extensions=workspace.DOCUMENTS):
        return choice(
            w, "Select a workspace file", workspace.enumerate_files(root, extensions)
        )

    def read(name, extensions=workspace.DOCUMENTS):
        return workspace.snapshot(root, name, extensions)

    def public_copy(suffix, data, description, source_check=None):
        name = workspace.output_name(suffix)
        if not notice(
            w, "Save a new copy", f"{description}\n\nNew file: {root / name}", True
        ):
            raise Cancelled()
        if source_check:
            source_check()
        workspace.new_copy(root, name, data)
        w.activity("Workspace copy saved")
        w.output.setPlainText("Saved " + name)
        return name

    if action == "Read and discuss":
        name = pick()
        data = read(name)
        excerpt = documents.text(name, data)
        if not excerpt.strip():
            raise ValueError("No selectable text. Choose OCR for scans.")
        w.attach("Document", name, excerpt, hashlib.sha256(data).hexdigest())
    elif action == "Create document":
        template = choice(w, "Create document", ["Latest assistant reply", *TEMPLATES])
        content = (
            w.last_reply() if template.startswith("Latest") else TEMPLATES[template]
        )
        body = ask(
            w,
            template,
            "Edit the draft before saving a new Word document.",
            True,
            content,
        )
        if not body:
            raise Cancelled()
        public_copy(
            ".docx",
            documents.word(body[:60000]),
            "Create a Word document from the reviewed draft.",
        )
    elif action == "Edit Word copy":
        name = selected or pick({".docx"})
        data = read(name, {".docx"})
        if selected and (
            not w.source.get("digest")
            or hashlib.sha256(data).hexdigest() != w.source["digest"]
        ):
            raise ValueError(
                "The attached document changed. Attach its current version."
            )
        kind = edit or choice(
            w,
            "Select edit",
            ["Replace paragraph", "Bold headings", "Insert contents field"],
        )
        ix = 0
        new = ""
        paras = documents.paragraphs(data)
        if kind == "Replace paragraph":
            options = [
                f"{i + 1}. {p['text'][:110]}"
                for i, p in enumerate(paras)
                if p["text"].strip()
            ]
            ix = int(choice(w, "Choose paragraph", options).split(".", 1)[0]) - 1
            old = paras[ix]["text"]
            seed = (
                w.last_reply()
                if w.last_reply()
                and notice(
                    w,
                    "Suggested replacement",
                    "Use the latest assistant reply as the editable draft?",
                    True,
                )
                else old
            )
            new = ask(
                w,
                "Word edit",
                "Edit the replacement. Ctrl+Z undoes typing. Cancel discards the draft.",
                True,
                seed,
            )
            preview = "Before:\n" + old + "\n\nAfter:\n" + new
        elif kind == "Bold headings":
            targets = [p["text"] for p in paras if p["heading"]]
            preview = "Apply bold to these styled headings:\n" + "\n".join(targets)
        else:
            preview = "Insert a Word table-of-contents field at the beginning. Update the field in Word to populate it."
        output = documents.edit_word(data, kind, ix, new)

        def revalidate():
            if read(name) != data:
                raise ValueError("The original changed. Reopen the preview.")

        return public_copy(".docx", output, preview, revalidate)
    elif action == "Word to PDF":
        name = pick({".docx"})
        out = documents.word_pdf(read(name))
        public_copy(
            ".pdf",
            out,
            f"Render paragraphs, headings and tables from {name}. Page layout, images and embedded items can differ.",
        )
    elif action == "PDF to Word":
        name = pick({".pdf"})
        b = read(name)
        body = documents.pdf_to_text(b)
        body = ask(
            w,
            "PDF to Word",
            "Review the extracted text. Complex page layout is flattened.",
            True,
            body,
        )
        public_copy(
            ".docx", documents.word(body), f"Create an editable Word copy of {name}."
        )
    elif action in ("Merge PDFs", "Split PDF", "Compress PDF"):
        if action == "Merge PDFs":
            names = ask(
                w,
                action,
                "Type 2–10 workspace PDF filenames, one per line in the required order.",
                True,
            ).splitlines()
            if not 2 <= len(names) <= 10:
                raise ValueError("Use 2–10 PDFs.")
        else:
            names = [pick({".pdf"})]
        start, end = 0, None
        if action == "Split PDF":
            lo, hi = ask(w, action, "Inclusive page range, for example 2-4").split("-")
            start, end = int(lo) - 1, int(hi)
        data = documents.pdf(
            [(read(n, {".pdf"}), start, end) for n in names], action == "Compress PDF"
        )
        public_copy(
            ".pdf",
            data,
            action
            + "\n"
            + "\n".join(names)
            + f"\nPages: {start + 1} to {end or 'end'}.",
        )
    elif action == "OCR document or image":
        supported = workspace.IMAGES | {".pdf"}
        name = pick(supported)
        page = (
            int(ask(w, "OCR scanned PDF", "Page number", value="1"))
            if name.lower().endswith(".pdf")
            else 1
        )
        result = documents.ocr(read(name, supported), name, page)
        w.attach("Document", name + " · OCR", result)
    elif action == "Screenshot to text":
        if not notice(
            w,
            action,
            "Capture your primary screen once and run local OCR in memory?",
            True,
        ):
            return
        pix = QApplication.primaryScreen().grabWindow(0)
        if pix.isNull():
            raise ValueError("Screen capture is unavailable.")
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        pix.save(buffer, "PNG")
        result = documents.ocr(bytes(buffer.data()), "capture.png")
        w.attach("Document", "Screen OCR", result)
    elif action == "Search files":
        query = ask(
            w, action, "Filename or text to find (top-level files only)"
        ).casefold()
        if not query:
            return
        inside = notice(
            w,
            "Content search",
            "Also inspect text inside up to 30 local documents?",
            True,
        )
        found = []
        for i, n in enumerate(workspace.enumerate_files(root)):
            if query in n.casefold():
                found.append(n)
            elif inside and i < 30:
                try:
                    if query in documents.text(n, read(n)).casefold():
                        found.append(n)
                except (ValueError, OSError, KeyError, RuntimeError):
                    continue
        w.output.setPlainText("\n".join(found) or "No matches in the inspected files.")
    elif action.startswith("Export"):
        if action == "Export conversation":
            body = "\n\n".join(
                "## " + m["role"].title() + "\n" + m["content"] for m in w.messages
            )
        else:
            body = "\n\n".join(
                "## "
                + kind
                + "\n"
                + "\n".join(
                    "- " + title + " " + value for _, title, value in w.v.rows(kind)
                )
                for kind in ("Goal", "Task", "Note")
            )
        if not body:
            raise ValueError("There is no content to export.")
        ext = choice(w, "Export format", [".md", ".pdf"])
        public_copy(
            ext,
            body.encode() if ext == ".md" else documents.text_pdf(body),
            "Export readable, unencrypted content.",
        )
    elif action == "Back up encrypted vault":
        public_copy(
            ".novabackup",
            w.v.encrypted_backup(),
            "Back up the encrypted vault. Store its passphrase separately.",
        )
    elif action == "Restore encrypted backup":
        if w.job or w.listener.active():
            raise ValueError("Finish the active operation before restoring.")
        name = pick({".novabackup"})
        if not notice(
            w,
            action,
            "Replace saved chats, planner records and notes with "
            + name
            + "? Back up first if needed. Workspace and device permissions will be reset.",
            True,
        ):
            return
        if ask(w, action, "Type RESTORE to confirm") != "RESTORE":
            raise Cancelled()
        pw, ok = QInputDialog.getText(
            w, action, "Passphrase for the backup", QLineEdit.Password
        )
        if not ok:
            raise Cancelled()
        w.v.restore(read(name, {".novabackup"}), pw)
        w.after_restore()
