"""Export service – TXT és PDF export dokumentum és ügy szinten."""

from sqlalchemy.orm import Session

from app.models.case import Case
from app.models.document import Document
from app.models.extracted_field import ExtractedFieldModel


def export_document_txt(document: Document, db: Session) -> str:
    fields = (
        db.query(ExtractedFieldModel)
        .filter_by(document_id=document.id)
        .order_by(ExtractedFieldModel.field_category, ExtractedFieldModel.field_label)
        .all()
    )
    lines = [f"Dokumentum: {document.filename}", "=" * 50, ""]
    current_cat = None
    for f in fields:
        if f.field_category != current_cat:
            current_cat = f.field_category
            lines.append(f"\n[{current_cat}]")
        value = f.field_value or "—"
        lines.append(f"  {f.field_label}: {value}")
    return "\n".join(lines)


def export_case_txt(case: Case, db: Session) -> str:
    docs = db.query(Document).filter_by(case_id=case.id, status="done").all()
    parts = [f"Ügy: {case.name}", "=" * 50]
    for doc in docs:
        parts.append(f"\n\n{export_document_txt(doc, db)}")
    return "\n".join(parts)
