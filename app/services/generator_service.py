import json
import logging

from sqlalchemy.orm import Session

from app.models.generated_document import GeneratedDocument, GeneratedDocVersion
from app.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)


def _auto_fix_html(html: str) -> str:
    """Strukturális auto-javítások a generált HTML-en."""
    import re

    # Fix 1: Duplikált fejezetcímek eltávolítása a div-ek elejéről
    for section_id, pattern in [
        ("tenyallas", r"I\.?\s*T[eé]ny[aá]ll[aá]s"),
        ("jogi_ervel", r"II\.?\s*Jogi\s*[eé]rvel[eé]s"),
        ("kerelem", r"III\.?\s*K[eé]relem"),
    ]:
        html = re.sub(
            rf'(<div[^>]*id="{section_id}"[^>]*>\s*)<(?:p|h[1-6])[^>]*>\s*{pattern}\s*</(?:p|h[1-6])>\s*',
            r'\1',
            html,
            flags=re.IGNORECASE,
        )

    # Fix 2: Számformátum – pont mint ezres tagolás javítása szóközre (pl. "410.000 Ft" → "410 000 Ft")
    html = re.sub(r'(\d{1,3})\.(\d{3})(\s*(?:Ft|ft))', r'\1 \2\3', html)

    return html


def _build_header_html(form_data: dict) -> str:
    """Determinisztikus fejléc a form_data alapján (közjegyző neve/cím, ügyszám)."""
    kozjegyzo_nev = form_data.get("kozjegyzo_nev", "").strip()
    kozjegyzo_cim = form_data.get("kozjegyzo_cim", "").strip()
    ugyszam = form_data.get("ugyszam", "").strip()

    lines = []
    if kozjegyzo_nev:
        lines.append(f"<p><strong>{kozjegyzo_nev} közjegyző részére</strong></p>")
    if kozjegyzo_cim:
        lines.append(f"<p>{kozjegyzo_cim}</p>")
    if ugyszam:
        lines.append(f"<p><strong>Ügyszám: {ugyszam}</strong></p>")
    lines.append("<p>&nbsp;</p>")
    return "\n".join(lines)


def _build_signature_html(form_data: dict, template_type: str) -> str:
    """Determinisztikus aláírásblokk a form_data alapján."""
    alairas = form_data.get("alairas_hely_datum", "").strip()

    if template_type == "tanu_vallomas_megtagadas":
        signer_name = form_data.get("tanu_nev", "").strip()
        signer_role = "tanú"
    elif template_type in ("elozetes_biz_ellenfel_akadaly", "elozetes_biz_ellenfel_beleegyezik"):
        signer_name = form_data.get("kerelmezett_nev", "").strip()
        signer_role = "kérelmezett"
    else:
        signer_name = form_data.get("kerelmezo_nev", "").strip()
        signer_role = "kérelmező"

    lines = ["<p>&nbsp;</p>"]
    if alairas:
        lines.append(f"<p>{alairas}</p>")
    lines.append("<p>&nbsp;</p>")
    lines.append("<p>&nbsp;</p>")
    lines.append("<p>_________________________</p>")
    if signer_name:
        lines.append(f"<p><strong>{signer_name}</strong></p>")
    lines.append(f"<p>{signer_role}</p>")
    return "\n".join(lines)


def _hard_validate(html: str, template_type: str) -> list[str]:
    """LLM-független, regex-alapú validáció a mentés előtt."""
    import re
    warnings = []

    if "bizonyitas_tanu" in template_type or "bizonyitas_szakerto" in template_type or "kozjegyzo" in template_type:
        if re.search(r'Tisztelt\s+B[ií]r[oó]s[aá]g', html, re.IGNORECASE):
            warnings.append("HIBA: 'Tisztelt Bíróság' szerepel a dokumentumban – közjegyző előtti eljárásban 'Tisztelt Közjegyző' a helyes megszólítás.")

        if re.search(r'Pp\.\s*207\s*\.?\s*§', html):
            warnings.append("HIBA: 'Pp. 207. §' nem létezik a 2016. évi Pp.-ben – az előzetes bizonyítás a Pp. 334–338. §§-ban van szabályozva.")

        if 'Kjnp' not in html and '2008. évi XLV' not in html:
            warnings.append("HIBA: Hiányzik a Kjnp. (2008. évi XLV. törvény) hivatkozás – kötelező eljárásjogi alap.")

        if re.search(r'\d{1,3}\.\d{3}\s*Ft', html):
            warnings.append("FIGYELMEZTETÉS: Pontos ezres tagolás található (pl. '410.000 Ft') – szóközös tagolás szükséges ('410 000 Ft').")

    return warnings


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
        case_summary = gen_doc.case.case_summary or ""

        # 1. Elemzési hívás
        analysis = llm.analyze_case(
            form_data,
            qa_answers,
            extra_context + "\n" + prelim_answers,
            example_text,
            case_summary=case_summary,
        )
        logger.info(f"analyze_case case_summary hossza: {len(case_summary)} kar")

        # 2. Dokumentum generálás
        questions_list = json.loads(gen_doc.template.questions_json)
        document_html = llm.generate_document(
            analysis=analysis,
            form_data=form_data,
            qa=qa_answers,
            extra=extra_context + "\n" + prelim_answers,
            template_type=gen_doc.template.template_type,
            example_text=example_text,
            questions=questions_list,
        )
        document_html = _auto_fix_html(document_html)

        # Fejléc + aláírásblokk determinisztikus hozzáadása
        header_html = _build_header_html(form_data)
        sig_html = _build_signature_html(form_data, gen_doc.template.template_type)
        document_html = header_html + "\n" + document_html + "\n" + sig_html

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
        hard_warnings = _hard_validate(document_html, gen_doc.template.template_type)
        warnings = hard_warnings + warnings

        gen_doc.warnings_json = json.dumps(warnings, ensure_ascii=False) if warnings else None
        gen_doc.status = "draft"
        db.commit()

        logger.info(f"Dokumentum generálás kész: gen_id={gen_id}, warnings={len(warnings)}")

    except Exception as e:
        logger.exception(f"Generálás hiba: gen_id={gen_id}")
        gen_doc.status = "error"
        gen_doc.error_message = str(e)
        db.commit()
