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
    def analyze_case(self, form_data: dict, qa: dict, extra: str, example_text: str, case_summary: str = "") -> str:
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
        self._configure_current_key()

    def _configure_current_key(self) -> None:
        genai.configure(api_key=self._api_keys[self._key_index])
        self._model = genai.GenerativeModel(self._model_name)
        logger.info(f"Aktív Gemini API kulcs: index {self._key_index + 1}/{len(self._api_keys)}")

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

        response = self._generate(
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

    # Sablon-típusonkénti jogszabályi keret és kötelező struktúra.
    # Csak az itt felsorolt hivatkozásokat szabad a generált dokumentumban használni.
    _TYPE_LEGAL_CONTEXT: dict[str, str] = {
        "elozetels_bizonyitas_tanu": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Előzetes bizonyítás iránti kérelem – tanúmeghallgatás
ELJÁRÁS: Közjegyző előtti nemperes eljárás (Kjnp.)
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS – ABSZOLÚT SZABÁLY ══╗
Ez az irat KÖZJEGYZŐ ELŐTTI NEMPERES ELJÁRÁS.
✗ SZIGORÚAN TILOS: "Tisztelt Bíróság" – ez bírósági per megszólítása, nem ide való
✓ KÖTELEZŐ a Kérelem részben: "Kérem a Tisztelt Közjegyzőt, hogy..."
╚════════════════════════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA, ETTŐL NEM LEHET ELTÉRNI ══╗

Az alábbi hivatkozások szerepelhetnek a dokumentumban – más NEM:

  KÖZJEGYZŐI ELJÁRÁS (kötelező hivatkozni):
  (1) 2008. évi XLV. törvény az egyes közjegyzői nemperes eljárásokról (Kjnp.)
      17. § (1) bekezdés b) pont – előzetes bizonyítás jogi érdek alapján
  (2) Kjnp. 9. § (1) bekezdés – eljárási szabály
  (3) Kjnp. 4. § (1) bekezdés – illetékesség (kötelező a Kérelem részben)
  (4) Kjnp. 12. § (2) bekezdés – jogi képviselet nem kötelező (kötelező a Kérelem részben)

  POLGÁRI PERRENDTARTÁS:
  (5) 2016. évi CXXX. törvény (Pp.) – előzetes bizonyításra vonatkozó rendelkezések
      Ha §-számot adsz meg, csak Pp. 278–282. §-t használj.
      Ha bizonytalan vagy a pontos §-ban, használd: "a Pp. előzetes bizonyításra
      vonatkozó rendelkezései alapján" – §-szám nélkül.
      ✗ SZIGORÚAN TILOS: Pp. 207. § – ez NEM LÉTEZIK a 2016-os Pp.-ben

  KELLÉKSZAVATOSSÁG (mindhárom hivatkozandó):
  (6) 2013. évi V. törvény (Ptk.) 6:157. § (1) bekezdés – hibás teljesítés fogalma
  (7) Ptk. 6:159. § (1) bekezdés – kellékszavatossági jogok (árcsökkentés, csere, javítás)
  (8) Ptk. 6:158. § (1) bekezdés – 6 hónapos vélelem a hiba teljesítéskori fennállásáról
      (fogyasztói szerz.-nél 1 év – 373/2021. Korm. r.)
      ✗ TILOS: Ptk. 6:162. § – az a hiba közléséről szól, NEM a vélelemről!

KEMÉNY TILTÁSOK:
  ✗ Ptk. 3. könyv BÁRMELY §-a (pl. 3:23. §) – az jogi személyekről szól, nem ide való
  ✗ Bármely más §-szám, amelyről nem vagy biztos
  ✗ Szó szerinti jogszabályszöveg idézése – TILOS, csak parafrazálj és alkalmazd a tényállásra
  ✗ "Pp. 207. §" – nem létező hivatkozás, soha ne használd

╚════════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  A sablon már tartalmazza az "I. TÉNYÁLLÁS" fejlécet.
  TE CSAK A TARTALOM SZÖVEGÉT ÍROD – EGYBŐL AZ ELSŐ MONDATTAL KEZDJ.
  ✗ Tilos így kezdeni: "Tényállás", "I. Tényállás", "I.", "Az alábbiakban..."
  ✓ Helyes kezdés: "A kérelmező [dátum]-án..." vagy "[dátum]-én a kérelmező..."

  Kötelező elemek ebben a sorrendben, bekezdésenként:
  1. bekezdés – Az adásvétel: felek neve, jármű pontos adatai (márka, típus,
     rendszám, alvázszám ha van, km-óra állás ha van), vételár, dátum, helyszín,
     tanú neve és jelenléte a szerződéskötésnél
  2. bekezdés – A hiba felfedezése: mikor (hány nappal az átadás után),
     pontos tünetek
  3. bekezdés – Szakvélemény: kiállító neve, dátum, iktatószám/sorszám ha van,
     MINDEN konkrét mért érték (mm, bar stb.) verbatim, javítási költség sáv,
     megállapítás hogy a hiba az átadás előtt fennállt
  4. bekezdés – Szavatossági igény: felszólítólevél dátuma, iktatószáma ha van,
     pontosan követelt összeg vagy intézkedés, kérelmezett mulasztásának ténye
  5. bekezdés – Tanú egészségi állapota: diagnózis pontos neve ÉS BNO kódja
     (pl. G20 – Parkinson-kór), stádium ha ismert (pl. H-Y II–III.),
     orvosi igazolás kiállítójának neve és intézménye ha ismert,
     igazolás dátuma, prognózis konkrét időtávja

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  A sablon már tartalmazza a "II. JOGI ÉRVELÉS" fejlécet.
  TE CSAK A TARTALOM SZÖVEGÉT ÍROD – EGYBŐL AZ ELSŐ MONDATTAL KEZDJ.
  ✗ Tilos így kezdeni: "Jogi érvelés", "II. Jogi érvelés", "II.", "A.", "B." stb.

  Kötelező két sorszámozott alfejezet:
  "1. A kellékszavatossági igény megalapozottsága"
    → Ptk. 6:157. §, 6:159. § és 6:158. § alkalmazása a konkrét tényállásra,
      hivatkozva a szakvélemény megállapítására – PARAFRAZÁLVA, NEM IDÉZVE
      (6:158. § = vélelem; 6:162. § = hiba közlése – ezt SOHA ne hivatkozd a vélelemnél!)
  "2. Az előzetes bizonyítás szükségessége – bizonyítási veszélyhelyzet"
    → Kjnp. 17. § (1) b) alkalmazása a tanú konkrét orvosi adataira
      (BNO kód, stádium ha van, prognózis időtávja)
    → A Pp. előzetes bizonyításra vonatkozó rendelkezéseire általánosan hivatkozz

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  A sablon már tartalmazza a "III. KÉRELEM" fejlécet.
  TE CSAK A TARTALOM SZÖVEGÉT ÍROD – EGYBŐL AZ ELSŐ MONDATTAL KEZDJ.
  ✗ Tilos így kezdeni: "Kérelem", "III. Kérelem", "III.", stb.

  Kötelező sorszámozott pontok:
  1. Előzetes bizonyítás elrendelése és a tanú megidézése (Kjnp. 17. § (1) b)
     alapján), a tanú teljes neve és lakcíme megjelölésével
  2. A tanúhoz felteendő KONKRÉT kérdések – legalább:
     a) Milyen körülmények között volt jelen az adásvételi szerződés megkötésénél?
     b) Az eladó tett-e nyilatkozatot a jármű műszaki állapotáról, ismert hibáiról?
     c) Tapasztalt-e rendellenességet a jármű állapotával kapcsolatban?
     d) Milyen tudomása volt a jármű esetleges hibáiról a szerződés aláírásakor?
  3. A tanúvallomás hiteles rögzítésére vonatkozó kérés
  4. A közjegyző díjával és eljárási költségeivel kapcsolatos felhívás kézbesítési kérelme

  KÖTELEZŐ a kérelem szövege UTÁN (de még a div-en belül), sorszámozott pontokként:
  5. "A közjegyző illetékességét a Kjnp. 4. § (1) bekezdése alapján a kérelmező
     lakóhelyére alapítom."
  6. "Kérelmemet jogi képviselő nélkül terjesztem elő, mert a Kjnp. 12. § (2)
     bekezdése szerint az eljárásban a jogi képviselet nem kötelező."
  7. "Kijelentem, hogy jelen eljárás tárgyában bírósághoz keresetlevelet nem
     nyújtottam be, más közjegyző előtt kérelmet nem terjesztettem elő; jelen
     eljárás tárgyában bíróság vagy más közjegyző előtt eljárás nincs folyamatban."

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  ✗ TILOS: "IV. Mellékletek:" – nem negyedik fejezet, nem kap sorszámot
  ✓ Helyes formátum:
    <p><strong>Mellékletek:</strong></p>
    <ol>
      <li>F/1. [irat neve]</li>
      <li>F/2. [irat neve]</li>
    </ol>
  Minden hivatkozott irat szerepeljen (adásvételi szerz., szakvélemény,
  orvosi igazolás, felszólítólevél – ha a szövegben hivatkozol rá).

