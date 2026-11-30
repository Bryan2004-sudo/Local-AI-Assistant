"""In-memory document transformations. The UI saves explicitly approved copies."""

import io
import os
import re
import subprocess
import zipfile
from pathlib import Path

from defusedxml.ElementTree import fromstring
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pypdf import PdfReader, PdfWriter
from PIL import Image
from openpyxl import load_workbook
import pypdfium2 as pdfium

CAP = 12 * 1024 * 1024


def inspect_office(data):
    with zipfile.ZipFile(io.BytesIO(data)) as arc:
        entries = arc.infolist()
        if len(entries) > 2000 or sum(f.file_size for f in entries) > 32 * 1024**2:
            raise ValueError("Office archive exceeds the limit.")
        if any(
            "vbaproject" in n.lower() or "/embeddings/" in n.lower()
            for n in arc.namelist()
        ):
            raise ValueError("Embedded programs are outside the supported formats.")
        for f in entries:
            if f.filename.endswith(".rels"):
                rels = fromstring(arc.read(f))
                for r in rels:
                    if r.get("TargetMode") == "External" and not r.get(
                        "Type", ""
                    ).endswith("/hyperlink"):
                        raise ValueError(
                            "External document dependencies are unavailable."
                        )


def text(name, data):
    suffix = Path(name).suffix.lower()
    if suffix in (".md", ".txt"):
        return data.decode("utf-8-sig")[:16000]
    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF")
        return "\n".join((p.extract_text() or "")[:4000] for p in reader.pages[:8])[
            :16000
        ]
    inspect_office(data)
    if suffix == ".xlsx":
        book = load_workbook(
            io.BytesIO(data), read_only=True, data_only=True, keep_links=False
        )
        try:
            lines = []
            for sheet in book.worksheets[:5]:
                lines.append(sheet.title)
                for row in sheet.iter_rows(
                    max_row=min(sheet.max_row or 100, 100),
                    max_col=min(sheet.max_column or 20, 20),
                    values_only=True,
                ):
                    if any(v is not None for v in row):
                        lines.append(
                            " | ".join(
                                str(v)[:500] if v is not None else "" for v in row
                            )
                        )
            return "\n".join(lines)[:16000]
        finally:
            book.close()
    with zipfile.ZipFile(io.BytesIO(data)) as arc:
        if suffix == ".docx":
            parts = ["word/document.xml"]
        elif suffix == ".pptx":
            parts = sorted(
                (
                    n
                    for n in arc.namelist()
                    if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
                ),
                key=lambda n: int(re.search(r"\d+", n)[0]),
            )
        else:
            raise ValueError("Unsupported document.")
        return "\n".join(
            e.text
            for part in parts
            for e in fromstring(arc.read(part)).iter()
            if e.tag.endswith("}t") and e.text
        )[:16000]


def packed(doc):
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue()


def word(body):
    doc = Document()
    for line in body.splitlines():
        if line.startswith("# "):
            doc.add_heading(line[2:], 1)
        elif line.startswith("## "):
            doc.add_heading(line[3:], 2)
        else:
            doc.add_paragraph(line)
    return packed(doc)


def check_editable_fields(data):
    # Copies retain Office markup, so reject active content and unfamiliar field instructions.
    from urllib.parse import urlsplit

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if len(set(archive.namelist())) != len(archive.infolist()):
            raise ValueError("Ambiguous Office package.")
        for name in archive.namelist():
            lower = name.casefold()
            if "/activex/" in lower or lower.endswith((".bin", ".exe", ".js", ".vbs")):
                raise ValueError("Active content is unsupported.")
            if lower.endswith(".rels"):
                for relation in fromstring(archive.read(name)):
                    if relation.get("TargetMode") == "External" and urlsplit(
                        relation.get("Target", "")
                    ).scheme.lower() not in ("https", "http", "mailto"):
                        raise ValueError("Unsupported link in editable Word file.")
            elif lower.startswith("word/") and lower.endswith(".xml"):
                root = fromstring(archive.read(name))
                for node in root.iter():
                    if node.tag in (
                        qn("w:instrText"),
                        qn("w:altChunk"),
                        qn("w:object"),
                    ):
                        raise ValueError(
                            "Use a plain Word draft without complex fields or embedded objects."
                        )
                    if node.tag == qn("w:fldSimple"):
                        field = node.get(qn("w:instr"), "").strip()
                        if not re.fullmatch(
                            r"(?:PAGE|NUMPAGES|TOC)(?: [0-9A-Za-z\" \\-]*)?",
                            field,
                            re.I,
                        ):
                            raise ValueError("Unsupported Word field.")


def edit_word(data, action, index=0, replacement=""):
    inspect_office(data)
    check_editable_fields(data)
    doc = Document(io.BytesIO(data))
    if action == "Replace paragraph":
        if not 0 <= index < len(doc.paragraphs):
            raise ValueError("Paragraph changed.")
        p = doc.paragraphs[index]
        if any(ch.tag not in {qn("w:r"), qn("w:pPr")} for ch in p._p):
            raise ValueError("Choose a plain body paragraph.")
        # Keep the first run's formatting. Other paragraphs and their runs stay intact.
        if p.runs:
            p.runs[0].text = replacement
            for run in p.runs[1:]:
                run.text = ""
        else:
            p.add_run(replacement)
    elif action == "Bold headings":
        targets = [
            p for p in doc.paragraphs if p.style and p.style.name.startswith("Heading")
        ]
        if not targets:
            raise ValueError("This document has no styled headings.")
        for p in targets:
            for run in p.runs:
                run.bold = True
    elif action == "Insert contents field":
        p = (
            doc.paragraphs[0].insert_paragraph_before()
            if doc.paragraphs
            else doc.add_paragraph()
        )
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), 'TOC \\o "1-3" \\h \\z \\u')
        run = OxmlElement("w:r")
        txt = OxmlElement("w:t")
        txt.text = "Update this field in Word to show the contents."
        run.append(txt)
        field.append(run)
        p._p.append(field)
    else:
        raise ValueError("Unsupported edit.")
    return packed(doc)


