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
        """generate_content wrapper automatikus kulcsrotálással 429 esetén."""
        import google.api_core.exceptions
        attempts = 0
        while attempts < len(self._api_keys):
            try:
                return self._model.generate_content(*args, **kwargs)  # noqa – ez a _generate belső hívása
            except google.api_core.exceptions.ResourceExhausted:
                attempts += 1
                if not self._rotate_key() or attempts >= len(self._api_keys):
                    raise Exception("Minden API kulcs kvótája kimerült. Próbálkozz később.")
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
  (8) Ptk. 6:162. § (1) bekezdés – 6 hónapos vélelem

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
    → Ptk. 6:157. §, 6:159. § és 6:162. § alkalmazása a konkrét tényállásra,
      hivatkozva a szakvélemény megállapítására – PARAFRAZÁLVA, NEM IDÉZVE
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