╚════════════════════════════════════════════════════════╝
""",

        # ── 2. Előzetes bizonyítás – szakértő kirendelése ──────────────────────
        "elozetels_bizonyitas_szakerto": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Előzetes bizonyítás iránti kérelem – szakértő kirendelése
ELJÁRÁS: Közjegyző előtti nemperes eljárás (Kjnp.)
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS – ABSZOLÚT SZABÁLY ══╗
Ez az irat KÖZJEGYZŐ ELŐTTI NEMPERES ELJÁRÁS.
✗ SZIGORÚAN TILOS: "Tisztelt Bíróság"
✓ KÖTELEZŐ a Kérelem részben: "Kérem a Tisztelt Közjegyzőt, hogy..."
╚════════════════════════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI ELJÁRÁS (kötelező hivatkozni):
  (1) 2008. évi XLV. törvény (Kjnp.) 17. § (1) bekezdés b) pont – előzetes bizonyítás jogi érdek alapján
  (2) Kjnp. 17. § (3) bekezdés – szakértő kirendelésére vonatkozó különös szabályok
  (3) Kjnp. 21. § – szakértő díjazása és kirendelésének részletszabályai
  (4) Kjnp. 4. § (1) bekezdés – illetékesség (KÖTELEZŐ a Kérelem részben)
  (5) Kjnp. 9. § (1) bekezdés – eljárási alapszabály
  (6) Kjnp. 12. § (2) bekezdés – jogi képviselet nem kötelező (KÖTELEZŐ a Kérelem részben)

POLGÁRI PERRENDTARTÁS:
  (7) 2016. évi CXXX. törvény (Pp.) 278–282. § – előzetes bizonyítás általánosan
      ✗ TILOS: Pp. 207. § – NEM LÉTEZIK a 2016-os Pp.-ben

KELLÉKSZAVATOSSÁG (ha a hiba gépjármű/termék kellékhibájára épül):
  (8) 2013. évi V. törvény (Ptk.) 6:157. § (1) – hibás teljesítés
  (9) Ptk. 6:159. § (1) – kellékszavatossági igények (csere, javítás, árcsökkentés)
  (10) Ptk. 6:158. § (1) – hat hónapos vélelem a hiba teljesítéskori fennállásáról
       (fogyasztói szerződésnél 1 év – 373/2021. Korm. r.)

⚠️ FOGYASZTÓI VÉLELEM ALKALMAZHATÓSÁGA – KÖTELEZŐ ELLENŐRZÉS:
  A Ptk. 6:158. §-ának vélelme CSAK fogyasztói szerződésre alkalmazható.
  Fogyasztó: természetes személy, aki szakmai/üzleti tevékenységén KÍVÜL köt szerződést
  (Ptk. 8:1. § (1) 3. pont).
  HA a kérelmező üzleti/vállalkozási célra vásárolt (pl. futárszolgálat, bérbeadás,
  viszonteladás, cégautó): NEM fogyasztó → a vélelem NEM alkalmazható →
  a kérelmezőnek kell bizonyítani, hogy a hiba az átadáskor fennállt.
  Ebben az esetben a szakértői vizsgálat még fontosabb (önálló jogi érdek alapja).

KEMÉNY TILTÁSOK:
  ✗ Ptk. 3. könyv bármely §-a
  ✗ Ptk. 6:162. § – a hiba közléséről szól, NEM a vélelemről
  ✗ Bármely §-szám, amelyről bizonytalan vagy – inkább hagyd el
  ✗ Szó szerinti jogszabályidézés – TILOS, csak parafrazálj

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként add meg a felek azonosítását:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) – a továbbiakban: kérelmező – az előzetes bizonyítás
elrendelése iránt fordul a Tisztelt Közjegyzőhöz [kerelmezett_nev]
(székhelye/lakóhelye: [kerelmezett_cim]) – a továbbiakban: kérelmezett – ellen."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  TE CSAK A TARTALOM SZÖVEGÉT ÍROD – FEJEZETCÍMET NEM ISMÉTELSZ.
  Kötelező bekezdések sorrendben:
  1. Felek azonosítása (ld. fent)
  2. Az ügylet: jármű/termék adatai (márka, típus, rendszám, alvázszám),
     vételár, szerződés dátuma, átadás helyszíne
  3. A hiba: mikor fedezték fel (hány nappal az átadás után), pontos tünetek
  4. Szakvélemény (ha van): kiállító, dátum, iktatószám, MINDEN mért érték
     verbatim (mm, bar, l/1000km stb.), javítási költség sáv, megállapítás
     a hiba átadás előtti fennállásáról
  5. Szavatossági igény: felszólítólevél dátuma, követelt összeg/intézkedés,
     kérelmezett mulasztásának ténye
  6. A szakértői vizsgálat indoka: miért elengedhetetlen a jogi érdek védelméhez

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  TE CSAK A TARTALOM SZÖVEGÉT ÍROD – FEJEZETCÍMET NEM ISMÉTELSZ.
  Kötelező két sorszámozott alfejezet:
  "1. A kellékszavatossági igény megalapozottsága"
    → Ptk. 6:157. §, 6:159. § és 6:158. § alkalmazása a tényállásra (PARAFRAZÁLVA)
  "2. A szakértői bizonyítás szükségessége – jogi érdek fennállása"
    → Kjnp. 17. § (1) b) és 17. § (3): miért szükséges közjegyző előtt rögzíteni
    → A peren kívüli szakértői megállapítás miért nélkülözhetetlen a jogvita
      rendezéséhez, és miért nem halasztható el

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  TE CSAK A TARTALOM SZÖVEGÉT ÍROD – FEJEZETCÍMET NEM ISMÉTELSZ.
  Kötelező sorszámozott pontok:
  1. Igazságügyi [szakterületű] szakértő kirendelése a Kjnp. 17. § (3) és 21. §
     alapján, a vizsgálat tárgyának és helyszínének megjelölésével
  2. A szakértőhöz intézett KONKRÉT kérdések – legalább 4 pontban:
     a) A hiba az átadás előtt fennállt-e?
     b) A hiba normális használatból eredhet-e?
     c) Mekkora a javítás becsült költsége?
     d) Mekkora az esetleges értékcsökkenés?
  3. A vizsgálat tárgyának és helyszínének pontos megjelölése
  4. Kjnp. 4. § (1) alapján: illetékességi nyilatkozat (kérelmező lakóhelye)
  5. Kjnp. 12. § (2) alapján: jogi képviselet nyilatkozat
  6. Párhuzamos eljárás kizárása (per nincs folyamatban, más közjegyző előtt
     kérelem nincs)

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  <p><strong>Mellékletek:</strong></p><ol><li>F/1. ...</li>...</ol>
  Minden hivatkozott irat szerepeljen.

╚════════════════════════════════════════════════════════╝
""",

        # ── 3. Közjegyző kizárása ───────────────────────────────────────────────
        "kozjegyzo_kizarasa": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Közjegyző kizárása iránti kérelem