def pdf(parts, compress=False):
    writer = PdfWriter()
    for data, start, end in parts:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or not 0 <= start < len(reader.pages):
            raise ValueError("Invalid PDF or page range.")
        stop = len(reader.pages) if end is None else end
        if (
            not start < stop <= len(reader.pages)
            or len(writer.pages) + stop - start > 250
        ):
            raise ValueError("Use at most 250 pages.")
        for page in reader.pages[start:stop]:
            # Exclude interactive content from new output pages.
            added = writer.add_page(
                page, excluded_keys=["/Annots", "/AA", "/PresSteps"]
            )
            if compress:
                added.compress_content_streams()
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def safe_image(data):
    with Image.open(io.BytesIO(data)) as im:
        if im.width * im.height > 12_000_000 or im.n_frames > 1:
            raise ValueError("Choose one image under 12 megapixels.")
        return im.convert("RGB")


def ocr_image(image):
    if os.name == "nt":
        choices = [Path("C:/msys64/ucrt64/bin/tesseract.exe")]
        datadir = Path("C:/msys64/ucrt64/share/tessdata")
        args = ["--tessdata-dir", str(datadir)]
    else:
        choices = [
            Path("/usr/bin/tesseract"),
            Path("/opt/homebrew/bin/tesseract"),
            Path("/usr/local/bin/tesseract"),
        ]
        args = []
    program = next((p for p in choices if p.is_file()), None)
    if program is None:
        raise ValueError("Install Tesseract and English OCR data first.")
    inp = io.BytesIO()
    image.save(inp, format="PNG")
    ran = subprocess.run(
        [str(program), "stdin", "stdout", *args, "-l", "eng"],
        input=inp.getvalue(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=35,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return ran.stdout.decode("utf-8", "replace")[:16000]


def ocr(data, name, page=1):
    if Path(name).suffix.lower() != ".pdf":
        return ocr_image(safe_image(data))
    with pdfium.PdfDocument(data) as doc:
        if not 1 <= page <= len(doc):
            raise ValueError("Invalid page number.")
        p = doc[page - 1]
        try:
            width, height = p.get_size()
            if not (0 < width <= 3000 and 0 < height <= 3000):
                raise ValueError("Unsupported page dimensions.")
            scale = min(2.2, 2700 / max(width, height))
            bmp = p.render(scale=scale)
            try:
                return ocr_image(bmp.to_pil().convert("RGB"))
            finally:
                bmp.close()
        finally:
            p.close()


def text_pdf(text):
    from PySide6.QtGui import QTextDocument, QPdfWriter
    from PySide6.QtCore import QBuffer, QIODevice

    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    printer = QPdfWriter(out)
    printer.setResolution(96)
    doc = QTextDocument()
    doc.setPlainText(text[:160000])
    doc.print_(printer)
    del printer
    data = bytes(out.data())
    out.close()
    return data


def word_pdf(data):
    # Render local text and styled headings. This also eliminates macros, remote resources
    # and external-converter side effects; the confirmation describes export fidelity.
    from PySide6.QtGui import QTextDocument, QPdfWriter
    from PySide6.QtCore import QBuffer, QIODevice
    from html import escape

    inspect_office(data)
    doc = Document(io.BytesIO(data))
    body = []
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for obj in doc.iter_inner_content():
        if isinstance(obj, Paragraph):
            name = obj.style.name if obj.style else ""
            tag = "h" + name[-1] if re.fullmatch("Heading [1-6]", name) else "p"
            body.append("<" + tag + ">" + escape(obj.text) + "</" + tag + ">")
        elif isinstance(obj, Table):
            body.append("<table border='1'>")
            for row in obj.rows:
                body.append(
                    "<tr>"
                    + "".join("<td>" + escape(c.text) + "</td>" for c in row.cells)
                    + "</tr>"
                )
            body.append("</table>")
    d = QTextDocument()
    d.setHtml("".join(body))
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    printer = QPdfWriter(out)
    printer.setResolution(96)
    d.print_(printer)
    del printer
    return bytes(out.data())


def paragraphs(data):
    inspect_office(data)
    doc = Document(io.BytesIO(data))
    return [
        {
            "text": p.text[:12000],
            "heading": bool(p.style and p.style.name.startswith("Heading")),
        }
        for p in doc.paragraphs[:3000]
    ]


def pdf_to_text(data):
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted or len(reader.pages) > 120:
        raise ValueError("Unsupported PDF")
    text = "\n\n".join((p.extract_text() or "")[:12000] for p in reader.pages)
    if not text.strip() or len(text) > 150000:
        raise ValueError("Use OCR or split the PDF")
    return text
