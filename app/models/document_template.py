from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class DocumentTemplate(Base):
    __tablename__ = "document_templates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    template_type: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    docx_template_path: Mapped[Optional[str]] = mapped_column(String)
    example_text: Mapped[Optional[str]] = mapped_column(Text)
    form_fields_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    questions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    required_elements_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    generated_documents: Mapped[list["GeneratedDocument"]] = relationship(  # noqa: F821
        back_populates="template"
    )
