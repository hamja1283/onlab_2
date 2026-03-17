from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.case import Case
from app.models.document import Document
from app.services.export_service import export_case_txt, export_document_txt

router = APIRouter()


@router.get("/documents/{doc_id}/export")
def export_document(doc_id: int, fmt: str = "txt", db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    content = export_document_txt(doc, db)
    filename = f"{doc.filename}_export.txt"
    return PlainTextResponse(
        content,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cases/{case_id}/export")
def export_case(case_id: int, fmt: str = "txt", db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    content = export_case_txt(case, db)
    return PlainTextResponse(
        content,
        headers={"Content-Disposition": f'attachment; filename="{case.name}_export.txt"'},
    )