ELJÁRÁS: Közjegyző előtti nemperes eljárás (Kjnp.) – kizárási indítvány
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
Ez az irat az ELJÁRÓ KÖZJEGYZŐ RÉSZÉRE szól (aki dönt, vagy felterjeszti
a Magyar Országos Közjegyzői Kamara területi elnökéhez).
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI KIZÁRÁS:
  (1) 1991. évi XLI. törvény a közjegyzőkről (Kjtv.) 21. § (2) bekezdés –
      mediátorként (közvetítőként) való korábbi részvétel mint kizárási ok
      ✗ TILOS: Kjtv. 21. § (1) d) pont – az bírókra/hatósági személyekre vonatkozik
  (2) Kjtv. 22. § – kizárás eljárása: az indítványt az eljáró közjegyzőhöz
      kell benyújtani; ha nem zárja ki magát, az iratokat a törvényszékhez
      terjeszti fel
  (3) 2008. évi XLV. törvény (Kjnp.) 8. § (2) bekezdés – a kizárás tárgyában
      a törvényszék dönt (NEM a kamara elnöke!)

POLGÁRI PERRENDTARTÁS (háttérjogszabályként):
  (4) 2016. évi CXXX. törvény (Pp.) 13. § – kizárási okok általánosan
      (csak ha a Kjtv. nem tartalmaz elegendő alapot)

KEMÉNY TILTÁSOK:
  ✗ Ne hivatkozz Pp. 207. §-ra
  ✗ Ne hivatkozz Ptk.-ra (nem magánjogi vita, hanem eljárási kizárás)
  ✗ "kamara elnöke" – a kizárásról a törvényszék dönt, nem a kamara!
  ✗ Szó szerinti jogszabályidézés TILOS – parafrazálj

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) – a továbbiakban: kérelmező – a [ugyszam] ügyszámon
folyó eljárásban kéri [kizarando_kozjegyzo] közjegyző kizárását."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Felek azonosítása + ügyszám megjelölése
  2. Az alapeljárás tárgya (miről szól a nemperes eljárás)
  3. A kizárási ok tényei: mikor, milyen minőségben vett részt a közjegyző
     (pl. mediátor, tanú, képviselő) az üggyel összefüggő korábbi eljárásban
  4. A kizárási ok felmerülésének időpontja és hogyan jutott a kérelmező
     tudomására

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező két sorszámozott alfejezet:
  "1. A kizárási ok fennállása"
    → Kjtv. 21. § (2) bekezdése alapján: mediátorként (közvetítőként) való
      korábbi részvétel kizárási ok (NEM a (1) bekezdés d) pontja!)
      ✗ TILOS: Kjtv. 21. § (1) d) pont – az bíróra/hatósági személyre vonatkozik!
    → A közjegyző korábbi mediátori szerepének és az ügy azonosságának kifejtése
    → Kjnp. 8. §: miért alkalmazandó a kizárási szabály nemperes eljárásban
  "2. A kizárási eljárás szabályai"
    → Kjtv. 22. §: az indítvány benyújtásának módja, a közjegyző kötelezettsége
    → Kjnp. 8. § (2): ha a közjegyző nem zárja ki magát, az iratokat a
      törvényszékhez terjeszti fel – a kizárásról a TÖRVÉNYSZÉK dönt

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. [kizarando_kozjegyzo] közjegyző kizárásának elrendelése a Kjtv. 21. § (2)
     bekezdése alapján (mediátori részvétel mint kizárási ok)
  2. Az eljárás felfüggesztése a kizárási kérdés jogerős elbírálásáig
  3. Ha a közjegyző nem zárja ki magát: az iratok felterjesztése a törvényszékhez
     (Kjnp. 8. § (2) és Kjtv. 22. § alapján)
  4. Soron kívüli elbírálás kérése (ha határnap közeleg)
  5. Kjnp. 4. § (1) alapján: illetékességi nyilatkozat (KÖTELEZŐ!)
  6. Kjnp. 12. § (2) alapján: jogi képviselet nyilatkozat (KÖTELEZŐ!)

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Minden, a kizárási okot alátámasztó irat (pl. mediációs eljárás dokumentumai).

