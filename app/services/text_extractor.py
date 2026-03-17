"""Szövegkinyerés PDF, DOCX és TXT fájlokból.

Minden oldal egy (page_number, text, method, ocr_confidence) tuple-t ad vissza.
"""

import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF

from app.config import get_settings

settings = get_settings()

PageText = tuple[int, str, str, Optional[float]]
# (page_number, text, method, ocr_confidence)


@dataclass
class ExtractionResult:
    pages: list[PageText]
    total_pages: int
    is_scanned: bool
    ocr_low_quality: bool


def _ocr_page(page: fitz.Page) -> tuple[str, float]:
    """EasyOCR feldolgozás egy oldalon. Lazy import – csak ha szükséges."""
    import easyocr

    reader = easyocr.Reader(["hu", "en"], gpu=False)
    pix = page.get_pixmap(dpi=300)
    img_bytes = pix.tobytes("png")
    results = reader.readtext(img_bytes, detail=1)
    if not results:
        return "", 0.0
    text = " ".join(r[1] for r in results)
    confidence = sum(r[2] for r in results) / len(results)
    return text, confidence


def extract_pdf(path: str) -> ExtractionResult:
    doc = fitz.open(path)
    pages: list[PageText] = []
    low_conf_pages = 0
    threshold = settings.ocr_confidence_threshold
    min_chars = settings.pdf_text_min_chars

    for page_num, page in enumerate(doc, start=1):
        raw = page.get_text()
        if len(raw.strip()) >= min_chars:
            pages.append((page_num, raw, "pymupdf", None))
        elif not settings.skip_ocr:
            text, conf = _ocr_page(page)
            if conf < threshold:
                low_conf_pages += 1
            pages.append((page_num, text, "easyocr", conf))
        else:
            pages.append((page_num, raw, "pymupdf", None))

    total = len(doc)
    is_scanned = all(m == "easyocr" for _, _, m, _ in pages)
    ocr_low_quality = low_conf_pages > total / 2

    return ExtractionResult(
        pages=pages,
        total_pages=total,
        is_scanned=is_scanned,
        ocr_low_quality=ocr_low_quality,
    )


def extract_docx(path: str) -> ExtractionResult:
    from docx import Document

    doc = Document(path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    paragraphs.append(cell.text.strip())
    text = "\n".join(paragraphs)
    return ExtractionResult(
        pages=[(1, text, "python-docx", None)],
        total_pages=1,
        is_scanned=False,
        ocr_low_quality=False,
    )


def extract_txt(path: str) -> ExtractionResult:
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    return ExtractionResult(
        pages=[(1, text, "native", None)],
        total_pages=1,
        is_scanned=False,
        ocr_low_quality=False,
    )


def docx_to_pdf(docx_path: str, output_dir: str) -> str:
    """LibreOffice headless konverzió. Visszaadja az output PDF útvonalát."""
    subprocess.run(
        ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", output_dir, docx_path],
        check=True,
        capture_output=True,
    )
    stem = Path(docx_path).stem
    return os.path.join(output_dir, f"{stem}.pdf")


def extract(path: str) -> ExtractionResult:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return extract_pdf(path)
    elif ext == ".docx":
        return extract_docx(path)
    elif ext == ".txt":
        return extract_txt(path)
    else:
        raise ValueError(f"Nem támogatott fájlformátum: {ext}")
