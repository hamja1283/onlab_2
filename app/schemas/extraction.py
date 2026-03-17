from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class FieldCategory(str, Enum):
    PARTIES = "Felek"
    DATES = "Dátumok"
    REFERENCES = "Jogszabályi hivatkozások"
    AMOUNTS = "Összegek és határértékek"
    IDENTIFIERS = "Azonosítók"
    SIGNATORIES = "Aláírók"
    PROPERTY = "Ingatlan adatok"
    DOCUMENT_INFO = "Dokumentum típus és adatok"


class ExtractedField(BaseModel):
    field_key: str
    field_label: str
    field_category: FieldCategory
    field_value: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    source_page: Optional[int] = None
    source_text: Optional[str] = None
    ocr_uncertain: bool = False


class DocumentExtraction(BaseModel):
    document_type: Optional[str] = None
    fields: list[ExtractedField]
    extraction_notes: Optional[str] = None
    low_quality_warning: Optional[str] = None

    @field_validator("document_type", "extraction_notes", "low_quality_warning", mode="before")
    @classmethod
    def _coerce_none_str(cls, v: object) -> Optional[str]:
        if v is None or v == "":
            return None
        return str(v) if not isinstance(v, str) else v