╚════════════════════════════════════════════════════════╝
""",

        # ── 4. Ellenfél nyilatkozata – törvényes akadály ───────────────────────
        "elozetes_biz_ellenfel_akadaly": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Ellenfél nyilatkozata – törvényes akadály fennállása
ELJÁRÁS: Közjegyző előtti előzetes bizonyítási eljárás (Kjnp.)
          EZ A KÉRELMEZETT nyilatkozata, nem a kérelmezőé!
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
Ez az irat a KÉRELMEZETT (vagy képviselője) által az eljáró közjegyző részére
benyújtott nyilatkozat, amellyel a kérelem elutasítását kéri.
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

TÖRVÉNYES AKADÁLY:
  (1) 2008. évi XLV. törvény (Kjnp.) 17. § (4) bekezdés – az előzetes bizonyítás
      nem rendelhető el, ha az ügyben bírósági per már folyamatban van (perfüggőség)
      ✗ TILOS: Kjnp. 17. § (2) – az más akadályokról szól, NEM a perfüggőségről!
  (2) 2016. évi CXXX. törvény (Pp.) 337. § (2) bekezdés – perfüggőség mint
      akadály az előzetes bizonyítással szemben
  (3) Kjnp. 9. § (1) bekezdés – eljárási szabályok

KEMÉNY TILTÁSOK:
  ✗ Ne hivatkozz Pp. 207. §-ra
  ✗ Kjnp. 17. § (2) – NEM ez a perfüggőség alapja, hanem a (4) bekezdés
  ✗ Ptk. kellékszavatossági szabályokra ne hivatkozz (ez nem az érdem kérdése)
  ✗ Szó szerinti jogszabályidézés TILOS

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezett_nev] (székhelye/lakóhelye: [kerelmezett_cim]) – a továbbiakban:
kérelmezett – a [ugyszam] ügyszámon folyó előzetes bizonyítási eljárásban
az alábbi nyilatkozatot teszi [kerelmezo_nev] – a továbbiakban: kérelmező –
kérelmével összefüggésben."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Felek azonosítása + ügyszám
  2. A kérelmező mit kért (röviden: mire irányul az előzetes bizonyítás)
  3. A törvényes akadály tényei: mikor nyújtottak be keresetlevelet,
     melyik bírósághoz, mi a per ügyszáma, mi a per tárgya,
     és hogy a per tárgya megegyezik az előzetes bizonyítás tárgyával

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező sorszámozott alfejezet:
  "1. A törvényes akadály fennállása"
    → Kjnp. 17. § (4): az előzetes bizonyítás nem rendelhető el, ha ugyanabban
      az ügyben bírósági per már folyamatban van (perfüggőség)
    → Pp. 337. § (2): a perfüggőség kizárja az előzetes bizonyítást
    → A per és az előzetes bizonyítás tárgyának azonossága (konkrét érvek)

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. Az előzetes bizonyítás iránti kérelem elutasítása törvényes akadály
     fennállása miatt (Kjnp. 17. § (4) és Pp. 337. § (2) alapján)
  2. A folyamatban lévő per adatainak közlése: bíróság neve, ügyszám, pertárgy
  3. Az eljárás megszüntetése, illetve a kérelem visszautasítása iránti kérés

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  A per folyamatban létét igazoló dokumentum (pl. bírósági értesítés, idézés).

╚════════════════════════════════════════════════════════╝
""",

        # ── 5. Ellenfél nyilatkozata – nincs akadály, beleegyezik ──────────────
        "elozetes_biz_ellenfel_beleegyezik": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Ellenfél nyilatkozata – nincs törvényes akadály, beleegyezik
ELJÁRÁS: Közjegyző előtti előzetes bizonyítási eljárás (Kjnp.)
          EZ A KÉRELMEZETT nyilatkozata, nem a kérelmezőé!
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

  (1) 2008. évi XLV. törvény (Kjnp.) 9. § (1) bekezdés – eljárási szabályok
  (2) 2016. évi CXXX. törvény (Pp.) 337. § – előzetes bizonyítás szabályai
  (3) Kjnp. 17. § (1) bekezdés b) pont – az előzetes bizonyítás elrendelésének jogalapja
      (a kérelmező erre hivatkozott; nyilatkozod, hogy az eljárásnak nincs akadálya)
  (4) Kjnp. 17. § (4) bekezdés – perfüggőség mint törvényes akadály
      (amelyet kifejezetten tagadsz: az ügyben nincs folyamatban bírósági per)

KEMÉNY TILTÁSOK:
  ✗ Ne hivatkozz Pp. 207. §-ra
  ✗ Kjnp. 17. § (2) – az a visszautasítási okokról szól, nem a perfüggőségről
  ✗ Szó szerinti jogszabályidézés TILOS

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezett_nev] (székhelye/lakóhelye: [kerelmezett_cim]) – a továbbiakban:
kérelmezett – a [ugyszam] ügyszámon folyó előzetes bizonyítási eljárásban
az alábbi nyilatkozatot teszi a [kerelmezo_nev] – kérelmező – által
benyújtott kérelemmel kapcsolatban."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Felek azonosítása + ügyszám
  2. A kérelmező mit kért (vizsgálat tárgya, a vizsgálandó jármű/tárgy adatai)
  3. A vizsgálat tárgyának aktuális helyzete: hol van, ki tartja, hogy biztosít
     hozzáférést a szakértő számára

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező sorszámozott alfejezetek:
  "1. Törvényes akadály hiánya"
    → Kjnp. 17. § (2) és Pp. 337. § alapján: az ügyben sem bírósági per,
      sem más közjegyző előtti eljárás nincs folyamatban
    → A kérelmezett nem vitatja az előzetes bizonyítás lefolytatásának jogalapját
  "2. Beleegyezés és hozzáférés biztosítása"
    → A vizsgálat tárgyának konkrét megjelölése és elérhetősége
    → Kérelmezett vállalja az együttműködést

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező pontok:
  1. A törvényes akadály hiányának tudomásul vétele
  2. A vizsgálat elvégzéséhez szükséges hozzáférés biztosítása
     (konkrét helyszín, időpont egyeztetési készség)
  3. Kérés a vizsgálat mielőbbi elrendelésére

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Csak ha van csatolni való (pl. nyilatkozat a jármű elérhetőségéről).

