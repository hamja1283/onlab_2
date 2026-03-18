from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class GeneratedDocument(Base):
    __tablename__ = "generated_documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    template_id: Mapped[int] = mapped_column(ForeignKey("document_templates.id"))
    status: Mapped[str] = mapped_column(String, default="draft")  # draft | generating | approved | error
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    warnings_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    case: Mapped["Case"] = relationship(back_populates="generated_documents")  # noqa: F821
    template: Mapped["DocumentTemplate"] = relationship(back_populates="generated_documents")  # noqa: F821
    fields: Mapped[list["GeneratedDocField"]] = relationship(
        back_populates="generated_doc", cascade="all, delete-orphan"
    )
    versions: Mapped[list["GeneratedDocVersion"]] = relationship(
        back_populates="generated_doc",
        cascade="all, delete-orphan",
        order_by="GeneratedDocVersion.version_number",
    )
    messages: Mapped[list["GenerationMessage"]] = relationship(
        back_populates="generated_doc",
        cascade="all, delete-orphan",
        order_by="GenerationMessage.created_at",
    )


class GeneratedDocField(Base):
    __tablename__ = "generated_doc_fields"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    generated_doc_id: Mapped[int] = mapped_column(
        ForeignKey("generated_documents.id", ondelete="CASCADE")
    )
    field_key: Mapped[str] = mapped_column(String, nullable=False)
    field_value: Mapped[Optional[str]] = mapped_column(Text)

    generated_doc: Mapped["GeneratedDocument"] = relationship(back_populates="fields")


class GeneratedDocVersion(Base):
    __tablename__ = "generated_doc_versions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    generated_doc_id: Mapped[int] = mapped_column(
        ForeignKey("generated_documents.id", ondelete="CASCADE")
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)  # HTML
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    generated_doc: Mapped["GeneratedDocument"] = relationship(back_populates="versions")


class GenerationMessage(Base):
    __tablename__ = "generation_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    generated_doc_id: Mapped[int] = mapped_column(
        ForeignKey("generated_documents.id", ondelete="CASCADE")
    )
    role: Mapped[str] = mapped_column(String, nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    generated_doc: Mapped["GeneratedDocument"] = relationship(back_populates="messages")
