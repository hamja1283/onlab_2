"""Dokumentumkezelés: fájlrendszer bejárás, hash ellenőrzés, feldolgozási pipeline."""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.case import Case
from app.models.document import Document
from app.models.extracted_field import ExtractedFieldModel, FieldLocation
from app.models.raw_text import RawText
from app.schemas.extraction import DocumentExtraction
from app.services import llm_service as llm_module
from app.services import text_extractor, validation_service, location_service

settings = get_settings()
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def _friendly_error(e: Exception) -> str:
    msg = str(e)
    if "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
        return "Gemini API kvóta kimerítve – próbáld újra később, vagy válts másik modellre."
    if "API_KEY" in msg or "api key" in msg.lower():
        return "Érvénytelen vagy hiányzó Gemini API kulcs."
    if "DEADLINE_EXCEEDED" in msg or "timeout" in msg.lower():
        return "Gemini API időtúllépés – próbáld újra."
    return msg[:500]


def compute_hash(path: str) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha.update(chunk)
    return sha.hexdigest()


def _cache_path(file_hash: str) -> str:
    return os.path.join(settings.data_path, f"{file_hash}.json")


def _load_cache(file_hash: str) -> Optional[DocumentExtraction]:
    path = _cache_path(file_hash)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        data = DocumentExtraction.model_validate(json.load(f))
    if len([f for f in data.fields if f.field_value]) < settings.cache_min_fields:
        return None
    return data


def _save_cache(file_hash: str, extraction: DocumentExtraction) -> None:
    os.makedirs(settings.data_path, exist_ok=True)
    with open(_cache_path(file_hash), "w", encoding="utf-8") as f:
        f.write(extraction.model_dump_json(indent=2))


def refresh_case(case: Case, db: Session) -> dict:
    """Bejárja az ügy mappáját, detektálja az új/módosított fájlokat."""
    new_count = modified_count = skipped_count = 0

    for dirpath, _, filenames in os.walk(case.path):
        for filename in filenames:
            ext = Path(filename).suffix.lower()
            if ext not in SUPPORTED_EXTENSIONS:
                continue
            full_path = os.path.join(dirpath, filename)
            rel_path = Path(os.path.relpath(full_path, case.path)).as_posix()
            file_hash = compute_hash(full_path)
            stat = os.stat(full_path)

            existing = db.query(Document).filter_by(
                case_id=case.id, relative_path=rel_path
            ).first()

            if existing is None:
                doc = Document(
                    case_id=case.id,
                    filename=filename,
                    relative_path=rel_path,
                    file_hash=file_hash,
                    file_size=stat.st_size,
                    modified_at=datetime.fromtimestamp(stat.st_mtime),
                    doc_type=ext.lstrip("."),
                    status="pending",
                )
                db.add(doc)
                db.commit()
                db.refresh(doc)
                new_count += 1
            elif existing.file_hash != file_hash:
                existing.file_hash = file_hash
                existing.file_size = stat.st_size
                existing.modified_at = datetime.fromtimestamp(stat.st_mtime)
                existing.status = "pending"
                db.commit()
                modified_count += 1
            else:
                skipped_count += 1

    return {"new": new_count, "modified": modified_count, "skipped": skipped_count}


def process_document(doc: Document, db: Session) -> None:
    """Teljes feldolgozási pipeline egy dokumentumra."""
    full_path = os.path.join(
        db.query(Case).get(doc.case_id).path, doc.relative_path
    )
    doc.status = "processing"
    db.commit()

    try:
        # 1. Szövegkinyerés
        result = text_extractor.extract(full_path)
        doc.total_pages = result.total_pages
        doc.is_scanned = result.is_scanned
        doc.ocr_low_quality = result.ocr_low_quality

        # 2. Raw texts mentése
        db.query(RawText).filter_by(document_id=doc.id).delete()
        for page_num, text, method, conf in result.pages:
            db.add(RawText(
                document_id=doc.id,
                page_number=page_num,
                text=text,
                method=method,
                ocr_confidence=conf,
            ))

        # 3. Cache ellenőrzés
        extraction = _load_cache(doc.file_hash)
        if extraction is None:
            full_text = "\n\n".join(
                f"[Oldal {p}]\n{t}" for p, t, _, _ in result.pages
            )
            llm = llm_module.get_llm_service()
            extraction = llm.extract(full_text)
            _save_cache(doc.file_hash, extraction)

        # 4. Extracted fields mentése
        db.query(ExtractedFieldModel).filter_by(document_id=doc.id).delete()
        for field in extraction.fields:
            validation = validation_service.validate(field.field_key, field.field_value)
            ef = ExtractedFieldModel(
                document_id=doc.id,
                field_key=field.field_key,
                field_label=field.field_label,
                field_category=field.field_category.value,
                field_value=field.field_value,
                confidence=field.confidence,
                is_valid=validation.is_valid,
                validation_msg=validation.message,
                ocr_uncertain=field.ocr_uncertain,
                source_page=field.source_page,
                source_text=field.source_text,
            )
            db.add(ef)
            db.flush()

            # 5. Bbox koordináták keresése
            if field.source_text and doc.doc_type == "pdf":
                bboxes = location_service.find_bboxes(full_path, field.source_text)
                for page_num, x0, y0, x1, y1 in bboxes:
                    db.add(FieldLocation(
                        field_id=ef.id,
                        page_number=page_num,
                        x0=x0, y0=y0, x1=x1, y1=y1,
                    ))

        doc.status = "done"
        doc.processed_at = datetime.utcnow()
        db.commit()

    except Exception as e:
        import logging
        logging.getLogger(__name__).error("Feldolgozási hiba [doc_id=%s]: %s", doc.id, e)
        doc.status = "error"
        doc.error_message = _friendly_error(e)
        db.commit()