╚════════════════════════════════════════════════════════╝
""",

        # ── 6. Előzetes bizonyítás – szakértő, jogi érdek, ellenfél nélkül ─────
        "elozetes_biz_szakerto_jogi_erdek": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Előzetes bizonyítás – szakértő kirendelése, jogi érdek alapján,
                 ellenfél megjelölése nélkül
ELJÁRÁS: Közjegyző előtti nemperes eljárás (Kjnp.) – ellenfél nélküli változat
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI ELJÁRÁS (kötelező hivatkozni):
  (1) 2008. évi XLV. törvény (Kjnp.) 17. § (1) bekezdés b) pont – előzetes
      bizonyítás jogi érdek alapján
  (2) Kjnp. 17. § (3) bekezdés – ellenfél nélküli eljárás: ha az ellenfél
      ismeretlen, vagy az eljárás természete alapján ellenfél nem jelölhető meg
  (3) Kjnp. 21. § – szakértő kirendelésének részletszabályai és díjazása
  (4) Kjnp. 4. § (1) bekezdés – illetékesség (KÖTELEZŐ a Kérelem részben)
  (5) Kjnp. 12. § (2) bekezdés – jogi képviselet nem kötelező (KÖTELEZŐ Kérelem)
  (6) Kjnp. 9. § (1) bekezdés – eljárási szabályok

POLGÁRI PERRENDTARTÁS:
  (7) 2016. évi CXXX. törvény (Pp.) – előzetes bizonyításra vonatkozó rendelkezések
      ⚠️ NE ADJ MEG KONKRÉT §-SZÁMOT a Pp. előzetes bizonyítási fejezetéből –
      csak így hivatkozz rá: "a Pp. előzetes bizonyításra vonatkozó rendelkezései alapján"
      ✗ TILOS: Pp. 278–282. § (tanúbizonyítás általános szabálya)
      ✗ TILOS: bármely konkrét Pp. §-szám az előzetes bizonyítás kapcsán

POLGÁRI JOG – ha kártérítési igény alapozza meg a jogi érdeket:
  (8) 2013. évi V. törvény (Ptk.) 6:519. § – általános kártérítési felelősség
  (9) Ptk. 6:522. § – kár fogalma és bizonyítása

KEMÉNY TILTÁSOK:
  ✗ Pp. 207. § – nem létezik
  ✗ Pp. 278–282. § az előzetes bizonyításhoz – HELYES: Pp. 334–338. §
  ✗ Ne adj meg ellenfelet, ha az ismeretlen (pontosan jelezd az ismeretlen kilétét)
  ✗ Szó szerinti jogszabályidézés TILOS
  ✗ ADATHŰSÉG – KRITIKUS: Ha a beviteli adatokban szerepel hatósági/földrajzi hivatkozás
    (pl. kormányhivatal neve, vármegye), ellenőrizd, hogy az konzisztens az ingatlan
    tényleges elhelyezkedésével. Budapesti (1xxx) irányítószámú ingatlan esetén CSAK
    Budapest Főváros Kormányhivatalára lehet hivatkozni, nem más vármegyei szervekre.

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) – a továbbiakban: kérelmező – ellenfél megjelölése
nélkül, a Kjnp. 17. § (3) bekezdése alapján terjeszti elő az alábbi előzetes
bizonyítás iránti kérelmet."
Ha az ellenfél ismeretlen: egyértelműen jelezd, hogy miért nem ismert.
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Kérelmező azonosítása + az ellenfél hiányának magyarázata
  2. Az ügy előzménye: mi történt, mikor, milyen kár/állapot keletkezett
  3. A vizsgálat tárgya: mi és hol (ingatlan hrsz., jármű rendszám stb.)
  4. Már meglévő bizonyítékok (előzetes felmérés, fényképek, korábbi vélemény)
     – konkrét adatokkal (dátum, kiállító, iktatószám, mért értékek)
  5. Az ellenfél azonosításának akadálya és a jogi érdek fennállása

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező két sorszámozott alfejezet:
  "1. A jogi érdek fennállása"
    → Kjnp. 17. § (1) b): miért szükséges a bizonyíték közjegyző általi
      rögzítése, hogyan szolgálja a kérelmező jogainak megóvását
    → Ha kártérítési igény az alap: Ptk. 6:519. § és 6:522. § alkalmazása
  "2. Az ellenfél nélküli eljárás indoka"
    → Kjnp. 17. § (3): az ellenfél ismeretlen/nem azonosítható, ezért az
      eljárás ellenfél megjelölése nélkül folytatható le
    → Miért nem halasztható el a bizonyíték rögzítése

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. Igazságügyi [szakterületű] szakértő kirendelése a Kjnp. 17. § (3) és 21. §
     alapján, az ellenfél megjelölése nélkül
  2. A vizsgálat tárgyának és helyszínének pontos megjelölése
  3. Konkrét szakértői kérdések (legalább 4):
     a) Az állapot/kár mértéke és jellege?
     b) Az okozati összefüggés megállapítható-e?
     c) Mikor keletkezett a kár?
     d) Mekkora a helyreállítás/értékcsökkenés becsült összege?
  4. Kjnp. 4. § (1) alapján: illetékességi nyilatkozat
  5. Kjnp. 12. § (2) alapján: jogi képviselet nyilatkozat
  6. Párhuzamos eljárás kizárása

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Minden hivatkozott irat (felmérési dokumentum, fényképek, hatósági iratok).

╚════════════════════════════════════════════════════════╝
""",

        # ── 7. Előzetes bizonyítás – szakértő beadvány (eljárás folyamán) ───────
        "elozetes_biz_szakerto_beadvany": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Előzetes bizonyítás – szakértő kirendelése iránti beadvány
                 folyamatban lévő közjegyzői eljárásban
ELJÁRÁS: Kjnp. – meglévő eljárásban benyújtott indítvány (ügyszám kötelező!)
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI ELJÁRÁS (MINDKÉT § KÖTELEZŐ):
  (1) 2008. évi XLV. törvény (Kjnp.) 17. § (3) bekezdés – szakértő kirendelésének
      alapja az előzetes bizonyítási eljárásban
  (2) Kjnp. 21. § – szakértő kirendelése, díjazása, eljárási részletszabályok
      (EZT TILOS KIHAGYNI – az előző futtatásban ez hiányzott!)
  (3) Kjnp. 9. § (1) bekezdés – eljárási alapszabályok

POLGÁRI PERRENDTARTÁS:
  (4) 2016. évi CXXX. törvény (Pp.) – előzetes bizonyításra vonatkozó rendelkezések
      ⚠️ NE ADJ MEG KONKRÉT §-SZÁMOT – csak: "a Pp. előzetes bizonyításra vonatkozó rendelkezései"
      ✗ TILOS: Pp. 278–282. § (tanúbizonyítás szabálya)
  ✗ TILOS: Pp. 207. §

KELLÉKSZAVATOSSÁG (ha az alapügy kellékhibán alapul):
  (5) 2013. évi V. törvény (Ptk.) 6:157. §, 6:158. §, 6:159. § – szavatossági
      jogok és vélelem (csak ha az ügy alapja kellékszavatossági igény)

KEMÉNY TILTÁSOK:
  ✗ Kjnp. 21. §-t TILOS kihagyni – ez a szakértő kirendelés jogalapja
  ✗ Szó szerinti jogszabályidézés TILOS

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) – kérelmező – a [ugyszam] ügyszámon folyó
előzetes bizonyítási eljárásban az alábbi beadványt terjeszti elő
[kerelmezett_nev] (székhelye/lakóhelye: [kerelmezett_cim]) – kérelmezett – ellen."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Felek azonosítása + az eljárás ügyszáma + az eljárás eddigi menete (röviden)
  2. Az alapügy lényege (adásvétel/ügylet adatai, hiba, szavatossági igény)
  3. A szakértői vizsgálat tárgya, helyszíne és hozzáférhetősége:
     ki bocsátja a vizsgálat tárgyát a szakértő rendelkezésére
  4. Miért szükséges szakértő kirendelése az eljárásban

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező két sorszámozott alfejezet:
  "1. A szakértő kirendelésének jogalapja"
    → Kjnp. 17. § (3) és KÖTELEZŐEN Kjnp. 21. § együttes alkalmazása
    → Miért szükséges igazságügyi szakértő az eljárásban
  "2. Az alapjog: a kellékszavatossági igény"
    → Ptk. 6:157. §, 6:158. §, 6:159. § alkalmazása (ha releváns)
    → A szakértő által megválaszolandó kérdések jogi jelentősége

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. Igazságügyi [szakterületű] szakértő kirendelése a Kjnp. 17. § (3)
     és Kjnp. 21. § alapján – ezt a két joghelyet KÖTELEZŐ megnevezni
  2. Konkrét szakértői kérdések legalább 3-5 pontban
  3. A vizsgálat tárgyának, helyszínének és hozzáférési feltételeinek megjelölése
  4. A vizsgálat legkorábbi lehetséges időpontjának kérése

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Minden csatolt irat (szerződés, korábbi szakvélemény, felszólítólevél stb.).

