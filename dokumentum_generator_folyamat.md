# Dokumentumgenerátor – Hogyan működik?

## Áttekintés

A felhasználó 3 lépéses űrlapon visz be adatokat. Ezután a rendszer
a háttérben 4 egymást követő AI-hívással állítja elő a Word-dokumentumot.

---

## Felhasználói lépések

### 1. lépés – Sablon kiválasztása

A felhasználó kiválasztja, milyen dokumentumot szeretne generálni
(pl. „Előzetes bizonyítás – tanúmeghallgatás iránti kérelem").

Minden sablonhoz előre be van állítva:
- milyen mezőket kell kitölteni
- milyen kérdések jelennek meg a 2. lépésben
- milyen törvényekre hivatkozzon a dokumentum
- mi a kötelező tartalmi ellenőrzőlista

---

### 2. lépés – Adatok (1. űrlap)

A felhasználó kitölti a strukturált mezőket: kérelmező, kérelmezett,
tanú adatai, jármű, vételár, dátum stb.

Ezek az adatok adatbázisba kerülnek.

---

### 3. lépés – Kérdések (2. űrlap)

Sablon-specifikus kérdések jelennek meg (pl. „Miért szükséges most
bizonyítani?"). A felhasználó szabadszöveges válaszokat ad.

Ezek is adatbázisba kerülnek.

---

### 4. lépés – Kontextus + tisztázó kérdések (3. űrlap)

A felhasználó egy szabad szövegmezőbe írja le az ügy összefoglalóját
(„brain dump" – minden fontos részlet, amit tud).

**„Tisztázó kérdések generálása" gomb megnyomásakor:**

> **AI-hívás #1 – Tisztázó kérdések**
>
> A Gemini megkapja az összes eddigi adatot (mezők + kérdés-válaszok +
> kontextus + ügy-összefoglaló), és legfeljebb 5 olyan kérdést generál,
> amelyek még hiányoznak a teljes képhez.
> A felhasználó ezekre is válaszol.

---

### 5. lépés – „Generálás indítása" gomb

A felhasználó beküldi az űrlapot. A generálás **a háttérben fut**
(nem kell várni az oldalon) – a felhasználó azonnal a szerkesztő
nézetbe kerül, ahol látja az előrehaladást.

---

## Háttérben zajló folyamat (4 AI-hívás)

```
Felhasználó adatai
       │
       ▼
┌─────────────────────────────────────────┐
│  AI-hívás #2 – Elemzés (analyze_case)  │
│                                         │
│  Bemenet: mezők + kérdés-válaszok +     │
│           kontextus + ügy-összefoglaló  │
│                                         │
│  Kimenet: részletes szöveges elemzés –  │
│  összegyűjti az összes konkrét adatot   │
│  (dátumok, összegek, iktatószámok,      │
│  műszaki értékek, mellékletlista)       │
└────────────────┬────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────┐
│  AI-hívás #3 – Dokumentum generálás    │
│               (generate_document)       │
│                                         │
│  Bemenet: az elemzés + összes adat +    │
│           törvényi keret + sablon       │
│           struktúra leírása             │
│                                         │
│  Kimenet: teljes jogi dokumentum        │
│           HTML formátumban,             │
│           fejezetenként div-ekbe        │
│           tagolva (tenyallas,           │
│           jogi_ervel, kerelem)          │
└────────────────┬────────────────────────┘
                 │
                 ▼
         Adatbázisba mentés
         (1. verzióként)
                 │
                 ▼
┌─────────────────────────────────────────┐
│  AI-hívás #4 – Validáció               │
│               (validate_document)       │
│                                         │
│  Bemenet: a generált HTML +             │
│           kötelező elemek listája       │
│                                         │
│  Kimenet: figyelmeztetések listája      │
│  (pl. „Hiányzik a tanú lakcíme")        │
│  – ezek sárga jelzéssel jelennek meg    │
│    a szerkesztőben                      │
└─────────────────────────────────────────┘
```

---

## Word-fájl letöltésekor (download)

Ez nem AI-hívás – tisztán kód:

1. A HTML-ből kivágja a három fejezet tartalmát (tényállás, jogi érvelés, kérelem)
2. Postprocessing: dupla fejezetcím törlése + egyes szám → harmadik személy javítás
3. Beilleszti egy előre elkészített Word-sablonba (fejléccel, felek táblázatával,
   aláírás blokkal)
4. Letölthető `.docx` fájlként küldi vissza

---

## Szerkesztés és finomítás

A generált dokumentum a webes szerkesztőben módosítható.
Minden chat-üzenettel egy újabb AI-hívás fut (refine_document),
amely az egész HTML-t újraírja a megjegyzés alapján – és új verzióként menti.
Az összes korábbi verzió visszanézhető.
