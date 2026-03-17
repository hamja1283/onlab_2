"""LLM service – absztrakt interfész + Gemini implementáció.

Megjegyzés: response_schema Pydantic modellel nem működik megbízhatóan
a google-generativeai 0.8.x-ben (default értékek hibát okoznak).
Helyette: response_mime_type="application/json" + manuális Pydantic parsing.
"""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import google.generativeai as genai

from app.config import get_settings
from app.schemas.extraction import DocumentExtraction
from app.schemas.qa import QAResponse


@dataclass
class LLMAnswer:
    response: QAResponse
    tokens_used: int


class LLMService(ABC):
    @abstractmethod
    def extract(self, text: str) -> DocumentExtraction:
        """Strukturált adatkinyerés dokumentumszövegből."""
        ...

    @abstractmethod
    def answer(self, context: str, history: list[dict], question: str) -> LLMAnswer:
        """Q&A hívás: context = összefűzött dokumentumszöveg(ek)."""
        ...


class GeminiService(LLMService):
    _EXTRACTION_SYSTEM = """Te egy jogi dokumentumfeldolgozó AI vagy.
A megadott dokumentumszövegből nyerd ki a kért strukturált adatokat.
Ha egy adat nem szerepel a dokumentumban, a field_value értéke legyen null.
Ne következtess, ne egészíts ki külső tudásból.
Minden kinyert értékhez add meg a source_text mezőt – szó szerinti idézet a dokumentumból.

Válaszolj KIZÁRÓLAG valid JSON-ban, az alábbi struktúra szerint:
{
  "document_type": "string",
  "fields": [
    {
      "field_key": "string",
      "field_label": "string",
      "field_category": "Felek|Dátumok|Jogszabályi hivatkozások|Összegek és határértékek|Azonosítók|Aláírók|Ingatlan adatok|Dokumentum típus és adatok",
      "field_value": "string or null",
      "confidence": 0.0-1.0,
      "source_page": integer or null,
      "source_text": "string or null",
      "ocr_uncertain": false
    }
  ],
  "extraction_notes": "string or null",
  "low_quality_warning": "string or null"
}"""

    _QA_SYSTEM = """Te egy jogi dokumentumfeldolgozó AI vagy.
Kizárólag az alábbiakban megadott dokumentumszövegek alapján válaszolj.
Ha a kérdés megválaszolásához szükséges információ nem szerepel a dokumentumokban, jelezd:
"Ezt a dokumentumokból nem tudom megállapítani."
Ne következtess, ne egészíts ki külső tudásból.

Az "answer" mező Markdown formázást támogat – használd, ha javítja az olvashatóságot:
- Táblázatok (| Fejléc | Fejléc |\\n|---|---|\\n| Adat | Adat | formátumban)
- Félkövér (**szöveg**), dőlt (*szöveg*)
- Felsorolás (- elem) vagy számozott lista (1. elem)
- Alcím (## vagy ###) hosszabb válaszoknál

Válaszolj KIZÁRÓLAG valid JSON-ban:
{
  "answer": "string (opcionálisan Markdown formázással)",
  "sources": [
    {
      "document_id": integer,
      "source_text": "string",
      "page_number": integer
    }
  ],
  "not_found": false
}"""

    def __init__(self):
        settings = get_settings()
        genai.configure(api_key=settings.google_api_key)
        self._model = genai.GenerativeModel(settings.gemini_model)

    def extract(self, text: str) -> DocumentExtraction:
        prompt = f"{self._EXTRACTION_SYSTEM}\n\nDokumentum szövege:\n{text}"
        response = self._model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
            ),
        )
        # JSON tisztítás – néha ```json ... ``` blokkba csomagolja
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return DocumentExtraction.model_validate_json(raw.strip())

    def answer(self, context: str, history: list[dict[str, Any]], question: str) -> LLMAnswer:
        system_with_context = f"{self._QA_SYSTEM}\n\nDokumentumok:\n{context}"
        messages = [{"role": "user", "parts": [system_with_context]}]
        for msg in history:
            role = "model" if msg["role"] == "assistant" else msg["role"]
            messages.append({"role": role, "parts": [msg["content"]]})
        messages.append({"role": "user", "parts": [question]})

        response = self._model.generate_content(
            messages,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
            ),
        )
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        qa_response = QAResponse.model_validate_json(raw.strip())
        tokens_used = getattr(response.usage_metadata, "total_token_count", 0) or 0
        return LLMAnswer(response=qa_response, tokens_used=tokens_used)


def get_llm_service() -> LLMService:
    return GeminiService()