╚════════════════════════════════════════════════════════╝
""",

        # ── 8. Tanúvallomás megtagadása ─────────────────────────────────────────
        "tanu_vallomas_megtagadas": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Tanúvallomás megtagadása – ügyvédi titoktartás alapján
ELJÁRÁS: Közjegyző előtti nemperes eljárás – tanú nyilatkozata
         EZT A TANÚ (nem a felek) nyújtja be!
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
✓ KÖTELEZŐ: a tanú a közjegyző részére nyújt be nyilatkozatot
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI ELJÁRÁS (kötelező alap):
  (1) 2008. évi XLV. törvény (Kjnp.) 1. § (1) bekezdés – a Kjnp. hatálya és
      a Pp. szabályainak mögöttes alkalmazása közjegyzői nemperes eljárásban
      (EZT MINDIG HIVATKOZNI KELL – ez teremti meg a jogi hidat a Pp. szabályokhoz)

ÜGYVÉDI TITOKTARTÁS (az elsődleges jogalap):
  (2) 2017. évi LXXVIII. törvény az ügyvédi tevékenységről (Üttv.) 9. § (1)
      bekezdés – az ügyvéd titoktartási kötelezettsége, tartama és köre
  (3) Üttv. 9. § (2) bekezdés – a titoktartás alóli felmentés feltételei
      (az ügyfél írásbeli hozzájárulása szükséges)
  (4) Üttv. 10. § (1) bekezdés – az ügyvédi titok tartalma: minden, amit az
      ügyvéd az ügyfél megbízásából megtudott

POLGÁRI PERRENDTARTÁS (a vallomásmegtagadás jogi kereteként):
  (5) 2016. évi CXXX. törvény (Pp.) 293. § (1) bekezdés b) pont – a tanú
      megtagadhatja a vallomást, ha törvény által védett titkot kellene feltárnia
  (6) Pp. 292. § – a tanúzás akadályai általánosan
  (7) Pp. 296. § (1) bekezdés – a vallomásmegtagadásról szóló közjegyzői határozat
      (EZT KÖTELEZŐ hivatkozni a kérelemben: határozat kérése a megtagadás jogszerűségéről)

KEMÉNY TILTÁSOK:
  ✗ Ne hivatkozz Ptk. kellékszavatossági szabályokra (nem releváns)
  ✗ Pp. 207. § – nem létezik
  ✗ Ne keverd össze a tanút (aki ezt a nyilatkozatot teszi) a felekkel

╚══════════════════════════════════════════════════════════╝

╔══ NYILATKOZATTEVŐ AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"Alulírott [tanu_nev] (született: [tanu_szuletes], anyja neve: [tanu_anya],
lakóhelye: [tanu_cim]) – a továbbiakban: tanú – a [ugyszam] ügyszámon folyó
eljárásban tanúként idézésre kerültem. Jelen nyilatkozatomban vallomásom
megtagadásának okát és jogalapját adom elő az alábbiak szerint."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Tanú azonosítása (ld. fent) + az ügyszám + az eljárás alapügye röviden
  2. A tanú és a felek kapcsolata: mikor, milyen minőségben (pl. ügyvéd,
     meghatalmazott képviselő) állt kapcsolatban a kérelmezővel/kérelmezetttel
  3. A titoktartási kötelezettség fennállásának tényei: mikortól meddig,
     milyen ügyben látta el az ügyfelet
  4. A felmentés hiánya: az ügyfél ([kerelmezo_nev] vagy [kerelmezett_nev])
     nem adott írásbeli felmentést a titoktartás alól

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező sorszámozott alfejezetek:
  "1. A titoktartási kötelezettség fennállása"
    → Üttv. 9. § (1) és 10. § (1): mi minősül ügyvédi titoknak,
      mikor keletkezett és meddig tart a kötelezettség
    → A konkrét tény vagy adat, amelyről vallomást kellene tenni, ügyvédi
      titokvédelem alá esik
  "2. A vallomásmegtagadás joga"
    → Pp. 293. § (1) b): az ügyvédi titok alapján a vallomás megtagadható
    → Az ügyfél nem mentette fel a tanút a titoktartás alól (Üttv. 9. § (2))
    → Feltételes vallomástétel: ha az ügyfél írásbeli felmentést ad, a tanú
      kész vallomást tenni a felmentés keretei között

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. A vallomásmegtagadás Pp. 293. § (1) b) és Üttv. 9. § (1) alapján
     való elfogadásának kérése (Kjnp. 1. § (1) alapján a Pp. mögöttesen alkalmazandó)
  2. Határozat kérése a megtagadás jogszerűségéről – Pp. 296. § (1) bekezdés alapján
     (KÖTELEZŐ hivatkozni erre a §-ra!)
  3. Ha felmentés esetén készséges vallomástételre: ennek feltételes jelzése

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Ügyvédi meghatalmazás másolata, ügyvédi kamarai igazolvány ha szükséges.

╚════════════════════════════════════════════════════════╝
""",

        # ── 9. Tanúbizonyítási indítvány ────────────────────────────────────────
        "elozetes_biz_tanu_inditvany": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Előzetes bizonyítás – tanúbizonyítási indítvány
                 folyamatban lévő közjegyzői eljárásban
ELJÁRÁS: Kjnp. – meglévő eljárásban benyújtott indítvány (ügyszám kötelező!)
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI ELJÁRÁS (az ELSŐDLEGES jogalap):
  (1) 2008. évi XLV. törvény (Kjnp.) 17. § (1) bekezdés b) pont – előzetes
      bizonyítás jogi érdek alapján (EZ a fő jogalap, mindig hivatkozni kell)
  (2) Kjnp. 4. § (1) bekezdés – illetékesség (KÖTELEZŐ a kérelem részben)
  (3) Kjnp. 12. § (2) bekezdés – jogi képviselet nem kötelező (KÖTELEZŐ kérelem)
  (4) Kjnp. 9. § (1) bekezdés – eljárási szabályok

POLGÁRI PERRENDTARTÁS:
  (5) 2016. évi CXXX. törvény (Pp.) – előzetes bizonyításra vonatkozó rendelkezések
      ⚠️ NE ADJ MEG KONKRÉT §-SZÁMOT az előzetes bizonyításra –
      csak így: "a Pp. előzetes bizonyításra vonatkozó rendelkezései alapján"
  (6) Pp. 284–299. § – a tanúbizonyítás általános szabályai
      (kiegészítő jogforrásként, a Kjnp. 17. § UTÁN, és csak a tanúkihallgatás
       szabályaira hivatkozva, NEM az előzetes bizonyítás alapjaként)

SÜRGŐSSÉG (ha fennáll):
  (7) Hivatkozz csak általánosan a Kjnp. előzetes bizonyítás soron kívüli
      elrendelésének lehetőségére – konkrét Pp. §-szám nélkül

