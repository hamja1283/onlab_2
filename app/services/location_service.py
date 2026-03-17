"""Bbox koordináták keresése PyMuPDF page.search_for() segítségével."""

import fitz


def find_bboxes(pdf_path: str, source_text: str) -> list[tuple[int, float, float, float, float]]:
    """Visszaadja az összes előfordulás koordinátáit: (page, x0, y0, x1, y1)."""
    if not source_text or not source_text.strip():
        return []

    results = []
    doc = fitz.open(pdf_path)
    for page_num, page in enumerate(doc, start=1):
        rects = page.search_for(source_text)
        for rect in rects:
            results.append((page_num, rect.x0, rect.y0, rect.x1, rect.y1))
    return results
