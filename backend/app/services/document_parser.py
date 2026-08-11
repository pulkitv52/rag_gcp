from __future__ import annotations

import base64
import io
import re
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree
import zipfile

from pypdf import PdfReader

MAX_DOCUMENT_CHARS = 30000
MAX_OCR_PAGES = 20
OCR_MIN_TEXT_CHARS = 40
SUPPORTED_DOCUMENT_SUFFIXES = {".pdf", ".docx"}


def extract_document_text(file_base64: str, file_name: str) -> str:
    suffix = "." + file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if suffix not in SUPPORTED_DOCUMENT_SUFFIXES:
        return ""

    raw = base64.b64decode(file_base64)
    if suffix == ".pdf":
        text = _extract_pdf_text(raw)
    else:
        text = _extract_docx_text(raw)

    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > MAX_DOCUMENT_CHARS:
        text = text[:MAX_DOCUMENT_CHARS] + "\n\n[Document text truncated after 30,000 characters.]"
    return text


def _extract_pdf_text(raw: bytes) -> str:
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(raw)).pages)
    if len(text.strip()) >= OCR_MIN_TEXT_CHARS:
        return text
    return _ocr_pdf(raw)


def _ocr_pdf(raw: bytes) -> str:
    with tempfile.TemporaryDirectory(prefix="atlas-ocr-") as temp_dir:
        output_prefix = str(Path(temp_dir) / "page")
        render = subprocess.run(
            [
                "pdftoppm",
                "-png",
                "-r",
                "200",
                "-f",
                "1",
                "-l",
                str(MAX_OCR_PAGES),
                "-",
                output_prefix,
            ],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=90,
            check=False,
        )
        if render.returncode != 0:
            return ""

        pages = sorted(Path(temp_dir).glob("page-*.png"))
        extracted: list[str] = []
        for page in pages:
            result = subprocess.run(
                ["tesseract", str(page), "stdout", "--dpi", "200"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                extracted.append(result.stdout.strip())
        return "\n\n".join(extracted)


def _extract_docx_text(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        document_xml = archive.read("word/document.xml")
    root = ElementTree.fromstring(document_xml)
    paragraphs: list[str] = []
    for paragraph in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        words = [
            node.text or ""
            for node in paragraph.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
        ]
        value = "".join(words).strip()
        if value:
            paragraphs.append(value)
    return "\n\n".join(paragraphs)