KEMÉNY TILTÁSOK:
  ✗ Pp. 207. § – nem létezik
  ✗ Pp. 283. §, 334-338. §, 335. § – ne használd, ezek más fejezetekben vannak
  ✗ Ne állítsd, hogy bármely konkrét Pp. §-szám az előzetes bizonyítás alapja –
    a Kjnp. 17. § az elsődleges jogalap
  ✗ "bírósági megőrzés" – közjegyzői eljárásban nem helyes kifejezés;
    helyette: "bizonyíték közjegyző általi rögzítése/biztosítása"
  ✗ Szó szerinti jogszabályidézés TILOS

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) – kérelmező – a [ugyszam] ügyszámon folyó
előzetes bizonyítási eljárásban az alábbi tanúbizonyítási indítványt terjeszti
elő [kerelmezett_nev] (székhelye/lakóhelye: [kerelmezett_cim]) – kérelmezett –
ellen."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Felek azonosítása + az eljárás ügyszáma + az eljárás eddigi menete
  2. Az alapügy lényege (adásvétel, ügylet, vita)
  3. A bizonyítandó tény: pontosan mit tud a tanú, és ez miért releváns
  4. A tanú: neve, születési adatai, foglalkozása, hogyan szerzett tudomást
     a bizonyítandó tényről
  5. Sürgősség indoka (ha van): miért kell most meghallgatni (külföldi
     tartózkodás, egészségügyi ok, elévülési veszély, digitális bizonyíték
     törlésének kockázata stb.)

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező sorszámozott alfejezetek:
  "1. A tanúbizonyítás szükségessége az előzetes bizonyítási eljárásban"
    → Kjnp. 17. § (1) b): az előzetes bizonyítás jogalapja
    → A Pp. előzetes bizonyításra vonatkozó rendelkezései alapján (§-szám nélkül!)
    → A tanú közvetlen tudomása a bizonyítandó tényről (Pp. 284–299. § – tanúbizonyítás)
    → A tanúvallomás milyen módon támasztja alá a kérelmező igényét
  "2. A sürgős bizonyítás szükségessége" (ha fennáll)
    → Kjnp. szerint soron kívüli eljárás lehetséges (konkrét Pp. §-szám nélkül)
    → Miért nem halasztható el a tanúkihallgatás (konkrét tények alapján)

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. [tanu_nev] meghallgatása a Kjnp. 17. § (1) b) és a Pp. előzetes bizonyításra
     vonatkozó rendelkezései alapján (NE írj konkrét Pp. §-számot az előzetes bizonyításhoz)
  2. A tanúhoz feltett KONKRÉT kérdések legalább 3-4 pontban
  3. Ha sürgős: soron kívüli meghallgatás kérése (Kjnp. alapján, Pp. §-szám nélkül)
  4. A tanúvallomás hiteles közjegyzői rögzítése
  5. Kjnp. 4. § (1) alapján: illetékességi nyilatkozat (kérelmező lakóhelye)
  6. Kjnp. 12. § (2) alapján: jogi képviselet nyilatkozat
  7. Párhuzamos eljárás kizárása

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Minden csatolt irat (pl. szervizjegy, szerződés, egyéb alátámasztó dokumentum).

╚════════════════════════════════════════════════════════╝
""",

        # ── 10. Okirati bizonyítási indítvány ───────────────────────────────────
        "elozetes_biz_okirat_inditvany": """
════════════════════════════════════════════════════════════
DOKUMENTUMTÍPUS: Előzetes bizonyítás – okirati bizonyítási indítvány
                 folyamatban lévő közjegyzői eljárásban
ELJÁRÁS: Kjnp. – meglévő eljárásban benyújtott indítvány (ügyszám kötelező!)
════════════════════════════════════════════════════════════

╔══ MEGSZÓLÍTÁS ══╗
✓ KÖTELEZŐ: "Kérem a Tisztelt Közjegyzőt, hogy..."
✗ TILOS: "Tisztelt Bíróság"
╚══════════════════╝

╔══ JOGSZABÁLYOK – ZÁRT LISTA ══╗

KÖZJEGYZŐI ELJÁRÁS (KÖTELEZŐ HIVATKOZÁSOK):
  (1) 2008. évi XLV. törvény (Kjnp.) 17. § (1) bekezdés b) pont – az előzetes
      bizonyítás elrendelésének jogalapja (EZT MINDIG hivatkozni kell!)
  (2) Kjnp. 4. § (1) bekezdés – illetékesség (KÖTELEZŐ a kérelem részben)
  (3) Kjnp. 12. § (2) bekezdés – jogi képviselet nem kötelező (KÖTELEZŐ kérelem)
  (4) Kjnp. 9. § (1) bekezdés – eljárási szabályok
  (5) Kjnp. 1. § (2) bekezdés – a Pp. mögöttes alkalmazása közjegyzői
      nemperes eljárásban

POLGÁRI PERRENDTARTÁS – OKIRATI BIZONYÍTÁS:
  (3) 2016. évi CXXX. törvény (Pp.) 267. § – okirati bizonyítás szabályai,
      közokirat és magánokirat
  (4) Pp. 275. § – az okirat bemutatása és csatolása az eljárásban
  (5) Pp. 320. § – az okirat megvizsgálása, valódiságának megállapítása

KEMÉNY TILTÁSOK:
  ✗ Pp. 207. § – nem létezik
  ✗ Ne hivatkozz Ptk. szavatossági §-okra, ha az okirat csatolása a tárgy
    (az érdemi jog külön eljárás kérdése)
  ✗ Szó szerinti jogszabályidézés TILOS

╚══════════════════════════════════════════════════════════╝

╔══ FELEK AZONOSÍTÁSA – KÖTELEZŐ A TÉNYÁLLÁS ÉLÉN ══╗
A tényállás ELSŐ bekezdéseként:
"[kerelmezo_nev] (született: [kerelmezo_szuletes], anyja neve: [kerelmezo_anya],
lakóhelye: [kerelmezo_cim]) – kérelmező – a [ugyszam] ügyszámon folyó
előzetes bizonyítási eljárásban az alábbi okirati bizonyítási indítványt terjeszti
elő [kerelmezett_nev] (székhelye/lakóhelye: [kerelmezett_cim]) ellen."
╚════════════════════════════════════════════════════╝

╔══ SZEKCIÓK KÖTELEZŐ FELÉPÍTÉSE ══╗

▌ <div id="tenyallas"> – I. TÉNYÁLLÁS tartalma
  Kötelező bekezdések:
  1. Felek azonosítása + az eljárás ügyszáma + az eljárás eddigi menete
  2. Az alapügy lényege (röviden)
  3. A csatolandó okirat(ok) pontos megjelölése:
     - Az okirat neve/típusa (szerződés, szervizjegy, szakvélemény stb.)
     - Kelte, kiállítója, iktatószáma (ha van)
     - Az okirat kinek a birtokában van (kérelmező saját maga csatolja)
  4. Mit bizonyít az okirat: konkrét összefüggés az ügy tárgyával
  5. Az okirat hitelessége és eredetisége (másolat vagy eredeti)

▌ <div id="jogi_ervel"> – II. JOGI ÉRVELÉS tartalma
  Kötelező sorszámozott alfejezetek:
  "1. Az okirat bizonyító ereje"
    → Pp. 267. §: az okirat közhiteles bizonyítékként szolgál
    → Pp. 275. §: az okirat bemutatásának és csatolásának módja
    → Hogyan támasztja alá az okirat a kérelmező igényét
  "2. Az okirati bizonyítás szükségessége az eljárásban"
    → Kjnp. 1. § (2) és Kjnp. 9. § alapján: az okirat az eljárás
      szempontjából releváns, csatolása elengedhetetlen
    → Pp. 320. § alapján: ha az okirat valódisága vitás, az vizsgálandó

▌ <div id="kerelem"> – III. KÉRELEM tartalma
  Kötelező sorszámozott pontok:
  1. Az okirat(ok) csatolásának tudomásul vétele és az iratokhoz csatolása
     (Pp. 267. § és 275. § alapján, Kjnp. 17. § (1) b) és Kjnp. 9. § alapján)
  2. Ha az okirat valódisága kérdéses: Pp. 320. § szerinti vizsgálat kérése
  3. Az okirat megőrzése és az eljárás lezárultáig irattárban tartása
  4. Ha mindkét fél kezén van az okirat: mindkét példány egyezőségének
     megállapítása
  5. Kjnp. 4. § (1) alapján: illetékességi nyilatkozat (KÖTELEZŐ!)
  6. Kjnp. 12. § (2) alapján: jogi képviselet nyilatkozat (KÖTELEZŐ!)
  7. Párhuzamos eljárás kizárása

