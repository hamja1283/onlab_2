from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    path: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
    case_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    case_summary_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    @property
    def summary_is_stale(self) -> bool:
        if not self.case_summary or not self.case_summary_updated_at:
            return False
        return any(
            doc.processed_at and doc.processed_at > self.case_summary_updated_at
            for doc in self.documents
            if doc.status == "done"
        )

    documents: Mapped[list["Document"]] = relationship(  # noqa: F821
        back_populates="case", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["Conversation"]] = relationship(  # noqa: F821
        back_populates="case", cascade="all, delete-orphan"
    )
    generated_documents: Mapped[list["GeneratedDocument"]] = relationship(  # noqa: F821
        back_populates="case", cascade="all, delete-orphan"
    )
