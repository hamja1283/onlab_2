from pydantic import BaseModel


class SourceQuote(BaseModel):
    document_id: int
    source_text: str
    page_number: int


class QAResponse(BaseModel):
    answer: str
    sources: list[SourceQuote]
    not_found: bool = False