▌ Mellékletek – a <div id="kerelem"> UTÁN, azon KÍVÜL
  Az összes csatolt okirat listája F/1., F/2. stb. jelöléssel.

╚════════════════════════════════════════════════════════╝
""",
    }

    def analyze_case(self, form_data: dict, qa: dict, extra: str, example_text: str, case_summary: str = "") -> str:
        summary_section = f"\nÜGYHÁTTÉR:\n{case_summary}\n" if case_summary else ""
        prompt = f"""Te egy jogi dokumentumszövegező asszisztens vagy.
Elemezd az alábbi ügyet és foglald össze a lényeges tényeket, jogi kérdéseket és a kérelem alapját.
Ez az elemzés segít majd a dokumentum megírásában.
{summary_section}
Kitöltött adatok: {json.dumps(form_data, ensure_ascii=False)}
Kérdések és válaszok: {json.dumps(qa, ensure_ascii=False)}
Extra kontextus: {extra}
{"Példa dokumentum (referencia): " + example_text[:2000] if example_text else ""}

FONTOS UTASÍTÁSOK AZ ELEMZÉSHEZ:
- Gyűjtsd ki és sorold fel EXPLICITEN az összes konkrét adatot: dátumokat, összegeket, iktatószámokat, mért értékeket, személyazonosító adatokat (szül. hely/idő, anyja neve, szem. ig. szám), jármű azonosítókat (alvázszám, motorszám, rendszám), szakvélemény számokat, orvosi adatokat.
- Minden számszerű adatot (Ft összegek, km értékek, műszaki mérőszámok, BNO kódok) szó szerint emeld ki.
- Ne következtess és ne egészíts ki olyan adattal, amely nem szerepel a bemenetben.
- Az elemzés végén külön blokkban sorold fel: „Mellékletként csatolandó dokumentumok:" – a kontextusban említett összes irat.
- Ha az ügy tartalmaz orvosi adatot (betegség, sérülés), emeld ki EXPLICITEN: diagnózis neve, BNO kód, stádium (pl. H-Y skála Parkinson esetén), kezelőorvos/intézmény neve, igazolás dátuma, prognózis időtávja.

Adj részletes elemzést magyar nyelven."""

        response = self._generate(prompt)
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

        type_context = self._TYPE_LEGAL_CONTEXT.get(template_type, "")

        prompt = f"""Te egy tapasztalt ügyvéd vagy, aki ügyféled (a kérelmező) megbízásából közjegyző részére kérelmet szövegez.
Feladatod: az alábbi adatok alapján tárgyilagos, HARMADIK SZEMÉLYŰ jogi kérelmet írni HTML formátumban.

⚠️ LEGFONTOSABB SZABÁLY – SZEMÉLYRAG:
A TÉNYÁLLÁST és a JOGI ÉRVELÉST MINDIG HARMADIK SZEMÉLYBEN kell írni.
Te nem vagy a kérelmező – te az ügyvédje vagy, aki ŐT képviseli.
Tilos: "kötöttem", "küldtem", "észleltem", "készíttettem", "érvényesítettem", "vásároltam"
Kötelező: "a kérelmező kötött", "a kérelmező küldött", "a kérelmező észlelte", "a kérelmező vásárolta"
(A KÉRELEM részben természetesen elfogadható: "Kérem a Tisztelt Közjegyzőt, hogy...")

Dokumentumtípus: '{template_type}'

ELEMZÉS:
{analysis}

KITÖLTÖTT ADATOK:
{json.dumps(form_data, ensure_ascii=False, indent=2)}

KÉRDÉSEK ÉS VÁLASZOK:
{qa_text}

EXTRA KONTEXTUS:
{extra}

{"PÉLDADOKUMENTUM (stílus és struktúra referencia):" + chr(10) + example_text[:3000] if example_text else ""}
{type_context}

════════════════════════════════════════════════
KÖTELEZŐ ÁLTALÁNOS SZABÁLYOK – KIVÉTEL NÉLKÜL
════════════════════════════════════════════════

NYELV ÉS SZEMÉLYRAG:
✗ TILOS egyes szám első személyt használni a tényállásban és jogi érvelésben.
  Rossz: "vásároltam", "küldtem", "megállapítottam", "kérem" (tényállásban)
  Jó:   "a kérelmező megvásárolta", "a kérelmező felszólítólevelet küldött"
  A KÉRELEM részben természetesen lehet: "Kérem a Tisztelt Közjegyzőt, hogy..."

FEJEZETCÍMEK – A LEGFONTOSABB SZABÁLY:
A DOCX sablon már tartalmazza az "I. TÉNYÁLLÁS", "II. JOGI ÉRVELÉS",
"III. KÉRELEM" fejezetcímeket. Ha te is beírod a div tartalmába, minden
fejezet kétszer fog szerepelni – ez súlyos hiba.
✗ TILOS: <div id="tenyallas"><p>Tényállás</p>...
✗ TILOS: <div id="tenyallas"><p>I. Tényállás</p>...
✗ TILOS: <div id="tenyallas"><h2>I.</h2>...
✓ HELYES: <div id="tenyallas"><p>A kérelmező 2025. október 15-én...

SZÁMFORMÁZÁS – magyar standard:
✗ Rossz: "2500000Ft", "410000-530000Ft", "0,13-0,14mm"
✗ Rossz: "410.000 Ft", "1.500.000 Ft" (pont mint ezres tagolás – TILOS)
✓ Jó:   "2 500 000 Ft", "410 000–530 000 Ft", "0,13–0,14 mm"
✓ Jó:   "410 000 Ft", "1 500 000 Ft" (szóköz mint ezres tagolás)
  Ezres tagolás szóközzel, az "–" gondolatjel (nem kötőjel), egységek előtt szóköz.

ADATHŰSÉG:
- Minden konkrét számadatot (Ft, km, mm, bar, iktatószám, BNO kód stb.)
  SZÓRÓL SZÓRA vedd át az ELEMZÉSBŐL és KITÖLTÖTT ADATOKBÓL – ne parafrazáld
- Csak olyan tényt állíts, amely a bemenetben expliciten szerepel – ne következtess
- Ha egy adat nem áll rendelkezésre, hagyd ki – ne találj ki semmit

JOGSZABÁLYOK:
- Kizárólag a fenti ZÁRT LISTÁN szereplő öt hivatkozás szerepelhet
- Ha bizonytalan vagy egy §-szám helyességében, inkább hagyd ki – ne találj ki

HTML FORMÁTUM:
- Struktúra: <div id="tenyallas">...</div>, <div id="jogi_ervel">...</div>,
  <div id="kerelem">...</div> – pontosan ezekkel az id-kkal, más nem működik
- Tagek: <p>, <ol>, <li>, <strong> – egyszerűen, felesleges nesting nélkül
- Számozott listák: <ol><li>...</li></ol>
- A mellékletek a <div id="kerelem"> UTÁN jönnek, azon kívül:
  <p><strong>Mellékletek:</strong></p><ol><li>F/1. ...</li>...</ol>

Válaszolj CSAK a HTML tartalommal, markdown vagy kódblokk nélkül."""

        response = self._generate(prompt)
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

        response = self._generate(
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
