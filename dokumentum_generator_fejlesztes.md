# Dokumentumgenerátor – Fejlesztési összefoglaló

## Mi ez?

A rendszer jogi dokumentumokat generál LLM segítségével (Google Gemini).
A felhasználó kitölti az adatokat egy webes űrlapon, a Gemini megírja a dokumentum szövegét,
majd az alkalmazás egy letölthető Word-fájlt (DOCX) állít elő.

Az alábbi munka az „Előzetes bizonyítás – tanúmeghallgatás" dokumentumtípuson zajlott.

---

## Tesztelés módszertana

1. Generáltunk egy dokumentumot a webes felületen (kitöltött adatok + extra kontextus)
2. A kapott DOCX-ot jogászi szemmel értékeltük – minden hibát leírtunk és megszámoltunk
3. A hibák alapján javítottuk a kódot
4. Újra generáltunk, és megismételtük az értékelést

Összesen 3 dokumentum készült a tesztelés során (#6, #8, #10).

---

## Azonosított problémák és megoldásuk

### 1. Dupla fejezetcímek
**Probléma:** A Word-sablonban már szerepelt „I. TÉNYÁLLÁS" stb., de az LLM is beleírta
a szövegbe – így minden fejezet kétszer jelent meg.

**Megoldás (kód):** A letöltés során egy postprocessing függvény (`strip_duplicate_header`)
automatikusan levágja a felesleges sort, ha az LLM mégis beleírja.

---

### 2. Egyes szám első személy
**Probléma:** Az LLM a tényállást úgy írta, mintha a kérelmező fogalmazta volna:
„szerződést *kötöttem*", „felszólítólevelet *küldtem*" – ez jogi iraton elfogadhatatlan.

**Megoldás (kód + prompt):**
- A prompt most úgy van keret be, hogy az LLM **ügyvédként** ír a kérelmező **nevében**,
  nem pedig a kérelmezőként.
- Fallbackként egy postprocessing függvény (`fix_first_person`) a leggyakoribb igealakokat
  automatikusan harmadik személyre cseréli (pl. „kötöttem" → „kötött a kérelmező").

---

### 3. Kitalált törvényhelyek
**Probléma:** Az LLM olyan paragrafusszámokat írt be, amelyek nem léteznek ebben
a kontextusban (pl. Ptk. 3:23. §, ami a jogi személyekről szól, nem adásvételről).

**Megoldás (prompt):** A rendszer most egy zárt listát ad meg az LLM-nek:
csak a felsorolt §-ok szerepelhetnek. Ahol a pontos § bizonytalan volt (Pp.),
ott az LLM saját tudását használja, de a Ptk. 3. könyvét expliciten tiltjuk.

---

### 4. Fejléc – hiányzó adatok, duplikált szöveg
**Probléma:** A kérelmezett adatai nem szerepeltek a fejlécben.
A közjegyző neve duplán jelent meg: „Dr. Kiss Katalin közjegyző **közjegyző** részére".

**Megoldás (DOCX sablon):** A fejléc táblázata most mindkét felet tartalmazza
(bal: kérelmező, jobb: kérelmezett). A „közjegyző" szó a sablonból kikerült –
a mező csak a nevet várja.

---

### 5. Csonka dokumentumcím
**Probléma:** A cím „ELŐZETES BIZONYÍTÁS – TANÚMEGHALLGATÁS" volt, holott
a helyes: „... **IRÁNTI KÉRELEM**".

**Megoldás:** A sablon display_name mezője frissítve.

---

### 6. Mellékletek hibás formátuma
**Probléma:** Az LLM „IV. Mellékletek:" felirattal egy negyedik fejezetet kreált,
holott a mellékletek nem fejezet, és F/1., F/2. számozást kell kapniuk.

**Megoldás (prompt):** Explicit tiltás és helyes HTML példa a promptban.

---

## Érintett fájlok

| Fájl | Mit változtattunk |
|---|---|
| `app/services/llm_service.py` | Prompt újraírva (ügyvéd-keretezés, zárt jogszabálylista, mellékletformátum) |
| `app/routers/generators.py` | Postprocessing: dupla fejléc strip + első személy javítás |
| `app/seeds/template_seeder.py` | Fejléc táblázat, közjegyző mező, cím javítva |
| `regen_docx.py` | Segédscript: DOCX sablonok újragenerálása DB-érintés nélkül |

---

## Eredmény

| | #6 dokumentum | #8 dokumentum | #10 dokumentum |
|---|---|---|---|
| Összpontszám | 3/10 | 3/10 | 5/10 |
| Dupla fejléc | ✗ | ✗ | ✗ (kódban javítva) |
| Első személy | ✗ | ✗ | ✗ (kódban javítva) |
| Fejléc tartalom | ✗ | ✗ | ✓ |
| Cím | ✗ | ✗ | ✓ |
| Konkrét tanúkérdések | ✗ | ✗ | ✓ |
| Törvényhivatkozások | ✗ | ✗ | részben |

A következő generálás (#11) a kódszintű javításokkal várhatóan 7–8/10 körüli
minőséget fog elérni. Ha az eredmény megfelelő, ugyanezt a megközelítést
alkalmazzuk a többi dokumentumtípusra is.
