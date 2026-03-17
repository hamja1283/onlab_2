import os

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models.case import Case
from app.models.document import Document
from app.models.extracted_field import ExtractedFieldModel
from app.services.document_service import process_document
from app.services.validation_service import validate

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _process_document_task(doc_id: int) -> None:
    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        if doc:
            process_document(doc, db)
    finally:
        db.close()


@router.get("/documents/{doc_id}", response_class=HTMLResponse)
def document_view(doc_id: int, request: Request, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404)
    fields = (
        db.query(ExtractedFieldModel)
        .filter_by(document_id=doc_id)
        .order_by(ExtractedFieldModel.field_category, ExtractedFieldModel.field_label)
        .all()
    )
    categories: dict[str, list] = {}
    for f in fields:
        categories.setdefault(f.field_category, []).append(f)

    return templates.TemplateResponse(
        "document.html",
        {"request": request, "doc": doc, "categories": categories},
    )


@router.get("/documents/{doc_id}/status")
def doc_status(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404)
    return {"status": doc.status, "error_message": doc.error_message}


@router.post("/documents/{doc_id}/retry")
def retry(doc_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404)
    if doc.status != "error":
        raise HTTPException(status_code=400, detail="Csak hibás dokumentum próbálható újra")
    doc.status = "pending"
    db.commit()
    background.add_task(_process_document_task, doc_id)
    return {"queued": True}


@router.patch("/documents/{doc_id}/fields/{field_id}")
def update_field(
    doc_id: int,
    field_id: int,
    value: str = Form(default=""),
    db: Session = Depends(get_db),
):
    field = db.get(ExtractedFieldModel, field_id)
    if not field or field.document_id != doc_id:
        raise HTTPException(status_code=404)
    new_value = value.strip() or None
    result = validate(field.field_key, new_value)
    field.field_value = new_value
    field.is_manual = True
    field.is_valid = result.is_valid
    field.validation_msg = result.message
    db.commit()
    return {"saved": True, "is_valid": field.is_valid, "validation_msg": field.validation_msg}


@router.get("/documents/{doc_id}/fields/{field_id}/locations")
def field_locations(doc_id: int, field_id: int, db: Session = Depends(get_db)):
    field = db.get(ExtractedFieldModel, field_id)
    if not field or field.document_id != doc_id:
        raise HTTPException(status_code=404)
    return [
        {"page": loc.page_number, "x0": loc.x0, "y0": loc.y0, "x1": loc.x1, "y1": loc.y1}
        for loc in field.locations
    ]


@router.get("/documents/{doc_id}/text")
def document_text(doc_id: int, db: Session = Depends(get_db)):
    """Visszaadja a dokumentum nyers szövegét (főleg TXT fájlokhoz)."""
    from app.models.raw_text import RawText
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404)
    pages = (
        db.query(RawText)
        .filter_by(document_id=doc_id)
        .order_by(RawText.page_number)
        .all()
    )
    text = "\n\n".join(p.text for p in pages) if pages else ""
    return {"text": text, "doc_type": doc.doc_type}


@router.get("/documents/{doc_id}/render")
def render_pdf(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404)
    case = db.get(Case, doc.case_id)
    full_path = os.path.join(case.path, doc.relative_path)

    if doc.doc_type == "docx":
        # LibreOffice konverzió cache-elt PDF-re
        from app.config import get_settings
        from app.services.text_extractor import docx_to_pdf
        settings = get_settings()
        cache_dir = os.path.join(settings.data_path, "pdf_cache")
        os.makedirs(cache_dir, exist_ok=True)
        pdf_path = os.path.join(cache_dir, f"{doc.file_hash}.pdf")
        if not os.path.exists(pdf_path):
            pdf_path = docx_to_pdf(full_path, cache_dir)
        return FileResponse(pdf_path, media_type="application/pdf")

    return FileResponse(full_path, media_type="application/pdf")
