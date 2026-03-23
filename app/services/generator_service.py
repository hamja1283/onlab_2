import json
import logging
import re

from sqlalchemy.orm import Session

from app.models.generated_document import GeneratedDocument, GeneratedDocVersion
from app.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Determinisztikus kötelező nyilatkozatok – NEM az LLM generálja
# ---------------------------------------------------------------------------

_MANDATORY_ROLE: dict[str, str] = {
    "elozetels_bizonyitas_tanu": "kerelmezo",
    "elozetels_bizonyitas_szakerto": "kerelmezo",
    "kozjegyzo_kizarasa": "kerelmezo",
    "elozetes_biz_szakerto_jogi_erdek": "kerelmezo",
    "elozetes_biz_szakerto_beadvany": "kerelmezo",
    "elozetes_biz_tanu_inditvany": "kerelmezo",
    "elozetes_biz_okirat_inditvany": "kerelmezo",
    "elozetes_biz_ellenfel_akadaly": "kerelmezett",
    "elozetes_biz_ellenfel_beleegyezik": "kerelmezett",
    "tanu_vallomas_megtagadas": "tanu",
}

_DECL_KERELMEZO = (
    "<p>&nbsp;</p>"
    "<p><em>A közjegyző illetékességét a 2008. évi XLV. törvény (Kjnp.) 4. § (1) bekezdése"
    " alapján a kérelmező lakóhelyére alapítom.</em></p>"
    "<p><em>Kérelmemet jogi képviselő nélkül terjesztem elő, mert a Kjnp. 12. § (1)"
    " bekezdése szerint az eljárásban a jogi képviselet nem kötelező.</em></p>"
    "<p><em>Kijelentem, hogy jelen eljárás tárgyában bírósághoz keresetlevelet nem"
    " nyújtottam be, más közjegyző előtt kérelmet nem terjesztettem elő; jelen eljárás"
    " tárgyában bíróság vagy más közjegyző előtt eljárás nincs folyamatban.</em></p>"
)

_DECL_KERELMEZETT = (
    "<p>&nbsp;</p>"
    "<p><em>Nyilatkozatomat jogi képviselő nélkül teszem meg; a Kjnp. 12. § (1) bekezdése"
    " szerint az eljárásban a jogi képviselet nem kötelező.</em></p>"
    "<p><em>Kijelentem, hogy jelen eljárásban párhuzamosan folyó eljárás nincsen"
    " folyamatban.</em></p>"
)

# Törvényes akadályt bejelentő nyilatkozatnál a "nincs párhuzamos eljárás" kizárása TILOS –
# az irat célja épp az ellenkező tény bejelentése.
_DECL_KERELMEZETT_AKADALY = (
    "<p>&nbsp;</p>"
    "<p><em>Nyilatkozatomat jogi képviselő nélkül teszem meg; a Kjnp. 12. § (1) bekezdése"
    " szerint az eljárásban a jogi képviselet nem kötelező.</em></p>"
)

_DECL_TANU = (
    "<p>&nbsp;</p>"
    "<p><em>Nyilatkozatomat jogi képviselő nélkül teszem meg; a Kjnp. 12. § (1) bekezdése"
    " alapján az eljárásban a jogi képviselet nem kötelező.</em></p>"
)


def _build_mandatory_declarations(template_type: str) -> str:
    role = _MANDATORY_ROLE.get(template_type, "")
    if role == "kerelmezo":
        return _DECL_KERELMEZO
    if role == "kerelmezett":
        if template_type == "elozetes_biz_ellenfel_akadaly":
            return _DECL_KERELMEZETT_AKADALY
        return _DECL_KERELMEZETT
    if role == "tanu":
        return _DECL_TANU
    return ""


# ---------------------------------------------------------------------------
# Auto-fix – strukturális javítások
# ---------------------------------------------------------------------------

