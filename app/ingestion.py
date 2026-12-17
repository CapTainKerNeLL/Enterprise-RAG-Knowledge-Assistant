"""Load PDF / DOCX / TXT files, clean them, and split into chunks."""
import io
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

SUPPORTED = {".pdf", ".docx", ".txt"}


@dataclass
class Chunk:
    index: int
    page: int | None
    content: str


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # re-join hyphenated line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _docx_text(data: bytes) -> str:
    """Paragraphs and tables, in document order."""
    parts = []
    for block in DocxDocument(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            parts.extend(" | ".join(c.text.strip() for c in row.cells) for row in block.rows)
        else:
            parts.append(block.text)
    return "\n".join(parts)


def load_pages(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    """Return (page_number, text) pairs. Page is None for DOCX and TXT."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Unsupported file type '{suffix}'. Use PDF, DOCX or TXT.")
    try:
        if suffix == ".pdf":
            reader = PdfReader(io.BytesIO(data))
            pages = [(n, p.extract_text() or "") for n, p in enumerate(reader.pages, 1)]
        elif suffix == ".docx":
            pages = [(None, _docx_text(data))]
        else:
            pages = [(None, data.decode("utf-8-sig", errors="replace"))]
    except Exception as exc:
        raise ValueError(f"Could not read {filename}: {exc}") from exc
    return [(n, clean_text(t)) for n, t in pages]


def chunk_document(filename: str, data: bytes, size: int, overlap: int) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    chunks: list[Chunk] = []
    for page, text in load_pages(filename, data):
        for piece in splitter.split_text(text):
            chunks.append(Chunk(len(chunks), page, piece))
    if not chunks:
        raise ValueError("No extractable text found (scanned PDFs need OCR first).")
    return chunks
