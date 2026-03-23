"""LLM service – absztrakt interfész + Gemini implementáció.

Megjegyzés: response_schema Pydantic modellel nem működik megbízhatóan
a google-generativeai 0.8.x-ben (default értékek hibát okoznak).
Helyette: response_mime_type="application/json" + manuális Pydantic parsing.
"""

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import google.generativeai as genai

logger = logging.getLogger(__name__)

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
    def summarize_case(self, documents_data: list[dict]) -> str:
        """Ügy-szintű összefoglaló az összes feldolgozott dokumentum alapján."""
        ...

    @abstractmethod
    def preliminary_questions(self, form_data: dict, qa: dict, extra_context: str, case_summary: str = "") -> list[str]:
        """Tisztázó kérdések generálása a megadott adatok alapján."""
        ...

    @abstractmethod
    def generate_document(
        self,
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
    def analyze_case(
        self,
        form_data: dict,
        qa: dict,
        extra: str,
        template_type: str,
    ) -> str:
        """Jogi előelemzés: fogyasztói státusz, alkalmazandó §-ok, kulcstények."""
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
        # Több API kulcs támogatása: GOOGLE_API_KEYS="key1,key2,key3" vesszővel elválasztva
        # Ha nincs megadva, visszaesik a GOOGLE_API_KEY-re
        if settings.google_api_keys:
            self._api_keys = [k.strip() for k in settings.google_api_keys.split(",") if k.strip()]
        elif settings.google_api_key:
            self._api_keys = [settings.google_api_key]
        else:
            raise ValueError("Nincs API kulcs megadva (GOOGLE_API_KEY vagy GOOGLE_API_KEYS).")
        self._key_index = 0
        self._model_name = settings.gemini_model
        self._fast_model_name = settings.gemini_fast_model
        self._configure_current_key()

    def _configure_current_key(self) -> None:
        genai.configure(api_key=self._api_keys[self._key_index])
        self._model = genai.GenerativeModel(self._model_name)
        self._fast_model = genai.GenerativeModel(self._fast_model_name)
        logger.info(
            f"Aktív Gemini API kulcs: index {self._key_index + 1}/{len(self._api_keys)} "
            f"(quality={self._model_name}, fast={self._fast_model_name})"
        )

    def _rotate_key(self) -> bool:
        """Rotál a következő kulcsra. True ha volt még szabad kulcs."""
        next_index = (self._key_index + 1) % len(self._api_keys)
        if next_index == 0 and len(self._api_keys) == 1:
            return False  # Csak egy kulcs van, nincs hova rotálni
        self._key_index = next_index
        self._configure_current_key()
        logger.warning(f"Kvóta kimerült – rotálás a következő kulcsra (index {self._key_index + 1}/{len(self._api_keys)})")
        return True

    def _generate(self, *args, **kwargs):
        """generate_content wrapper automatikus kulcsrotálással 429 és invalid key esetén."""
        import time
        import google.api_core.exceptions
        attempts = 0
        while attempts < len(self._api_keys):
            try:
                return self._model.generate_content(*args, **kwargs)  # noqa – ez a _generate belső hívása
            except google.api_core.exceptions.ResourceExhausted:
                attempts += 1
                logger.warning(f"429 kvóta kimerült (kulcs {self._key_index + 1}/{len(self._api_keys)})")
                if not self._rotate_key() or attempts >= len(self._api_keys):
                    raise Exception("Minden API kulcs napi kvótája kimerült. Próbálkozz holnap.")
                time.sleep(2)
            except google.api_core.exceptions.InvalidArgument as e:
                if "API_KEY_INVALID" in str(e) or "API key not valid" in str(e):
                    attempts += 1
                    logger.error(f"Érvénytelen API kulcs (index {self._key_index + 1}/{len(self._api_keys)}), rotálás...")
                    if not self._rotate_key() or attempts >= len(self._api_keys):
                        raise Exception("Minden API kulcs érvénytelen. Ellenőrizd a .env fájlban a GOOGLE_API_KEYS értékét.")
                else:
                    raise
        raise Exception("Minden API kulcs kvótája kimerült.")

    def _generate_fast(self, *args, **kwargs):
        """Gyors modell (gemini-2.0-flash) – preliminary_questions, validate_document.
        Magasabb free-tier limit, alacsonyabb válaszminőség."""
        import time
        import google.api_core.exceptions
        attempts = 0
        while attempts < len(self._api_keys):
            try:
                return self._fast_model.generate_content(*args, **kwargs)
            except google.api_core.exceptions.ResourceExhausted:
                attempts += 1
                logger.warning(f"[fast] 429 kvóta kimerült (kulcs {self._key_index + 1}/{len(self._api_keys)})")
                if not self._rotate_key() or attempts >= len(self._api_keys):
                    raise Exception("Minden API kulcs napi kvótája kimerült. Próbálkozz holnap.")
                time.sleep(2)
            except google.api_core.exceptions.InvalidArgument as e:
                if "API_KEY_INVALID" in str(e) or "API key not valid" in str(e):
                    attempts += 1
                    logger.error(f"[fast] Érvénytelen API kulcs (index {self._key_index + 1}), rotálás...")
                    if not self._rotate_key() or attempts >= len(self._api_keys):
                        raise Exception("Minden API kulcs érvénytelen.")
                else:
                    raise
        raise Exception("Minden API kulcs kvótája kimerült.")

    def extract(self, text: str) -> DocumentExtraction:
        prompt = f"{self._EXTRACTION_SYSTEM}\n\nDokumentum szövege:\n{text}"
        response = self._generate(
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

        response = self._generate(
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


    def summarize_case(self, documents_data: list[dict]) -> str:
        doc_sections = []
        for doc in documents_data:
            lines = [f"Dokumentum: {doc['name']}"]
            for key, value in doc.get("fields", {}).items():
                lines.append(f"  {key}: {value}")
            if doc.get("raw_text"):
                lines.append(f"  Szövegrészlet: {doc['raw_text'][:800]}")
            doc_sections.append("\n".join(lines))

        prompt = f"""Te egy jogi dokumentumfeldolgozó AI vagy.
Az alábbi dokumentumok alapján írj tömör (~200-300 szó) magyar narratív összefoglalót az ügyről.
Foglalja össze: kik az érintett felek, mi történt, mi a jogvita tárgya.
Ne használj bullet pointokat – folyamatos szöveget írj.

DOKUMENTUMOK:
{chr(10).join(doc_sections)}"""

        response = self._generate(prompt)
        return response.text.strip()

    def preliminary_questions(self, form_data: dict, qa: dict, extra_context: str, case_summary: str = "") -> list[str]:
        summary_section = f"\nÜgyháttér:\n{case_summary}\n" if case_summary else ""
        prompt = f"""Te egy jogi dokumentumszövegező asszisztens vagy.
Az alábbi adatok alapján fogalmazz meg legfeljebb 5 tisztázó kérdést, amelyek segíthetnek a dokumentum pontosabb elkészítésében.
Ha minden szükséges adat megvan, visszaadhatsz üres listát is.
{summary_section}
Kitöltött adatok: {json.dumps(form_data, ensure_ascii=False)}
Kérdések és válaszok: {json.dumps(qa, ensure_ascii=False)}
Extra kontextus: {extra_context}

Válaszolj KIZÁRÓLAG valid JSON tömbben (string-ek listája):
["kérdés1", "kérdés2", ...]"""

        response = self._generate_fast(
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

    def analyze_case(
        self,
        form_data: dict,
        qa: dict,
        extra: str,
        template_type: str,
    ) -> str:
        """Jogi előelemzés: fogyasztói státusz, alkalmazandó §-ok, kulcstények.
        Rövid szöveges összefoglaló, ami a generate_document kontextusa lesz."""
        prompt = f"""Te egy tapasztalt jogi szakértő vagy. Elemezd az alábbi ügyadatokat és
adj egy rövid (max. 10 mondat) jogi előelemzést, ami segíti a dokumentumszövegezést.

Dokumentum típusa: {template_type}

Felek adatai és kitöltött mezők:
{json.dumps(form_data, ensure_ascii=False, indent=2)}

Kérdés-válasz adatok:
{json.dumps(qa, ensure_ascii=False, indent=2)}

Extra kontextus: {extra[:1000]}

Az elemzés tartalmazza:
1. FOGYASZTÓI STÁTUSZ: Fogyasztói szerz.-e (Ptk. 8:1. § 3. pont)? Igen/Nem és indoklás.
   (Fogyasztói = magánszemély, nem üzleti/szakmai célra. Ha "üzleti célra", "telephelyre",
   "vállalkozás" szerepel → NEM fogyasztói!)
2. KULCS TÉNYEK: A dokumentum szempontjából legfontosabb 3-5 tény, pontos számadatokkal.
3. ALKALMAZANDÓ §-OK: Csak a tényállásra valóban illő jogszabályhelyek (törvény évszámával).
   (Kjnp. = 2008. évi XLV. törvény; Ptk. = 2013. évi V. törvény)
4. DOKUMENTUM CÉLJA: Egy mondatban, mit kér/jelent be ez az irat.

Válaszolj tömören, strukturáltan, magyarul."""

        response = self._generate(prompt)
        return response.text.strip()

    # ---------------------------------------------------------------------------
    # Sablon-típusonkénti rövid jogi keret.
    # Elvek: max ~30 sor, csak a BODY szövegéhez szükséges §§, template-specifikus szabályok.
    # A kötelező nyilatkozatok (Kjnp. 4. §, 12. §, párhuzamos eljárás) NEM szerepelnek itt
    # – azokat a generator_service.py fűzi hozzá determinisztikusan.
    # ---------------------------------------------------------------------------
    _TYPE_LEGAL_CONTEXT: dict[str, str] = {
        "elozetels_bizonyitas_tanu": """
DOKUMENTUM: Előzetes bizonyítás – tanúmeghallgatás (közjegyző előtti eljárás)

FELEK AZONOSÍTÁSA – TÉNYÁLLÁS ELSŐ BEKEZDÉSEKÉNT KÖTELEZŐ:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) kérelmező az előzetes bizonyítás elrendelése iránt fordul
[kerelmezett_nev] (lakóhelye/székhelye: [kerelmezett_cim]) kérelmezett ellen."

I. TÉNYÁLLÁS – kötelező bekezdések sorrendben:
1. Felek azonosítása (fenti formában)
2. Adásvétel: jármű adatai (márka, típus, rendszám, alvázszám), vételár, dátum, tanú neve ha van
3. Hiba felfedezése: időpont (hány nappal az átadás után), pontos tünetek
4. Szakvélemény: kiállító neve, dátum, iktatószám, MINDEN mért érték szó szerint (mm, bar stb.),
   javítási költség (sáv is), megállapítás a hiba átadás előtti fennállásáról
5. Szavatossági igény: felszólítólevél dátuma, iktatószám ha van, követelt összeg/intézkedés,
   kérelmezett mulasztásának ténye
6. Tanú egészsége: diagnózis teljes neve + BNO kód, stádium (pl. H-Y II–III.),
   orvosi igazolás kiállítója és dátuma, prognózis időtávja

II. JOGI ÉRVELÉS – két sorszámozott alfejezet:
"1. A kellékszavatossági igény megalapozottsága"
  -> Ptk. 6:157. § (1) – hibás teljesítés fogalma
  -> Ptk. 6:159. § (1) – kellékszavatossági jogok (csere, javítás, árcsökkentés)
  -> Ptk. 6:158. § (1) – vélelem: fogyasztói szerz.-nél 1 évig a hiba teljesítéskori fennállásáról
  -> TILOS: Ptk. 6:162. § – az a hiba közléséről szól, nem a vélelemről
"2. Az előzetes bizonyítás szükségessége – bizonyítási veszélyhelyzet"
  -> Kjnp. 17. § (1) b) pont – előzetes bizonyítás jogi érdek alapján
  -> TILOS: Pp.-re hivatkozni az előzetes bizonyítás jogalapjaként – ez közjegyző előtti eljárás, a Kjnp. az egyedüli alap
  -> Alkalmazd konkrétan: a tanú BNO kódja, stádiuma, prognózisa miért indokolja a sürgősséget

III. KÉRELEM – sorszámozott pontok (CSAK az érdemi kérések, 1-4):
1. Előzetes bizonyítás elrendelése, tanú megidézése (Kjnp. 17. § (1) b) alapján),
   a tanú teljes neve és lakcíme megjelölésével
2. Konkrét kérdések a tanúhoz (min. 4 kérdés): adásvétel körülményei, eladó nyilatkozatai,
   jármű állapota, ismert hibák
3. Tanúvallomás hiteles rögzítése
4. Díjfelhívás kézbesítési kérelme
[A kötelező jogi nyilatkozatok automatikusan kerülnek a dokumentumba – NE írd bele]
""",

        "elozetels_bizonyitas_szakerto": """
DOKUMENTUM: Előzetes bizonyítás – szakértő kirendelése (közjegyző előtti eljárás)

FELEK AZONOSÍTÁSA – TÉNYÁLLÁS ELSŐ BEKEZDÉSEKÉNT KÖTELEZŐ:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) kérelmező az előzetes bizonyítás elrendelése iránt fordul
[kerelmezett_nev] (lakóhelye/székhelye: [kerelmezett_cim]) kérelmezett ellen."

I. TÉNYÁLLÁS – kötelező bekezdések sorrendben:
1. Felek azonosítása (fenti formában)
2. Ügylet: jármű/termék adatai, vételár, dátum
3. Hiba felfedezése: időpont, tünetek
4. Szakvélemény ha van: kiállító, dátum, MINDEN mért érték szó szerint, javítási költség
5. Szavatossági igény és kérelmezett mulasztása
6. Miért elengedhetetlen a szakértői vizsgálat

II. JOGI ÉRVELÉS – két alfejezet:
"1. A kellékszavatossági igény megalapozottsága"
  -> Ptk. 6:157. § (1) – hibás teljesítés fogalma
  -> Ptk. 6:159. § (1) – kellékszavatossági jogok
  -> DÖNTŐ KÉRDÉS: fogyasztói vagy nem fogyasztói szerz.?
     Fogyasztói (Ptk. 8:1. § 3. pont) = csak magánszemély, nem üzleti/szakmai célra veszi
     Ha a QA-válaszokban "üzleti célra", "vállalkozás", "telephelyen" szerepel → NEM fogyasztói!
  -> HA fogyasztói: Ptk. 6:158. § (1) – vélelem (1 évig)
  -> HA NEM fogyasztói: kérelmezőnek kell bizonyítani → ezért különösen szükséges a szakértő
  -> TILOS: Ptk. 6:162. § (az a hiba közléséről szól, nem a vélelemről)
"2. Az előzetes bizonyítás szükségessége"
  -> Kjnp. 17. § (1) b) – jogi érdek: szakértői lelet nélkül a bizonyítás nehezített/lehetetlen
  -> TILOS: Pp.-re hivatkozni az előzetes bizonyítás jogalapjaként – a Kjnp. az egyedüli alap

III. KÉRELEM – sorszámozott pontok (CSAK érdemi kérések, kötelező nyilatkozatok nélkül):
1. Szakértő kirendelése, szakterület pontos megjelölésével (Kjnp. 17. § (1) b) alapján)
2. Vizsgálat elrendelése: helyszín, vizsgálandó tárgy, feltételek (pl. üzemanyag, sofőr)
3. Konkrét szakértői kérdések (min. 3): hiba oka, fennállt-e az átadáskor, javítási költség
4. Díjfelhívás kézbesítési kérelme
""",

        "kozjegyzo_kizarasa": """
DOKUMENTUM: Közjegyző kizárása iránti kérelem (Kjnp. 8. § alapján)
MEGSZÓLÍTÁS: "Kérem a Tisztelt Közjegyzőt, hogy..." – NE írj "Tisztelt Járásbíróság"-ot!
A kérelmet a KÖZJEGYZŐ RÉSZÉRE kell benyújtani (ő terjeszti fel a bírósághoz).

NYILATKOZÓ AZONOSÍTÁSA – TÉNYÁLLÁS ELSŐ BEKEZDÉSEKÉNT KÖTELEZŐ:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) kérelmező a [ugyszam] ügyszámon folyó eljárásban
kizárási kérelmet terjeszt elő [kozjegyzo_nev] közjegyző ellen."

I. TÉNYÁLLÁS:
1. Nyilatkozó azonosítása, az alapeljárás ügyszáma
2. A közjegyző neve, irodájának székhelye
3. A kizárási ok pontos leírása: mi az érdekeltség/kapcsolat, mikor keletkezett,
   mikor jutott a kérelmező tudomására
4. A kérelmező és a közjegyző közötti kapcsolat részletei

II. JOGI ÉRVELÉS:
-> Kjnp. 8. § – a kizárás anyagi jogi feltételei
-> Kjtv. 21. § (2) – a konkrét kizárási ok törvényi felsorolása (KÖTELEZŐ: (2) bekezdés, NEM (1)!)
-> A döntő szerv: törvényszék – TILOS: kamara elnöke, felügyeleti hatóság vagy bármi más
-> Alkalmazd: melyik konkrét kizárási ok áll fenn, miért teszi elfogulttá a közjegyzőt

III. KÉRELEM:
1. A közjegyző kizárásának megállapítása (Kjnp. 8. § alapján)
2. Az ügy áttétele másik közjegyzőhöz az eljárás folytatása végett
3. Az eljárás felfüggesztése a kizárási kérelemről szóló döntésig

MELLÉKLETEK (kötelező felsorolni a kérelem után):
F/1. Ügyszám igazolás / korábbi közjegyzői végzés
F/2. A kizárási okot igazoló okirat (pl. közvetítői eljárás iratai, mediációs ügyszám)
""",

        "elozetes_biz_ellenfel_akadaly": """
DOKUMENTUM: Előzetes bizonyítás – kérelmezett nyilatkozata (törvényes akadály)
EZ A KÉRELMEZETT SAJÁT NYILATKOZATA, nem a kérelmező kérelme.

NYILATKOZÓ AZONOSÍTÁSA – ELSŐ BEKEZDÉSKÉNT KÖTELEZŐ:
"[kerelmezett_nev] (születési adatok ha van, lakóhelye: [kerelmezett_cim]) kérelmezett
a [ugyszam] ügyszámon folyó előzetes bizonyítási eljárásban az alábbi nyilatkozatot teszi."

I. TÉNYÁLLÁS:
1. Nyilatkozó azonosítása, az eljárás ügyszáma, a kérelmező neve
2. A kérelmező kérelmének rövid ismertetése (mire irányul az előzetes bizonyítás)
3. A törvényes akadály pontos leírása: mi az akadály, mikor keletkezett,
   miért gátolja a bizonyítást

II. JOGI ÉRVELÉS:
-> Kjnp. 17. § (4) – törvényes akadályra vonatkozó rendelkezés
-> A Pp. előzetes bizonyításra vonatkozó rendelkezései alapján (§-szám nélkül)
-> Fejtsd ki konkrétan: miért teszi a törvényes akadály lehetetlenné a kért bizonyítást

III. NYILATKOZAT:
1. Az akadály fennállásának bejelentése Kjnp. 17. § (4) alapján
2. Az akadály konkrét megjelölése, bizonyítékok csatolása
3. Kérelem az eljárás felfüggesztésére vagy az akadály megvizsgálására
""",

        "elozetes_biz_ellenfel_beleegyezik": """
DOKUMENTUM: Előzetes bizonyítás – kérelmezett nyilatkozata (nincs akadály, beleegyezik)
EZ A KÉRELMEZETT SAJÁT NYILATKOZATA, nem a kérelmező kérelme.

NYILATKOZÓ AZONOSÍTÁSA – ELSŐ BEKEZDÉSKÉNT KÖTELEZŐ:
"[kerelmezett_nev] (születési adatok ha van, lakóhelye: [kerelmezett_cim]) kérelmezett
a [ugyszam] ügyszámon folyó előzetes bizonyítási eljárásban az alábbi nyilatkozatot teszi."

I. TÉNYÁLLÁS:
1. Nyilatkozó azonosítása, az eljárás ügyszáma
2. A kérelmező kérelmének rövid ismertetése
3. A kérelmezett álláspontja: megvizsgálta és megállapítja, nincs törvényes akadály

II. JOGI ÉRVELÉS:
-> Kjnp. 17. § (1) – előzetes bizonyítás feltételei teljesülnek
-> Kjnp. 17. § (4) – törvényes akadály hiányának megállapítása
-> Fejtsd ki: a kérelmezett miért látja megalapozottnak az eljárást

III. NYILATKOZAT:
1. Nincs törvényes akadálya az előzetes bizonyítás lefolytatásának (Kjnp. 17. § (4) alapján)
2. A kérelmezett beleegyezik az eljárás megindításába
3. Esetleges feltételek vagy fenntartások (ha nincsenek, ne találj ki)
""",

        "elozetes_biz_szakerto_jogi_erdek": """
DOKUMENTUM: Előzetes bizonyítás – szakértő kirendelése (jogi érdek alapján, ellenfél nélkül)

FELEK AZONOSÍTÁSA – TÉNYÁLLÁS ELSŐ BEKEZDÉSEKÉNT KÖTELEZŐ:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) kérelmező jogi érdek alapján előzetes bizonyítás
elrendelése iránt fordul a közjegyzőhöz."

I. TÉNYÁLLÁS:
1. Kérelmező azonosítása (fenti formában)
2. A bizonyítandó körülmény részletes leírása: mi, mikor, hogyan, milyen állapotban
3. Miért nem lehetséges rendes eljárásban – sürgősség vagy az állapot romlásának veszélye
4. A vizsgálandó jármű/ingatlan/tárgy összes adata szó szerint

II. JOGI ÉRVELÉS:
"1. A jogi érdek fennállása"
  -> Kjnp. 17. § (1) b) – jogi érdek alapján kezdeményezett előzetes bizonyítás
  -> A Pp. előzetes bizonyításra vonatkozó rendelkezései (§-szám nélkül)
  -> Konkrétan: mi a jogi érdek, milyen jog érvényesítéséhez szükséges
"2. A szakértői bizonyítás szükségessége"
  -> Miért csak szakértő alkalmas a kérdés megválaszolására
  -> A bizonyíték elvesztésének vagy romlásának kockázata ha nincs sürgős intézkedés

III. KÉRELEM – sorszámozott pontok (kötelező nyilatkozatok nélkül):
1. Szakértő kirendelése Kjnp. 17. § (1) b) alapján, szakterület megjelölésével
2. Vizsgálat feltételei: helyszín, vizsgálandó tárgy, hozzáférés biztosítása
3. Konkrét szakértői kérdések (min. 3 kérdés az ügy tényeiből)
4. Díjfelhívás kézbesítési kérelme
""",

        "elozetes_biz_szakerto_beadvany": """
DOKUMENTUM: Előzetes bizonyítás – szakértői bizonyítási indítvány (folyamatban lévő eljárásban)
Ez az irat egy MÁR FOLYAMATBAN LÉVŐ közjegyzői nemperes eljárásban benyújtott indítvány.

FELEK AZONOSÍTÁSA:
"[kerelmezo_nev] (születési adatok, lakóhely) kérelmező a [ugyszam] ügyszámon folyó
eljárásban szakértői bizonyítási indítványt terjeszt elő."

I. TÉNYÁLLÁS:
1. Az alapeljárás ügyszáma, az eljárás tárgya, eddigi menete
2. Felek azonosítása (kérelmező és kérelmezett adatai)
3. Miért szükséges a szakértői bizonyítás az eljárás jelen szakaszában
4. A vizsgálandó tárgy/jármű/ingatlan adatai szó szerint

II. JOGI ÉRVELÉS:
-> Kjnp. 17. § (1) – a közjegyző szakértőt rendelhet ki, ha az előzetes bizonyításhoz szükséges
-> Kjnp. 17. § (3) – a szakértő vizsgálatára, a felek értesítésére és a vizsgálat lefolytatására vonatkozó eljárási szabályok
-> Kjnp. 21. § – az előzetes bizonyítási eljárásban felmerült költségek viselése (kérelmező előlegezi)
-> TILOS: Pp.-re hivatkozni az előzetes bizonyítás jogalapjaként – a Kjnp. az egyedüli alap
-> Miért nem dönthető el a vitás kérdés szakértő nélkül, a szakértői kérdés relevanciája
-> Alkalmazd a konkrét tényekre: "Mivel [tény], ezért Kjnp. 17. § (1) alapján szakértő kirendelése szükséges"

III. KÉRELEM – sorszámozott pontok (kötelező nyilatkozatok nélkül):
1. Szakértő kirendelése, szakterület pontos megjelölése
2. Vizsgálati feltételek, helyszín, tárgy, hozzáférés biztosítása
3. Konkrét szakértői kérdések (min. 3) – KIZÁRÓLAG a tényállásban rögzített tényekre vonatkoznak!
   NE találj ki mért értéket (olajfogyás, szennyeződés stb.), ha a bemenetben nem szerepel.
4. Díjfelhívás kézbesítési kérelme
""",

        "tanu_vallomas_megtagadas": """
DOKUMENTUM: Tanúvallomás megtagadása – tanú nyilatkozata ügyvédi titoktartásra hivatkozva
EZ A TANÚ SAJÁT NYILATKOZATA (harmadik személyű stílus, de a tanú nevében).

KRITIKUS JOGI KÜLÖNBSÉGTÉTEL – NEM TÉVESZTHETŐ ÖSSZE:
-> Pp. 292. § (1) a) = TANÚZÁSI AKADÁLY (ügyvédi titok): ABSZOLÚT, MÉRLEGELHETETLEN TILALOM
  Az ügyvéd nem hallgatható ki az ügyvédi titokkörbe tartozó kérdésekről.
  Ez törvényes TILALOM (nem "megtagadási jog") – az ügyvéd köteles megtagadni a vallomást!
-> Pp. 293. § = MÉRLEGELHETŐ megtagadási jog (pl. hozzátartozói érdek) – EZ NEM AZ ESET
HIVATKOZANDÓ: Pp. 292. § (1) a) – TILOS: Pp. 293. §

NYILATKOZÓ AZONOSÍTÁSA – ELSŐ BEKEZDÉSKÉNT KÖTELEZŐ:
"[tanu_nev] (ügyvéd, lakcím: [tanu_cim ha van]) tanú a [ugyszam] ügyszámon
folyó eljárásban az alábbi nyilatkozatot teszi."

I. TÉNYÁLLÁS:
1. A tanú azonosítása: neve, ügyvédi minősége, kamarai szám ha van, lakcím
2. Az alapeljárás ügyszáma, mire vonatkozna a tanúmeghallgatás
3. Az ügyvédi jogviszony: mikor keletkezett, kivel, mire terjedt ki
4. Miért esnek az érintett kérdések az ügyvédi titoktartás alá
5. Felmentés hiánya: az ügyfél nem adott felmentést / a kérés eredménytelen

II. JOGI ÉRVELÉS:
"1. Az ügyvédi titoktartás mint tanúzási akadály"
  -> Pp. 292. § (1) a) – ügyvédi titok mint abszolút tanúzási tilalom (NEM Pp. 293. §!)
  -> Üttv. 9. § – ügyvédi titoktartási kötelezettség terjedelme és tartalma
  -> Üttv. 10. § – a titoktartás alóli felmentés szabályai és annak hiánya
  -> Kjnp. 1. § (1) – a Pp. mögöttes alkalmazása közjegyzői eljárásban
"2. Felmentés hiánya és következménye"
  -> Az ügyfél nem adott felmentést / a felmentés kérése eredménytelen maradt
  -> Titoktartás alól felmentés hiányában a tanú KÖTELES megtagadni a vallomást

III. NYILATKOZAT:
1. A tanúvallomástétel törvényes akadályának bejelentése (Pp. 292. § (1) a) alapján)
2. Ügyvédi titoktartási kötelezettség fennállásának igazolása (mellékletek megjelölése)
3. Kérelem a vallomástételi kötelezettség alóli mentesítés megállapítására
""",

        "elozetes_biz_tanu_inditvany": """
DOKUMENTUM: Előzetes bizonyítás – tanúbizonyítási indítvány (folyamatban lévő eljárásban)
Ez az irat egy MÁR FOLYAMATBAN LÉVŐ közjegyzői nemperes eljárásban benyújtott indítvány.

FELEK AZONOSÍTÁSA:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) kérelmező a [ugyszam] ügyszámon folyó eljárásban
tanúbizonyítási indítványt terjeszt elő."

I. TÉNYÁLLÁS:
1. Az alapeljárás ügyszáma, az eljárás tárgya
2. A meghallgatandó tanú neve, lakcíme, miért releváns a vallomása
3. Miért szükséges most a meghallgatás: sürgősség indoka (pl. egészségi állapot romlása)
4. Ha egészségi ok: diagnózis + BNO kód, stádium, prognózis

II. JOGI ÉRVELÉS:
-> Kjnp. 17. § (1) b) – előzetes bizonyítás jogi érdek alapján
-> A Pp. előzetes bizonyításra vonatkozó rendelkezései (§-szám nélkül)
-> Miért nem hallgatható meg a tanú a rendes eljárás keretei között (veszélyhelyzet)

III. KÉRELEM – sorszámozott pontok (kötelező nyilatkozatok nélkül):
1. A tanú megidézése és meghallgatása (Kjnp. 17. § (1) b) alapján),
   a tanú teljes neve és lakcíme megjelölésével
2. Konkrét kérdések a tanúhoz (min. 4 kérdés az ügy tényeiből)
3. Tanúvallomás hiteles rögzítése
4. Díjfelhívás kézbesítési kérelme
""",

        "elozetes_biz_okirat_inditvany": """
DOKUMENTUM: Előzetes bizonyítás – okirati bizonyítási indítvány (folyamatban lévő eljárásban)
Ez az irat egy MÁR FOLYAMATBAN LÉVŐ közjegyzői nemperes eljárásban benyújtott indítvány.

FELEK AZONOSÍTÁSA:
"[kerelmezo_nev] (születési adatok, lakóhely) kérelmező a [ugyszam] ügyszámon folyó
eljárásban okirati bizonyítási indítványt terjeszt elő."

I. TÉNYÁLLÁS:
1. Az alapeljárás ügyszáma, az eljárás tárgya
2. A csatolandó okirat(ok) pontos megjelölése:
   - Az okirat neve/típusa (szerződés, szervizjegy, szakvélemény, határozat stb.)
   - Kelte, kiállítója, iktatószáma ha van
   - Az okirat kinek a birtokában van
3. Mit bizonyít az okirat: konkrét összefüggés az eljárás tárgyával
4. Az okirat hitelessége (eredeti, hitelesített másolat)

II. JOGI ÉRVELÉS:
-> Pp. 267. § – az okirat bizonyító ereje (közokirat ill. teljes bizonyítóerejű magánokirat)
-> Pp. 275. § – az okirat bemutatásának és csatolásának szabályai
-> Kjnp. 1. § (1) – a Pp. mögöttes alkalmazása közjegyzői eljárásban
-> Konkrétan: hogyan támasztja alá az okirat a kérelmező jogi igényét

III. KÉRELEM – sorszámozott pontok (kötelező nyilatkozatok nélkül):
1. Az okirat(ok) csatolásának tudomásul vétele és az iratokhoz csatolása
   (Pp. 267. § és 275. § alapján)
2. Ha az okirat valódisága vitás: a valódiság megvizsgálásának kérése
3. Az okirat megőrzése az eljárás lezárultáig
4. Díjfelhívás kézbesítési kérelme
""",
    }

    @staticmethod
    def _format_parties(form_data: dict) -> str:
        """Felek adatait előre formázza a prompthoz, hogy az LLM biztosan szerepeltesse."""
        parts = []
        for prefix, role in [("kerelmezo", "Kérelmező"), ("kerelmezett", "Kérelmezett"), ("tanu", "Tanú")]:
            nev = form_data.get(f"{prefix}_nev", "").strip()
            if not nev:
                continue
            line = f"{role}: {nev}"
            details = []
            if szul := form_data.get(f"{prefix}_szuletes", "").strip():
                details.append(f"szül.: {szul}")
            if anya := form_data.get(f"{prefix}_anya", "").strip():
                details.append(f"anyja: {anya}")
            if cim := form_data.get(f"{prefix}_cim", "").strip():
                details.append(f"lakcím/székhely: {cim}")
            if details:
                line += f" ({', '.join(details)})"
            parts.append(line)
        return "\n".join(parts) if parts else ""

    def generate_document(
        self,
        form_data: dict,
        qa: dict,
        extra: str,
        template_type: str,
        example_text: str,
        questions: list,
    ) -> str:
        questions_with_answers = [
            f"K: {q['question']}\nV: {qa.get(q['id'], '')}"
            for q in questions
            if qa.get(q["id"], "")
        ]
        qa_text = "\n\n".join(questions_with_answers)
        parties_text = self._format_parties(form_data)
        type_context = self._TYPE_LEGAL_CONTEXT.get(template_type, "")

        prompt = f"""Te egy tapasztalt ügyvéd vagy, aki ügyféled megbízásából közjegyző részére szövegez.
Feladatod: az alábbi adatok alapján tárgyilagos, harmadik személyű jogi dokumentumot írni HTML formátumban.

FELEK ADATAI:
{parties_text}

KITÖLTÖTT ADATOK:
{json.dumps(form_data, ensure_ascii=False, indent=2)}
{f"KÉRDÉSEK ÉS VÁLASZOK:{chr(10)}{qa_text}{chr(10)}" if qa_text else ""}
{f"ÜGYHÁTTÉR / EXTRA KONTEXTUS:{chr(10)}{extra[:1500]}{chr(10)}" if extra.strip() else ""}
{f"STÍLUS REFERENCIA (példadokumentum):{chr(10)}{example_text[:2500]}{chr(10)}" if example_text else ""}
{type_context}
ÁLTALÁNOS SZABÁLYOK:
1. Személyrag: VÉGIG harmadik személy – "a kérelmező" (TILOS: "kötöttem", "küldtem", "vásároltam")
   Kivétel a kérelem részben: "Kérem a Tisztelt Közjegyzőt, hogy..."
2. Fejezetcímeket NE ismételd – a sablon tartalmazza az "I. TÉNYÁLLÁS", "II. JOGI ÉRVELÉS",
   "III. KÉRELEM" fejezetcímeket. Ha te is beírod, kétszer szerepel – ez súlyos hiba.
3. Számformázás: szóközös ezres tagolás (410 000 Ft), gondolatjel tartományoknál (410 000–530 000 Ft)
4. Csak a bemenetben szereplő tényeket használd – ne találj ki adatot, ne következtess
5. A kötelező jogi nyilatkozatok (Kjnp. 4. §, 12. §, párhuzamos eljárás kizárása) és az
   aláírásblokk automatikusan kerülnek a dokumentumba – NE szerepeljenek a generált szövegben.
   NE írj aláírást, dátumot, "Kelt:", "Tisztelettel:" záróformát – ezeket a rendszer adja hozzá.
6. Törvény rövidítések: Kjnp. = "a közjegyzői nemperes eljárásokról szóló 2008. évi XLV. törvény".
   NE hivatkozz "1991. évi XLI. törvény"-re Kjnp.-ként – az a Kjtv. (közjegyzőkről szóló tv.)
7. JOGI ÉRVELÉS STÍLUSA: NE idézd szó szerint a jogszabályt.
   Minden §-t alkalmazz a konkrét tényállásra: "Mivel [tény], ezért [§] alapján [következmény]."
   Rossz: "A Ptk. 6:157. § szerint hibásan teljesít, aki..."
   Jó: "A kérelmezett hibásan teljesített, mert az átadáskor fennálló fékrendszer-hiba nem felelt meg a Ptk. 6:157. § szerinti minőségi követelményeknek."

HTML STRUKTÚRA – pontosan ezek az id-k kellenek, más nem működik:
<div id="tenyallas">...</div>
<div id="jogi_ervel">...</div>
<div id="kerelem">...</div>
Mellékletek: <p><strong>Mellékletek:</strong></p><ol><li>F/1. ...</li></ol> – a kerelem div UTÁN

Válaszolj CSAK a HTML tartalommal, markdown vagy kódblokk nélkül."""

        response = self._generate(prompt)
        content = response.text.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("html"):
                content = content[4:]
            content = content.rsplit("```", 1)[0]
        content = content.strip()
        # Ha az LLM teljes HTML dokumentumot generált, csak a body tartalmát tartjuk meg
        import re as _re
        body_match = _re.search(r'<body[^>]*>(.*?)</body>', content, _re.DOTALL | _re.IGNORECASE)
        if body_match:
            content = body_match.group(1).strip()
        else:
            content = _re.sub(r'^<!DOCTYPE[^>]*>', '', content, flags=_re.IGNORECASE).strip()
            content = _re.sub(r'^<html[^>]*>', '', content, flags=_re.IGNORECASE).strip()
            content = _re.sub(r'</html>\s*$', '', content, flags=_re.IGNORECASE).strip()
        return content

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

        response = self._generate_fast(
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

        response = self._generate(prompt)
        content = response.text.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("html"):
                content = content[4:]
            content = content.rsplit("```", 1)[0]
        return content.strip()


def get_llm_service() -> LLMService:
    return GeminiService()
