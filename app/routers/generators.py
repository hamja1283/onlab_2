import json
import os
import re
import tempfile

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models.case import Case
from app.models.document_template import DocumentTemplate
from app.models.generated_document import (
    GeneratedDocField,
    GeneratedDocument,
    GeneratedDocVersion,
    GenerationMessage,
)
from app.services.generator_service import run_generation

router = APIRouter(prefix="/generators", tags=["generators"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/new", response_class=HTMLResponse)
def new_generator(request: Request, case_id: int, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    doc_templates = db.query(DocumentTemplate).order_by(DocumentTemplate.display_name).all()
    return templates.TemplateResponse(
        "generator_new.html",
        {"request": request, "case": case, "doc_templates": doc_templates},
    )


@router.get("/step1", response_class=HTMLResponse)
def step1_get(request: Request, case_id: int, type: str, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    template = db.query(DocumentTemplate).filter_by(template_type=type).first()
    if not template:
        raise HTTPException(status_code=404)
    form_fields = json.loads(template.form_fields_json)
    return templates.TemplateResponse(
        "generator_step1.html",
        {"request": request, "case": case, "template": template, "form_fields": form_fields},
    )


@router.post("/step1", response_class=HTMLResponse)
async def step1_post(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    case_id = int(form["case_id"])
    template_type = form["template_type"]

    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404)
    template = db.query(DocumentTemplate).filter_by(template_type=template_type).first()
    if not template:
        raise HTTPException(status_code=404)

    form_fields = json.loads(template.form_fields_json)

    gen_doc = GeneratedDocument(
        case_id=case_id,
        template_id=template.id,
        status="draft",
    )
    db.add(gen_doc)
    db.flush()

    for field in form_fields:
        key = field["key"]
        value = form.get(key, "").strip() or None
        db.add(
            GeneratedDocField(
                generated_doc_id=gen_doc.id,
                field_key=key,
                field_value=value,
            )
        )
    db.commit()

    return RedirectResponse(url=f"/generators/{gen_doc.id}/step2", status_code=303)


@router.get("/{gen_id}/step2", response_class=HTMLResponse)
def step2_get(gen_id: int, request: Request, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)
    questions = json.loads(gen_doc.template.questions_json)
    return templates.TemplateResponse(
        "generator_step2.html",
        {"request": request, "gen_doc": gen_doc, "questions": questions},
    )


@router.post("/{gen_id}/step2", response_class=HTMLResponse)
async def step2_post(gen_id: int, request: Request, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)
    form = await request.form()
    questions = json.loads(gen_doc.template.questions_json)
    qa_data = {}
    for q in questions:
        qa_data[q["id"]] = form.get(q["id"], "").strip()

    # Store qa answers as a special field
    existing = (
        db.query(GeneratedDocField)
        .filter_by(generated_doc_id=gen_id, field_key="_qa_answers")
        .first()
    )
    if existing:
        existing.field_value = json.dumps(qa_data, ensure_ascii=False)
    else:
        db.add(
            GeneratedDocField(
                generated_doc_id=gen_id,
                field_key="_qa_answers",
                field_value=json.dumps(qa_data, ensure_ascii=False),
            )
        )
    db.commit()

    return RedirectResponse(url=f"/generators/{gen_id}/step3", status_code=303)


@router.get("/{gen_id}/step3", response_class=HTMLResponse)
def step3_get(gen_id: int, request: Request, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        "generator_step3.html",
        {"request": request, "gen_doc": gen_doc},
    )


@router.post("/{gen_id}/step3/questions", response_class=HTMLResponse)
async def step3_preliminary_questions(
    gen_id: int, request: Request, db: Session = Depends(get_db)
):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)

    form = await request.form()
    extra_context = form.get("extra_context", "")

    from app.services.llm_service import get_llm_service

    llm = get_llm_service()

    form_data = {f.field_key: f.field_value for f in gen_doc.fields if not f.field_key.startswith("_")}
    qa_field = next((f for f in gen_doc.fields if f.field_key == "_qa_answers"), None)
    qa_answers = json.loads(qa_field.field_value) if qa_field and qa_field.field_value else {}

    questions = llm.preliminary_questions(form_data, qa_answers, extra_context, case_summary=gen_doc.case.case_summary or "")

    return templates.TemplateResponse(
        "partials/preliminary_questions.html",
        {"request": request, "questions": questions},
    )


@router.post("/{gen_id}/step3")
async def step3_post(
    gen_id: int,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)

    form = await request.form()
    extra_context = form.get("extra_context", "").strip()
    prelim_answers = form.get("prelim_answers", "").strip()

    for key, val in [("_extra_context", extra_context), ("_prelim_answers", prelim_answers)]:
        existing = (
            db.query(GeneratedDocField)
            .filter_by(generated_doc_id=gen_id, field_key=key)
            .first()
        )
        if existing:
            existing.field_value = val
        else:
            db.add(GeneratedDocField(generated_doc_id=gen_id, field_key=key, field_value=val))

    gen_doc.status = "generating"
    db.commit()

    background.add_task(_run_generation_task, gen_id)

    return RedirectResponse(url=f"/generators/{gen_id}", status_code=303)


def _run_generation_task(gen_id: int) -> None:
    db = SessionLocal()
    try:
        run_generation(gen_id, db)
    finally:
        db.close()


@router.get("/{gen_id}", response_class=HTMLResponse)
def editor_get(gen_id: int, request: Request, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)
    latest_version = gen_doc.versions[-1] if gen_doc.versions else None
    warnings = json.loads(gen_doc.warnings_json) if gen_doc.warnings_json else []
    return templates.TemplateResponse(
        "generator_editor.html",
        {
            "request": request,
            "gen_doc": gen_doc,
            "latest_version": latest_version,
            "warnings": warnings,
        },
    )


@router.get("/{gen_id}/status")
def editor_status(gen_id: int, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)
    warnings = json.loads(gen_doc.warnings_json) if gen_doc.warnings_json else []
    return {
        "status": gen_doc.status,
        "version_count": len(gen_doc.versions),
        "warnings": warnings,
        "error_message": gen_doc.error_message,
    }


@router.post("/{gen_id}/messages", response_class=HTMLResponse)
async def add_message(gen_id: int, request: Request, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)

    form = await request.form()
    comment = form.get("comment", "").strip()
    if not comment:
        raise HTTPException(status_code=400, detail="Üres megjegyzés")

    # Save user message
    db.add(GenerationMessage(generated_doc_id=gen_id, role="user", content=comment))
    db.flush()

    # Get latest version content
    latest_version = gen_doc.versions[-1] if gen_doc.versions else None
    if not latest_version:
        raise HTTPException(status_code=400, detail="Nincs verzió a dokumentumhoz")

    from app.services.llm_service import get_llm_service

    llm = get_llm_service()
    new_content = llm.refine_document(latest_version.content, comment)

    new_version = GeneratedDocVersion(
        generated_doc_id=gen_id,
        version_number=len(gen_doc.versions) + 1,
        content=new_content,
    )
    db.add(new_version)

    # Save assistant message
    db.add(
        GenerationMessage(
            generated_doc_id=gen_id,
            role="assistant",
            content="A dokumentumot frissítettem a megjegyzés alapján.",
        )
    )
    db.commit()

    return templates.TemplateResponse(
        "partials/gen_message.html",
        {
            "request": request,
            "user_content": comment,
            "new_version": new_version,
            "version_count": len(gen_doc.versions),
        },
    )


@router.get("/{gen_id}/versions/{ver_id}", response_class=HTMLResponse)
def get_version(gen_id: int, ver_id: int, request: Request, db: Session = Depends(get_db)):
    version = db.get(GeneratedDocVersion, ver_id)
    if not version or version.generated_doc_id != gen_id:
        raise HTTPException(status_code=404)
    return HTMLResponse(content=version.content)


@router.post("/{gen_id}/approve")
def approve(gen_id: int, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)
    gen_doc.status = "approved"
    db.commit()
    return {"status": "approved"}


@router.get("/{gen_id}/download")
def download(gen_id: int, db: Session = Depends(get_db)):
    gen_doc = db.get(GeneratedDocument, gen_id)
    if not gen_doc:
        raise HTTPException(status_code=404)

    latest_version = gen_doc.versions[-1] if gen_doc.versions else None
    if not latest_version:
        raise HTTPException(status_code=400, detail="Nincs generált tartalom")

    from docxtpl import DocxTemplate

    template_path = gen_doc.template.docx_template_path
    if not template_path or not os.path.exists(template_path):
        raise HTTPException(status_code=500, detail="Sablon fájl nem található")

    context = {
        f.field_key: f.field_value or ""
        for f in gen_doc.fields
        if not f.field_key.startswith("_")
    }

    # Extract sections from HTML
    html = latest_version.content

    def extract_section(html_content: str, section_id: str) -> str:
        pattern = rf'<div[^>]*id="{section_id}"[^>]*>(.*?)</div>'
        match = re.search(pattern, html_content, re.DOTALL)
        if match:
            inner = match.group(1)
            return re.sub(r"<[^>]+>", "", inner).strip()
        return re.sub(r"<[^>]+>", "", html_content).strip()

    def strip_duplicate_header(text: str) -> str:
        """Eltávolítja az LLM által beírt dupla fejezetcímet a div elejéről.
        Pl. 'I. Tényállás\n...' → '...'
        """
        return re.sub(
            r"^\s*(I{1,3}V?\.?\s+)?(Tény[aá]ll[aá]s|Jogi\s+[eé]rvel[eé]s|K[eé]relem)\s*[\n:]?\s*",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()

    def fix_first_person(text: str) -> str:
        """Egyes szám első személyű igealakok cseréje harmadik személyre
        a tényállásban és jogi érvelésben. Csak a leggyakoribb minták."""
        pairs = [
            (r"\bkötöttem\b", "kötött a kérelmező"),
            (r"\bküldtem\b", "küldött a kérelmező"),
            (r"\bvásároltam\b", "vásárolta a kérelmező"),
            (r"\bészleltem\b", "észlelte a kérelmező"),
            (r"\bkészíttettem\b", "készíttette a kérelmező"),
            (r"\bérvényesítettem\b", "érvényesítette a kérelmező"),
            (r"\bteljesítettem\b", "teljesítette a kérelmező"),
            (r"\bbejelentettem\b", "bejelentette a kérelmező"),
            (r"\bkértem\b", "kérte a kérelmező"),
            (r"\bkapcsoltam\b", "kapcsolta a kérelmező"),
            (r"\bmegvásároltam\b", "megvásárolta a kérelmező"),
            (r"\bbizonyítottam\b", "bizonyította a kérelmező"),
            (r"\bfoglaltam\b", "foglalta a kérelmező"),
            (r"\bjeleztem\b", "jelezte a kérelmező"),
            (r"\btájékoztattam\b", "tájékoztatta a kérelmező"),
        ]
        for pattern, replacement in pairs:
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        return text

    tenyallas_raw = extract_section(html, "tenyallas")
    jogi_ervel_raw = extract_section(html, "jogi_ervel")
    kerelem_raw = extract_section(html, "kerelem")

    context["LLM_TENYALLAS"] = fix_first_person(strip_duplicate_header(tenyallas_raw))
    context["LLM_JOGI_ERVEL"] = fix_first_person(strip_duplicate_header(jogi_ervel_raw))
    context["LLM_KERELEM"] = strip_duplicate_header(kerelem_raw)  # kérelemben az első személy OK

    tpl = DocxTemplate(template_path)
    tpl.render(context)

    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
        tpl.save(tmp.name)
        tmp_path = tmp.name

    return FileResponse(
        tmp_path,
        filename=f"generalt_dokumentum_{gen_id}.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
