"""Q&A chat service – dokumentum- és ügy szintű kérdés-válasz."""

from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.document import Document
from app.models.message import Message, MessageSource
from app.models.raw_text import RawText
from app.services import llm_service as llm_module
from app.services.location_service import find_bboxes


TOKENS_PER_PAGE = 700
SYSTEM_PROMPT_OVERHEAD = 500


def estimate_tokens(db: Session, conversation: Conversation) -> int:
    """Becsüli a következő kérdés token felhasználását."""
    if conversation.scope == "document":
        doc = db.get(Document, conversation.document_id)
        pages = doc.total_pages or 1
    else:
        docs = db.query(Document).filter_by(case_id=conversation.case_id, status="done").all()
        pages = sum(d.total_pages or 1 for d in docs)

    history_tokens = sum(
        len(m.content) // 4 for m in conversation.messages
    )
    return pages * TOKENS_PER_PAGE + history_tokens + SYSTEM_PROMPT_OVERHEAD


def _build_context(db: Session, conversation: Conversation) -> str:
    """Összefűzi a releváns dokumentumok raw_texts tartalmát."""
    if conversation.scope == "document":
        doc_ids = [conversation.document_id]
    else:
        doc_ids = [
            d.id for d in db.query(Document).filter_by(
                case_id=conversation.case_id, status="done"
            ).all()
        ]

    parts = []
    for doc_id in doc_ids:
        doc = db.get(Document, doc_id)
        pages = (
            db.query(RawText)
            .filter_by(document_id=doc_id)
            .order_by(RawText.page_number)
            .all()
        )
        doc_text = "\n\n".join(f"[Oldal {p.page_number}]\n{p.text}" for p in pages)
        parts.append(f"=== Dokumentum: {doc.filename} (ID: {doc_id}) ===\n{doc_text}")

    return "\n\n".join(parts)


def ask(conversation: Conversation, question: str, db: Session) -> Message:
    """Kérdés feldolgozása és válasz mentése."""
    context = _build_context(db, conversation)
    history = [
        {"role": m.role, "content": m.content}
        for m in conversation.messages
    ]
    estimated = estimate_tokens(db, conversation)

    # Felhasználói üzenet mentése
    user_msg = Message(
        conversation_id=conversation.id,
        role="user",
        content=question,
    )
    db.add(user_msg)
    db.flush()

    # LLM hívás
    llm = llm_module.get_llm_service()
    result = llm.answer(context, history, question)

    # Válasz mentése
    assistant_msg = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=result.response.answer,
        estimated_tokens=result.tokens_used or estimated,
    )
    db.add(assistant_msg)
    db.flush()

    # Forrás koordináták keresése és mentése
    for source in result.response.sources:
        doc = db.get(Document, source.document_id)
        bboxes = []
        if doc and doc.doc_type == "pdf":
            import os
            from app.models.case import Case
            case = db.get(Case, doc.case_id)
            full_path = os.path.join(case.path, doc.relative_path)
            bboxes = find_bboxes(full_path, source.source_text)

        if bboxes:
            page_num, x0, y0, x1, y1 = bboxes[0]
        else:
            page_num, x0, y0, x1, y1 = source.page_number, None, None, None, None

        db.add(MessageSource(
            message_id=assistant_msg.id,
            document_id=source.document_id,
            source_text=source.source_text,
            page_number=page_num,
            x0=x0, y0=y0, x1=x1, y1=y1,
        ))

    db.commit()
    db.refresh(assistant_msg)
    return assistant_msg
