import os
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models.case import Case
from app.models.document import Document
from app.services.document_service import process_document, refresh_case
from app.services.llm_service import get_llm_service

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
settings = get_settings()


def _process_documents_task(doc_ids: list[int]) -> None:
    """Soros feldolgozás – köztük 5 mp késleltetés a Gemini rate limit elkerüléséhez."""
    for i, doc_id in enumerate(doc_ids):
        if i > 0:
            time.sleep(5)
        db = SessionLocal()
        try:
            doc = db.get(Document, doc_id)
            if doc:
                process_document(doc, db)
        finally:
            db.close()


def _sync_cases(db: Session) -> None:
    docs_path = settings.documents_path
    if not os.path.isdir(docs_path):
        return
    existing = {c.name: c for c in db.query(Case).all()}
    for name in os.listdir(docs_path):
        full = Path(os.path.join(docs_path, name)).as_posix()
        if os.path.isdir(full) and name not in existing:
            db.add(Case(name=name, path=full))
    db.commit()


@router.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    _sync_cases(db)
    cases = db.query(Case).order_by(Case.name).all()
    return templates.TemplateResponse("index.html", {"request": request, "cases": cases})


@router.get("/cases/{case_id}", response_class=HTMLResponse)
def case_detail(case_id: int, request: Request, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse("case.html", {"request": request, "case": case})


@router.post("/cases/{case_id}/refresh")
def refresh(case_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    summary = refresh_case(case, db)
    pending_ids = [d.id for d in case.documents if d.status == "pending"]
    if pending_ids:
        background.add_task(_process_documents_task, pending_ids)
    return {"summary": summary, "queued": len(pending_ids)}


@router.get("/cases/{case_id}/doclist", response_class=HTMLResponse)
def case_doclist(case_id: int, request: Request, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        "partials/doc_list.html", {"request": request, "case": case}
    )


@router.get("/cases/{case_id}/refresh/status")
def refresh_status(case_id: int, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    counts: dict[str, int] = {"done": 0, "processing": 0, "pending": 0, "error": 0}
    for doc in case.documents:
        counts[doc.status] = counts.get(doc.status, 0) + 1
    return counts


@router.post("/cases/{case_id}/summary", response_class=HTMLResponse)
def generate_case_summary(case_id: int, request: Request, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)

    done_docs = [d for d in case.documents if d.status == "done"]
    if not done_docs:
        return templates.TemplateResponse(
            "partials/case_summary.html", {"request": request, "case": case}
        )

    documents_data = []
    for doc in done_docs:
        fields = {
            f.field_key: f.field_value
            for f in doc.extracted_fields
            if f.field_value is not None
        }
        raw_text = ""
        if doc.raw_texts:
            sorted_pages = sorted(doc.raw_texts, key=lambda r: r.page_number)
            raw_text = " ".join(r.text for r in sorted_pages)
        documents_data.append({
            "name": doc.filename,
            "fields": fields,
            "raw_text": raw_text[:800],
        })

    llm = get_llm_service()
    case.case_summary = llm.summarize_case(documents_data)
    case.case_summary_updated_at = datetime.utcnow()
    db.commit()
    db.refresh(case)

    return templates.TemplateResponse(
        "partials/case_summary.html", {"request": request, "case": case}
    )


@router.get("/cases/{case_id}/persons")
def case_persons(case_id: int, db: Session = Depends(get_db)):
    """Kinyert személyek listája az ügyből (auto-fill Step 1-hez)."""
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)

    persons = []
    for doc in case.documents:
        if doc.status != "done":
            continue
        felek_fields = [
            f for f in doc.extracted_fields
            if f.field_category == "Felek" and f.field_value
        ]
        name_fields = [f for f in felek_fields if "nev" in f.field_key.lower()]
        for nf in name_fields:
            person_data: dict = {"label": nf.field_value, "fields": {}}
            for ff in felek_fields:
                if "cim" in ff.field_key.lower() or "lakhely" in ff.field_key.lower():
                    person_data["fields"]["kerelmezo_cim"] = ff.field_value
                elif "szuletes" in ff.field_key.lower():
                    person_data["fields"]["kerelmezo_szuletes"] = ff.field_value
                elif "anya" in ff.field_key.lower():
                    person_data["fields"]["kerelmezo_anya"] = ff.field_value
            person_data["fields"]["kerelmezo_nev"] = nf.field_value
            persons.append(person_data)

    # Deduplicate by label
    seen: set[str] = set()
    unique_persons = []
    for p in persons:
        if p["label"] not in seen:
            seen.add(p["label"])
            unique_persons.append(p)

    return unique_persons
