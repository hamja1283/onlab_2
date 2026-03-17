from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String, nullable=False)
    relative_path: Mapped[str] = mapped_column(String, nullable=False)
    file_hash: Mapped[str] = mapped_column(String, nullable=False)
    file_size: Mapped[Optional[int]] = mapped_column(Integer)
    modified_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    doc_type: Mapped[Optional[str]] = mapped_column(String)  # 'pdf' | 'docx' | 'txt'
    total_pages: Mapped[Optional[int]] = mapped_column(Integer)
    is_scanned: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_low_quality: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String, default="pending")
    # pending | processing | done | error
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    case: Mapped["Case"] = relationship(back_populates="documents")  # noqa: F821
    extracted_fields: Mapped[list["ExtractedFieldModel"]] = relationship(  # noqa: F821
        back_populates="document", cascade="all, delete-orphan"
    )
    raw_texts: Mapped[list["RawText"]] = relationship(  # noqa: F821
        back_populates="document", cascade="all, delete-orphan"
    )
