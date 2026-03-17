from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ExtractedFieldModel(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    field_key: Mapped[str] = mapped_column(String, nullable=False)
    field_label: Mapped[str] = mapped_column(String, nullable=False)
    field_category: Mapped[str] = mapped_column(String, nullable=False)
    field_value: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    is_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    is_valid: Mapped[Optional[bool]] = mapped_column(Boolean)
    validation_msg: Mapped[Optional[str]] = mapped_column(Text)
    ocr_uncertain: Mapped[bool] = mapped_column(Boolean, default=False)
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    source_text: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    document: Mapped["Document"] = relationship(  # noqa: F821
        back_populates="extracted_fields"
    )
    locations: Mapped[list["FieldLocation"]] = relationship(
        back_populates="field", cascade="all, delete-orphan"
    )


class FieldLocation(Base):
    __tablename__ = "field_locations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    field_id: Mapped[int] = mapped_column(
        ForeignKey("extracted_fields.id", ondelete="CASCADE")
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    x0: Mapped[float] = mapped_column(Float, nullable=False)
    y0: Mapped[float] = mapped_column(Float, nullable=False)
    x1: Mapped[float] = mapped_column(Float, nullable=False)
    y1: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    field: Mapped["ExtractedFieldModel"] = relationship(back_populates="locations")