def _auto_fix_html(html: str) -> str:
    """Strukturális auto-javítások a generált HTML-en."""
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

    # Fix 2: Ponttal tagolt ezres → szóközre (pl. "410.000 Ft" → "410 000 Ft")
    html = re.sub(r'(\d{1,3})\.(\d{3})(\s*(?:Ft|ft))', r'\1 \2\3', html)

    # Fix 3: LLM által ismételt kötelező nyilatkozatok eltávolítása
    # (ha beleirta a Kjnp. 4./12./párhuzamos szövegeket – majd deterministikusan adjuk hozzá)
    html = re.sub(
        r'<p[^>]*><em>A közjegyző illetékességét.*?folyamatban\.</em></p>\s*',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    html = re.sub(
        r'<p[^>]*>.*?Kjnp\.\s*4\.\s*§.*?lakóhely.*?</p>\s*',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    html = re.sub(
        r'<p[^>]*>.*?Kjnp\.\s*12\.\s*§.*?képviselet nem kötelező.*?</p>\s*',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    html = re.sub(
        r'<p[^>]*>.*?párhuzamos.*?eljárás.*?nincs.*?</p>\s*',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    # Fix 4: LLM által generált jogi képviselet nyilatkozatok eltávolítása
    # (a beégetett mandatory declaration tartalmazza)
    html = re.sub(
        r'<p[^>]*>.*?jogi\s+képvisel[oő]\s+nélkül.*?teszem.*?</p>\s*',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    html = re.sub(
        r'<p[^>]*>.*?jogi\s+képvisel[oő]\s+nélkül.*?terjesztem.*?</p>\s*',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )

    # Fix 5: Kjnp. téves azonosítása (LLM hallucinál "1991. évi XLI. törvény" előtagot)
    # Helyes: "a közjegyzői nemperes eljárásokról szóló 2008. évi XLV. törvény (Kjnp.)"
    html = re.sub(
        r'[Aa]\s+közjegyző[kő]ről\s+szóló\s+1991\.\s*évi\s+XLI\.\s+törvény\s+\S+\s+\S+\s+(2008\.\s*évi\s+XLV\.\s+törvény)',
        r'a közjegyzői nemperes eljárásokról szóló \1',
        html,
        flags=re.IGNORECASE,
    )

    # Fix 6: LLM által generált aláírásblokk eltávolítása (deterministikusan adjuk hozzá)
    # Minta: <p>Kelt: Budapest, 2024. február 15.</p> majd Tisztelettel + névblokk
    html = re.sub(
        r'<p[^>]*>\s*Kelt[:\s][^<]{3,100}</p>(\s*<p[^>]*>[^<]{0,200}</p>){0,3}',
        '',
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(
        r'<p[^>]*>\s*Tisztelettel[^<]{0,30}</p>(\s*<p[^>]*>(?:(?!</div>).){0,200}</p>){1,3}',
        '',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )

    return html


# ---------------------------------------------------------------------------
# Fejléc és aláírásblokk
# ---------------------------------------------------------------------------

def _build_header_html(form_data: dict) -> str:
    """Determinisztikus fejléc (közjegyző neve/cím, ügyszám)."""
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
    """Determinisztikus aláírásblokk."""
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


# ---------------------------------------------------------------------------
# Hard validáció – LLM-független regex ellenőrzés
# ---------------------------------------------------------------------------

def _hard_validate(html: str, template_type: str) -> list[str]:
    """LLM-független, regex-alapú validáció a mentés előtt."""
    warnings = []

    if "bizonyitas_tanu" in template_type or "bizonyitas_szakerto" in template_type or "kozjegyzo" in template_type:
        if re.search(r'Tisztelt\s+B[ií]r[oó]s[aá]g', html, re.IGNORECASE):
            warnings.append(
                "HIBA: 'Tisztelt Bíróság' szerepel a dokumentumban – "
                "közjegyző előtti eljárásban 'Tisztelt Közjegyző' a helyes megszólítás."
            )

        if re.search(r'Pp\.\s*207\s*\.?\s*§', html):
            warnings.append(
                "HIBA: 'Pp. 207. §' nem létezik a 2016. évi Pp.-ben – "
                "az előzetes bizonyítás a Pp. előzetes bizonyításra vonatkozó rendelkezéseiben van szabályozva."
            )

        if 'Kjnp' not in html and '2008. évi XLV' not in html:
            warnings.append(
                "HIBA: Hiányzik a Kjnp. (2008. évi XLV. törvény) hivatkozás – "
                "kötelező eljárásjogi alap."
            )

        if re.search(r'\d{1,3}\.\d{3}\s*Ft', html):
            warnings.append(
                "FIGYELMEZTETÉS: Pontos ezres tagolás található (pl. '410.000 Ft') – "
                "szóközös tagolás szükséges ('410 000 Ft')."
            )

    return warnings


# ---------------------------------------------------------------------------
# Fő generálási folyamat
# ---------------------------------------------------------------------------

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
        template_type = gen_doc.template.template_type
        case_summary = gen_doc.case.case_summary or ""
        questions_list = json.loads(gen_doc.template.questions_json)

        logger.info(f"Generálás indul: gen_id={gen_id}, template={template_type}")

        # 1. Dokumentum generálás
        extra_combined = "\n".join(filter(None, [case_summary, extra_context, prelim_answers]))
        document_html = llm.generate_document(
            form_data=form_data,
            qa=qa_answers,
            extra=extra_combined,
            template_type=template_type,
            example_text=example_text,
            questions=questions_list,
        )

        # 3. Auto-fix (strukturális javítások)
        document_html = _auto_fix_html(document_html)

        # 4. Determinisztikus blokkok hozzáfűzése
        header_html = _build_header_html(form_data)
        mandatory_html = _build_mandatory_declarations(template_type)
        sig_html = _build_signature_html(form_data, template_type)
        document_html = (
            header_html + "\n"
            + document_html + "\n"
            + mandatory_html + "\n"
            + sig_html
        )

        # 4. Mentés mint 1. verzió
        version = GeneratedDocVersion(
            generated_doc_id=gen_id,
            version_number=1,
            content=document_html,
        )
        db.add(version)
        db.flush()

        # 5. Validáció
        required_elements = json.loads(gen_doc.template.required_elements_json)
        warnings = llm.validate_document(document_html, required_elements)
        hard_warnings = _hard_validate(document_html, template_type)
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
