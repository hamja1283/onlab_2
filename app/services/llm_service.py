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

    @abstractmethod
    def preliminary_questions(self, form_data: dict, qa: dict, extra_context: str) -> list[str]:
        """Tisztázó kérdések generálása a megadott adatok alapján."""
        ...

    @abstractmethod
    def analyze_case(self, form_data: dict, qa: dict, extra: str, example_text: str) -> str:
        """Ügy elemzése – szöveges összefoglalás a dokumentumgeneráláshoz."""
        ...

    @abstractmethod
    def generate_document(
        self,
        analysis: str,
        form_data: dict,
        qa: dict,
        extra: str,
        template_type: str,
        example_text: str,
        questions: list,
    ) -> str:
        """Jogi dokumentum generálása HTML formátumban."""
        ...

    @abstractmethod
    def validate_document(self, doc_html: str, required_elements: list[str]) -> list[str]:
        """Dokumentum validálása – hiányzó elemek listája."""
        ...

    @abstractmethod
    def refine_document(self, doc_html: str, comment: str) -> str:
        """Dokumentum finomítása megjegyzés alapján, HTML kimenet."""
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

Ha egy állítást alátámasztó forrást adol meg a "sources" tömbben, jelöld a válasz szövegében szögletes zárójelben a forrás 1-alapú sorszámával: [1], [2] stb.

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


    def preliminary_questions(self, form_data: dict, qa: dict, extra_context: str) -> list[str]:
        prompt = f"""Te egy jogi dokumentumszövegező asszisztens vagy.
Az alábbi adatok alapján fogalmazz meg legfeljebb 5 tisztázó kérdést, amelyek segíthetnek a dokumentum pontosabb elkészítésében.
Ha minden szükséges adat megvan, visszaadhatsz üres listát is.

Kitöltött adatok: {json.dumps(form_data, ensure_ascii=False)}
Kérdések és válaszok: {json.dumps(qa, ensure_ascii=False)}
Extra kontextus: {extra_context}

Válaszolj KIZÁRÓLAG valid JSON tömbben (string-ek listája):
["kérdés1", "kérdés2", ...]"""

        response = self._model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(response_mime_type="application/json"),
        )
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
        return result if isinstance(result, list) else []

    def analyze_case(self, form_data: dict, qa: dict, extra: str, example_text: str) -> str:
        prompt = f"""Te egy jogi dokumentumszövegező asszisztens vagy.
Elemezd az alábbi ügyet és foglalja össze a lényeges tényeket, jogi kérdéseket és a kérelem alapját.
Ez az elemzés segít majd a dokumentum megírásában.

Kitöltött adatok: {json.dumps(form_data, ensure_ascii=False)}
Kérdések és válaszok: {json.dumps(qa, ensure_ascii=False)}
Extra kontextus: {extra}
{"Példa dokumentum (referencia): " + example_text[:2000] if example_text else ""}

Adj részletes elemzést magyar nyelven."""

        response = self._model.generate_content(prompt)
        return response.text.strip()

    def generate_document(
        self,
        analysis: str,
        form_data: dict,
        qa: dict,
        extra: str,
        template_type: str,
        example_text: str,
        questions: list,
    ) -> str:
        questions_with_answers = []
        for q in questions:
            answer = qa.get(q["id"], "")
            if answer:
                questions_with_answers.append(f"K: {q['question']}\nV: {answer}")
        qa_text = "\n\n".join(questions_with_answers)

        prompt = f"""Te egy jogi dokumentumszövegező asszisztens vagy. Írj egy '{template_type}' típusú jogi dokumentumot HTML formátumban.

ELEMZÉS:
{analysis}

KITÖLTÖTT ADATOK:
{json.dumps(form_data, ensure_ascii=False, indent=2)}

KÉRDÉSEK ÉS VÁLASZOK:
{qa_text}

EXTRA KONTEXTUS:
{extra}

{"PÉLDADOKUMENTUM (stílus és struktúra referencia):\\n" + example_text[:3000] if example_text else ""}

UTASÍTÁSOK:
- Írj teljes, professzionális jogi dokumentumot
- Használj megfelelő jogi terminológiát
- A dokumentum legyen strukturált: tényállás, jogi érvelés, kérelem szekciókkal
- HTML formátum: használj <div>, <p>, <h2>, <h3> tageket
- A tényállás szekciót jelöld: <div id="tenyallas">...</div>
- A jogi érvelés szekciót jelöld: <div id="jogi_ervel">...</div>
- A kérelem szekciót jelöld: <div id="kerelem">...</div>
- Minden szekció legyen részletes és jogilag megalapozott
- Hivatkozz releváns jogszabályokra ahol szükséges

Válaszolj CSAK a HTML tartalommal, markdown vagy kódblokk nélkül."""

        response = self._model.generate_content(prompt)
        content = response.text.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("html"):
                content = content[4:]
            content = content.rsplit("```", 1)[0]
        return content.strip()

    def validate_document(self, doc_html: str, required_elements: list[str]) -> list[str]:
        if not required_elements:
            return []

        prompt = f"""Te egy jogi dokumentum ellenőrző AI vagy.
Ellenőrizd, hogy az alábbi HTML dokumentum tartalmazza-e az összes szükséges elemet.
Ha hiányzik valami, add meg mint figyelmeztetést.

Szükséges elemek:
{json.dumps(required_elements, ensure_ascii=False)}

Dokumentum:
{doc_html[:5000]}

Válaszolj KIZÁRÓLAG valid JSON tömbben (hiányzó/hiányos elemek listája, ha minden ok üres lista):
["figyelmeztetés1", "figyelmeztetés2", ...]"""

        response = self._model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(response_mime_type="application/json"),
        )
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
        return result if isinstance(result, list) else []

    def refine_document(self, doc_html: str, comment: str) -> str:
        prompt = f"""Te egy jogi dokumentumszövegező asszisztens vagy.
Módosítsd az alábbi HTML dokumentumot a megjegyzés alapján.
Tartsd meg a dokumentum struktúráját és formátumát (id attribútumok: tenyallas, jogi_ervel, kerelem).

MEGJEGYZÉS: {comment}

DOKUMENTUM:
{doc_html}

Válaszolj CSAK a módosított HTML tartalommal, markdown vagy kódblokk nélkül."""

        response = self._model.generate_content(prompt)
        content = response.text.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("html"):
                content = content[4:]
            content = content.rsplit("```", 1)[0]
        return content.strip()


def get_llm_service() -> LLMService:
    return GeminiService()
