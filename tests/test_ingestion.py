from pathlib import Path

import pytest

from app.ingestion import chunk_document, clean_text

SAMPLES = Path(__file__).resolve().parent.parent / "sample_docs"


@pytest.mark.parametrize("name", [
    "employee_handbook.txt", "leave_policy.docx", "it_security_sop.pdf"])
def test_supported_formats(name):
    chunks = chunk_document(name, (SAMPLES / name).read_bytes(), 500, 50)
    assert chunks and all(c.content and len(c.content) <= 500 for c in chunks)
    assert (chunks[0].page == 1) == name.endswith(".pdf")


def test_docx_tables_are_extracted():
    text = " ".join(c.content for c in chunk_document(
        "leave_policy.docx", (SAMPLES / "leave_policy.docx").read_bytes(), 1000, 100))
    assert "Sick leave | 12" in text


def test_clean_text():
    assert clean_text("infor-\nmation   here\n\n\n\nnext") == "information here\n\nnext"
