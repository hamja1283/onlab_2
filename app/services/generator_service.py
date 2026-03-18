import json
import logging

from sqlalchemy.orm import Session

from app.models.generated_document import GeneratedDocument, GeneratedDocVersion
from app.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)


def run_generation(gen_id: int, db: Session) -> None:
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        logger.error(f"GeneratedDocument {gen_id} nem található")
        return

    try:
        llm = get_llm_service()

        # Adatok összegyűjtése
        form_data: dict[str, str] = {}
        qa_answers: dict[str, str] = {}
        extra_context = ""
        prelim_answers = ""

        for field in gen_doc.fields:
            if field.field_key == "_qa_answers":
                qa_answers = json.loads(field.field_value) if field.field_value else {}
            elif field.field_key == "_extra_context":
                extra_context = field.field_value or ""
            elif field.field_key == "_prelim_answers":
                prelim_answers = field.field_value or ""
            else:
                form_data[field.field_key] = field.field_value or ""

        example_text = gen_doc.template.example_text or ""
        template_display = gen_doc.template.display_name

        # 1. Elemzési hívás
        analysis = llm.analyze_case(
            form_data,
            qa_answers,
            extra_context + "\n" + prelim_answers,
            example_text,
        )

        # 2. Dokumentum generálás
        questions_list = json.loads(gen_doc.template.questions_json)
        document_html = llm.generate_document(
            analysis=analysis,
            form_data=form_data,
            qa=qa_answers,
            extra=extra_context + "\n" + prelim_answers,
            template_type=template_display,
            example_text=example_text,
            questions=questions_list,
        )

        # 3. Mentés mint 1. verzió
        version = GeneratedDocVersion(
            generated_doc_id=gen_id,
            version_number=1,
            content=document_html,
        )
        db.add(version)
        db.flush()

        # 4. Validáció
        required_elements = json.loads(gen_doc.template.required_elements_json)
        warnings = llm.validate_document(document_html, required_elements)

        gen_doc.warnings_json = json.dumps(warnings, ensure_ascii=False) if warnings else None
        gen_doc.status = "draft"
        db.commit()

        logger.info(f"Dokumentum generálás kész: gen_id={gen_id}, warnings={len(warnings)}")

    except Exception as e:
        logger.exception(f"Generálás hiba: gen_id={gen_id}")
        gen_doc.status = "error"
        gen_doc.error_message = str(e)
        db.commit()
