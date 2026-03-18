from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.message import Message
from app.services.qa_service import ask

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/conversations/new")
def new_conversation(
    case_id: int,
    scope: str,
    document_id: int = None,
    db: Session = Depends(get_db),
):
    """GET link-ből érkező conversation létrehozás + redirect."""
    if scope not in ("document", "case"):
        raise HTTPException(status_code=400, detail="scope értéke 'document' vagy 'case' lehet")
    conv = Conversation(case_id=case_id, document_id=document_id, scope=scope)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return RedirectResponse(f"/conversations/{conv.id}", status_code=303)


@router.get("/conversations/{conv_id}", response_class=HTMLResponse)
def conversation_view(conv_id: int, request: Request, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(status_code=404)

    # Dokumentumok listája a jobb panelhez (tab-okhoz)
    if conv.scope == "document" and conv.document_id:
        docs = [db.get(Document, conv.document_id)]
    else:
        docs = (
            db.query(Document)
            .filter_by(case_id=conv.case_id, status="done")
            .all()
        )

    return templates.TemplateResponse(
        "conversation.html",
        {
            "request": request,
            "conv": conv,
            "docs": docs,
        },
    )


@router.post("/conversations/{conv_id}/messages", response_class=HTMLResponse)
def send_message(
    conv_id: int,
    request: Request,
    question: str = Form(...),
    db: Session = Depends(get_db),
):
    if not question.strip():
        raise HTTPException(status_code=400, detail="A kérdés nem lehet üres")
    conv = db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(status_code=404)

    try:
        from google.api_core.exceptions import ResourceExhausted
        assistant_msg = ask(conv, question.strip(), db)
    except ResourceExhausted:
        raise HTTPException(status_code=429, detail="rate_limit")

    return templates.TemplateResponse(
        "partials/message.html",
        {
            "request": request,
            "question": question.strip(),
            "msg": assistant_msg,
            "conv_id": conv_id,
        },
    )


@router.get("/conversations/{conv_id}/messages/{msg_id}/sources")
def message_sources(conv_id: int, msg_id: int, db: Session = Depends(get_db)):
    from app.models.message import Message
    msg = db.get(Message, msg_id)
    if not msg or msg.conversation_id != conv_id:
        raise HTTPException(status_code=404)
    return [
        {
            "document_id": s.document_id,
            "source_text": s.source_text,
            "page_number": s.page_number,
            "x0": s.x0, "y0": s.y0, "x1": s.x1, "y1": s.y1,
        }
        for s in msg.sources
    ]


@router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: int, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(status_code=404)
    db.delete(conv)
    db.commit()
    return {"deleted": True}
