"""
Tesztadat-generáló script – 10 ügy × 4 PDF dokumentum
Futtatás: python generate_test_data.py (a projekt gyökérből)
"""

import fitz
from pathlib import Path

FONT_REGULAR_FILE = "C:/Windows/Fonts/calibri.ttf"
FONT_BOLD_FILE    = "C:/Windows/Fonts/calibrib.ttf"

DOCUMENTS_DIR = Path(__file__).parent / "documents"

A4_W, A4_H   = 595, 842
MARGIN_X      = 65
MARGIN_TOP    = 70
MARGIN_BOTTOM = 70


# ---------------------------------------------------------------------------
# Segédfüggvények
# ---------------------------------------------------------------------------

def _font(bold: bool) -> fitz.Font:
    return fitz.Font(fontfile=FONT_BOLD_FILE if bold else FONT_REGULAR_FILE)


def _estimate_height(text: str, fontsize: float, width: float) -> float:
    """Becsüli, mennyi függőleges helyet foglal a szöveg (px)."""
    avg_char_w = fontsize * 0.52
    chars_per_line = max(1, int(width / avg_char_w))
    line_h = fontsize * 1.45
    lines = 0
    for para in text.split("\n"):
        if not para.strip():
            lines += 1
        else:
            lines += max(1, (len(para) + chars_per_line - 1) // chars_per_line)
    return lines * line_h + 4


class PageWriter:
    """Egy oldalt kezel; automatikusan folytatja a következő oldalon."""

    def __init__(self, doc: fitz.Document):
        self.doc = doc
        self._new_page()

    def _new_page(self):
        self.page = self.doc.new_page(width=A4_W, height=A4_H)
        self.tw   = fitz.TextWriter(self.page.rect)
        self.y    = float(MARGIN_TOP)

    def _flush(self):
        self.tw.write_text(self.page)

    def _ensure_space(self, needed: float):
        if self.y + needed > A4_H - MARGIN_BOTTOM:
            self._flush()
            self._new_page()

    def text(self, content: str, fontsize: float = 11, bold: bool = False,
             align: int = 0, indent: float = 0) -> "PageWriter":
        font   = _font(bold)
        width  = A4_W - 2 * MARGIN_X - indent
        height = _estimate_height(content, fontsize, width)
        self._ensure_space(height)
        rect = fitz.Rect(MARGIN_X + indent, self.y,
                         A4_W - MARGIN_X,   self.y + height + 20)
        overflow = self.tw.fill_textbox(rect, content, font=font,
                                        fontsize=fontsize, align=align)
        if overflow:
            # ha mégis marad szöveg, új oldal
            self._flush()
            self._new_page()
            rect2 = fitz.Rect(MARGIN_X + indent, self.y,
                               A4_W - MARGIN_X,   A4_H - MARGIN_BOTTOM)
            self.tw.fill_textbox(rect2, overflow, font=font,
                                 fontsize=fontsize, align=align)
        self.y += height
        return self

    def centered(self, content: str, fontsize: float = 14,
                 bold: bool = True) -> "PageWriter":
        return self.text(content, fontsize=fontsize, bold=bold, align=1)

    def gap(self, px: float = 8) -> "PageWriter":
        self.y += px
        return self

    def separator(self) -> "PageWriter":
        self._flush()
        self.page.draw_line(
            fitz.Point(MARGIN_X, self.y + 4),
            fitz.Point(A4_W - MARGIN_X, self.y + 4),
            width=0.5
        )
        self.tw = fitz.TextWriter(self.page.rect)
        self.y += 14
        return self

    def save(self, path: Path) -> None:
        self._flush()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(str(path))
        self.doc.close()
        print(f"  Létrehozva: {path.name}")


def pdf(doc_path: Path) -> PageWriter:
    return PageWriter(fitz.open())


def save(pw: PageWriter, path: Path) -> None:
    pw.save(path)


# ===========================================================================
# ÜGY 1 – Előzetes bizonyítás, tanúmeghallgatás
# Varga István vs. Kovács Péter – gépjármű adásvételi vita
# ===========================================================================

def ugy_01():
    base = DOCUMENTS_DIR / "ugy_001_elozetels_biz_tanu"

    # 1. Adásvételi szerződés – részletes, teljes körű
    pw = pdf(base)
    pw.centered("ADÁSVÉTELI SZERZŐDÉS", 14)\
      .centered("gépjárműre", 12, bold=False)\
      .gap(10).separator()\
      .text(
        "amely létrejött egyrészről:\n\n"
        "Eladó: Kovács Péter (szül.: Miskolc, 1978. március 12.; an.: Barta Mária; "
        "személyi igazolvány száma: 987654BC; adóazonosító jel: 8765432198; "
        "lakcím: 3529 Miskolc, Kossuth Lajos utca 45. I/3.; tel.: +36-30-411-2233)\n\n"
        "másrészről:\n\n"
        "Vevő: Varga István (szül.: Eger, 1985. június 4.; an.: Gál Erzsébet; "
        "személyi igazolvány száma: 456789DE; adóazonosító jel: 5678901234; "
        "lakcím: 3300 Eger, Dobó István tér 12. II/8.; tel.: +36-20-555-1234)\n\n"
        "– a továbbiakban együttesen: 'Felek' – az alulírott napon és helyen, az alábbi feltételek szerint:"
      )\
      .gap(6).text("1. Az adásvétel tárgya", bold=True)\
      .text(
        "Az Eladó eladja, a Vevő megveszi az alábbi gépjárművet (a továbbiakban: 'Jármű'):\n\n"
        "Gyártmány, típus: Toyota Corolla 1.6 Comfort\n"
        "Rendszám: ABC-123\n"
        "Alvázszám: JTDBT923391234567\n"
        "Motorszám: 1ZR-C234567\n"
        "Évjárat: 2019\n"
        "Szín: ezüst metallic\n"
        "Km-óra állás az átadás időpontjában: 87 342 km\n"
        "Érvényes műszaki vizsga: 2027. március 31.\n"
        "Kötelező felelősségbiztosítás: Generali Biztosító Zrt., kötvényszám: HU-2023-8876543\n\n"
        "Az Eladó az alábbi okmányokat adja át a Vevőnek: forgalmi engedély, törzskönyv (eredeti), "
        "2 pár kulcs, szervizkönyv."
      )\
      .gap(6).text("2. Vételár és fizetési feltételek", bold=True)\
      .text(
        "2.1. A Felek a vételárat 2 500 000 Ft-ban, azaz Kettőmillió-ötszázezer forintban állapítják meg.\n\n"
        "2.2. A Vevő a teljes vételárat készpénzben megfizeti az Eladónak a jelen szerződés "
        "aláírásával egyidejűleg. Az összeg átvételét az Eladó a jelen szerződés aláírásával "
        "egyidejűleg elismeri; külön pénzátvételi elismervény kiállítása nem szükséges.\n\n"
        "2.3. A vételár megfizetésével a Vevő pénztartozása teljes mértékben megszűnik."
      )\
      .gap(6).text("3. Átadás-átvétel", bold=True)\
      .text(
        "3.1. Az Eladó a Járművet a vételár megfizetésével egyidejűleg – a fentebb felsorolt "
        "okmányokkal és kiegészítőkkel együtt – a Vevőnek átadja; a Vevő azt átveszi.\n\n"
        "3.2. Az átadáskor a Jármű km-óra állása: 87 342 km. A Vevő az átadott járművet "
        "helyszínen megtekintette, látható sérülést, karosszériai hibát nem talált; ezzel "
        "kapcsolatos kifogást az átadás-átvétel időpontjában nem emel.\n\n"
        "3.3. A tulajdonjog átruházása és a kárveszély átszállása a Jármű fizikai átadásával, "
        "azaz a jelen szerződés aláírásának napján történik meg."
      )\
      .gap(6).text("4. Szavatosság", bold=True)\
      .text(
        "4.1. Az Eladó szavatol azért, hogy a Jármű az adásvétel időpontjában per- és tehermentes, "
        "harmadik személynek sem zálogjoga, sem elővásárlási joga, sem egyéb dologi joga nincs rajta.\n\n"
        "4.2. Az Eladó kijelenti, hogy tudomása szerint a Jármű korábban súlyos balesetben nem vett "
        "részt, tartós vízbemerülésnek nem volt kitéve, és rejtett, el nem ismert javítás nem "
        "történt rajta.\n\n"
        "4.3. A Ptk. 6:159. §-a alapján fennálló kellékszavatossági jogait a Vevő az átadástól "
        "számított két éven belül érvényesítheti. Az Eladó szavatossági felelőssége kizárólag "
        "az átadás időpontjában fennálló, rejtett hibákra terjed ki; a Vevő általi nem "
        "rendeltetésszerű használatból eredő meghibásodásokra nem.\n\n"
        "4.4. Az Eladó a kellékszavatossági felelősségét a törvény által megengedett keretek "
        "között sem kizárni, sem korlátozni nem kívánja."
      )\
      .gap(6).text("5. Egyéb rendelkezések", bold=True)\
      .text(
        "5.1. A Felek kijelentik, hogy jelen szerződést szabadon, minden kényszertől mentesen, "
        "jogaik és kötelezettségeik teljes ismeretében írják alá.\n\n"
        "5.2. Jelen szerződéssel kapcsolatos jogvitákra a Felek az Egri Járásbíróság, "
        "illetve értékhatártól függően a Heves Vármegyei Törvényszék kizárólagos illetékességét "
        "kötik ki. Irányadó jog: a Polgári Törvénykönyvről szóló 2013. évi V. törvény.\n\n"
        "5.3. A jelen szerződés 3 (három) egyező példányban készül; 2 példány a Vevőt, "
        "1 példány az Eladót illeti.\n\n"
        "Jelen volt tanúként:\n"
        "Dr. Molnár József (szül.: Budapest, 1955. február 28.; an.: Hegedűs Erzsébet; "
        "lakcím: 3300 Eger, Rákóczi utca 8. fszt. 2.; szem. ig. száma: 111222AA)\n\n"
        "Kelt: Eger, 2025. október 15.\n\n\n"
        "________________________           ________________________\n"
        "       Kovács Péter                         Varga István\n"
        "         (Eladó)                              (Vevő)\n\n\n"
        "________________________\n"
        "   Dr. Molnár József\n"
        "        (Tanú)"
      )
    pw.save(base / "adaveteli_szerzodes_toyota_corolla.pdf")

    # 2. Szerviz szakvélemény – részletes műszaki vélemény
    pw = pdf(base)
    pw.centered("MISKOLCI TOYOTA KFT.", 13)\
      .centered("Műszaki szakvélemény – igazságügyi célú megrendelés alapján", 11, bold=False)\
      .gap(6)\
      .text(
        "3527 Miskolc, Szentpáli út 9.  |  Tel.: +36-46-788-900  |  Fax: +36-46-788-901\n"
        "Adószám: 12345678-2-05  |  Cg.: 05-09-012345  |  www.miskolci-toyota.hu"
      )\
      .separator()\
      .text(
        "Iktatószám: MSZ-2025/1022\n"
        "Kelt: 2025. október 22.\n"
        "Megbízó: Varga István (3300 Eger, Dobó István tér 12. II/8.)\n"
        "Vizsgálat tárgya: Toyota Corolla 1.6 Comfort, ABC-123 rendszám, "
        "JTDBT923391234567 alvázszám, 1ZR-C234567 motorszám\n"
        "Vizsgálatot végezte: Székely Norbert, Toyota márkaszerviz-technikus (okl. száma: MT-2014-0089)\n"
        "Vizsgálat helyszíne: Miskolci Toyota Kft. szervizcsarnoka, 3527 Miskolc, Szentpáli út 9."
      )\
      .gap(6).text("I. A vizsgálat körülményei és előzménye", bold=True)\
      .text(
        "A vizsgálatot megrendelő Varga István 2025. október 21-én telefonon kereste meg szervizünket, "
        "jelezve, hogy a 2025. október 15-én vásárolt Toyota Corolla 1.6 típusú járművén hidegindítás "
        "során erős, ritmikus kopogó hang hallható a motorból. A jármű 2025. október 22-én, 09:15-kor "
        "érkezett szervizünkbe saját erőn. A vizsgálat elvégzéséhez a megrendelő írásbeli beleegyezését "
        "adta a motor részleges szétszereléséhez."
      )\
      .gap(6).text("II. Elvégzett vizsgálatok és mérések", bold=True)\
      .text(
        "1. Menetpróba és hanganalízis: Hideg motor esetén (motorolaj-hőmérséklet < 40 °C) "
        "600–900 1/min fordulatszámon ismétlődő, fémes kopogó hang detektálható, amely melegedéssel "
        "fokozatosan csökken, de teljesen nem szűnik meg.\n\n"
        "2. Olajnyomásmérés: Mért érték hideg motoron: 1,8 bar (gyári minimum: 3,5 bar). "
        "Meleg motoron mért érték: 2,1 bar (gyári minimum: 2,5 bar). Az olajnyomás mindkét "
        "esetben a megengedett minimum alatt van.\n\n"
        "3. Főtengelycsapágy-hézag mérés (részleges szerelés után): Az 1. és 3. csapágynál "
        "mért olajhézag: 0,14 mm, illetve 0,13 mm. A Toyota gyári specifikáció szerinti "
        "maximális megengedett érték: 0,05 mm. A mért értékek az elfogadható határ "
        "közel háromszorosa.\n\n"
        "4. Fémforgács-analízis az olajszűrőből: Az olajszűrőben és az olajteknőben "
        "szemmel látható mennyiségű, szürke fémszilánk volt megfigyelhető, ami a csapágyak "
        "aktív kopásának egyértelmű jele.\n\n"
        "5. Endoszkópos vizsgálat: A gyújtógyertya-furaton keresztül bevezetett kamerával "
        "az érintett hengerek dugattyúpalástján koromlerakódás és olajégés nyoma látható."
      )\
      .gap(6).text("III. Megállapítások és következtetések", bold=True)\
      .text(
        "a) A főtengelycsapágyak kopása progresszív, több tízezer kilométeres futásteljesítmény "
        "alatt alakult ki. A mért hézagértékek alapján a kopási folyamat legalább 25 000–35 000 km-rel "
        "korábban kezdődött, azaz egyértelműen az adásvétel időpontját megelőzően fennállt.\n\n"
        "b) Hideg motor esetén a kopogó hang emberi füllel hallható, és azt egy rendszeres "
        "autóvezető – aki a járművet az elmúlt hónapokban használta – nem kerülhette el észrevenni.\n\n"
        "c) A hiba külső szemrevételezéssel az átadás pillanatában nem volt azonosítható; "
        "csak az olajrendszer részleges szétszerelésével diagnosztizálható. Ennek ellenére a "
        "hiba rejtett jellege nem mentesíti azt az eladót, aki a járművet rendszeresen vezette.\n\n"
        "d) A motor jelenlegi állapotában a főtengelycsapágyak haladéktalan cseréje szükséges. "
        "Ennek elmulasztása esetén a hajtókar-csapágyak és a főtengelyágy meghibásodása, "
        "súlyos esetben a motorblokk törése is bekövetkezhet."
      )\
      .gap(6).text("IV. Javítási költségbecslés", bold=True)\
      .text(
        "Főtengelycsapágy-készlet (OEM alkatrész): 95 000 – 120 000 Ft\n"
        "Hajtókar-csapágyak (megelőző csere): 45 000 – 60 000 Ft\n"
        "Olajpumpa ellenőrzése / cseréje (szükség esetén): 55 000 – 80 000 Ft\n"
        "Munkadíj (motor-szétszerelés, összerakás, beállítás): 180 000 – 220 000 Ft\n"
        "Olajcsere, tömítések, apróalkatrészek: 35 000 – 50 000 Ft\n"
        "Összesen (ÁFÁ-val): 410 000 – 530 000 Ft\n\n"
        "Megjegyzés: amennyiben a motorblokkon repedés vagy a hajtókarban deformáció észlelhető, "
        "a javítási költség motorcsere esetén elérheti az 800 000 – 1 100 000 Ft-ot is."
      )\
      .gap(6).text("V. Aláírás", bold=True)\
      .text(
        "Jelen szakvéleményt szakmai lelkiismeretnek megfelelően, a valóságnak megfelelő "
        "tartalommal állítottam ki.\n\n"
        "Miskolc, 2025. október 22.\n\n\n"
        "________________________\n"
        "Székely Norbert\n"
        "Toyota márkaszerelő, műszaki vezető\n"
        "Oklevélszám: MT-2014-0089\n"
        "P.H."
      )
    pw.save(base / "szerviz_szakvelemeny_toyota.pdf")

    # 3. Orvosi igazolás – részletes, sürgősséget alátámasztó
    pw = pdf(base)
    pw.centered("ORVOSI IGAZOLÁS", 14)\
      .centered("jogi eljárásban való felhasználásra", 11, bold=False)\
      .gap(8)\
      .centered("Markhot Ferenc Oktatókórház és Rendelőintézet", 12)\
      .centered("Neurológiai és Mozgásszervi Rehabilitációs Osztály", 11, bold=False)\
      .gap(4)\
      .text(
        "3300 Eger, Széchenyi István utca 27–29.  |  Tel.: +36-36-411-444  |  Fax: +36-36-411-400\n"
        "Osztályvezető főorvos: Dr. Horváth Gábor, PhD"
      )\
      .separator()\
      .gap(4).text("A beteg adatai:", bold=True)\
      .text(
        "Név: Dr. Molnár József\n"
        "Születési hely, idő: Budapest, 1955. február 28.\n"
        "Anyja neve: Hegedűs Erzsébet\n"
        "Lakcím: 3300 Eger, Rákóczi utca 8. fszt. 2.\n"
        "TAJ-szám: 123 456 789\n"
        "Kezelőorvos: Dr. Fekete Ildikó, neurológus szakorvos (BNO pecsétszám: 34-7891)\n"
        "Gondozás kezdete: 2021. február"
      )\
      .gap(6).text("Diagnózis és klinikai kép:", bold=True)\
      .text(
        "Diagnózis: Idiopátiás Parkinson-kór (BNO-10 kód: G20)\n"
        "Hoehn–Yahr (H-Y) stádium: III. (közepes súlyosságú, egyensúlyi zavar jelen, "
        "de beteg önállóan mozog)\n\n"
        "A beteg 2021 februárjától áll neurológiai gondozásomban. A diagnózist 2021 januárjában "
        "állítottuk fel klinikai tünetek (nyugalmi remegés, bradykinesia, rigor, testtartási "
        "instabilitás) és dopamin-transzporter SPECT vizsgálat alapján.\n\n"
        "Jelenlegi gyógyszeres kezelés: Levodopa/Carbidopa 100/25 mg (napi 4×1), Pramipexol "
        "0,7 mg (napi 3×1), Amantadin 100 mg (napi 2×1). A gyógyszerek ellenére a motoros "
        "fluktuáció fokozódik: reggeli dózis előtti \"off\" időszakban a beteg járásképessége "
        "és kézremegése erősen korlátozott."
      )\
      .gap(6).text("Prognózis és cselekvőképességre vonatkozó orvosi vélemény:", bold=True)\
      .text(
        "2025. november 10-én elvégzett neurológiai vizsgálat és kognitív szűrés (MoCA teszt: "
        "24/30 pont – enyhe kognitív hanyatlás) alapján megállapítható:\n\n"
        "a) Dr. Molnár József jelenlegi állapotában kognitívan kompetens, és képes összefüggő, "
        "értelmes nyilatkozatot tenni. Az emlékezet és a figyelem azonban fluktuál: a nap "
        "első felében, a gyógyszerhatás csúcsán a kommunikáció lényegesen jobb.\n\n"
        "b) A motoros tünetek – különösen a kézremegés és a dysarthria (elmosódott, halk "
        "beszéd) – folyamatosan romlanak. Jelenlegi tempóban 6–12 hónapon belül a beteg "
        "nyilatkozattételi képessége (hangos, összefüggő, bíróság előtt érthető megszólalás) "
        "számottevően csökkenhet.\n\n"
        "c) Hosszabb utazás (pl. Egerből Miskolcra) az aktuális állapotban erős megterhelést "
        "jelent; orvosi kísérő nélkül nem javasolt.\n\n"
        "d) Összességében orvosi szempontból indokolt és sürgős, hogy Dr. Molnár József "
        "tanúvallomását minél hamarabb – ideális esetben az elkövetkező 3–4 hónapon belül – "
        "rögzítsék, mert a késlekedés a nyilatkozattétel lehetőségét szűkíti vagy kizárja."
      )\
      .gap(6).text("A jelen igazolás célja:", bold=True)\
      .text(
        "Jelen orvosi igazolást kizárólag Varga István (3300 Eger, Dobó István tér 12. II/8.) "
        "megkeresésére állítom ki, polgári jogi előzetes bizonyítási eljárásban Dr. Molnár "
        "József tanú haladéktalan meghallgatásának szükségességét alátámasztó dokumentumként.\n\n"
        "Az igazolásban foglaltak a valóságnak megfelelnek és orvosi titokköri kötelezettségem "
        "keretein belül, a beteg hozzájárulásával kerülnek közlésre.\n\n"
        "Eger, 2025. november 10.\n\n\n"
        "________________________\n"
        "Dr. Fekete Ildikó\n"
        "neurológus szakorvos\n"
        "Pecsétszám: 34-7891\n"
        "Markhot Ferenc Oktatókórház\n"
        "P.H."
      )
    pw.save(base / "orvosi_igazolas_molnar_jozsef.pdf")

    # 4. Felszólítólevél – részletes, jogi hivatkozásokkal, előzetes bizonyítás bejelentésével
    pw = pdf(base)
    pw.text(
        "Varga István\n"
        "3300 Eger, Dobó István tér 12. II/8.\n"
        "Telefon: +36-20-555-1234\n"
        "E-mail: varga.istvan@freemail.hu"
      )\
      .gap(10)\
      .text(
        "Kovács Péter részére\n"
        "3529 Miskolc, Kossuth Lajos utca 45. I/3.\n\n"
        "Tárgy: Szavatossági igény érvényesítése – Toyota Corolla 1.6, ABC-123 rsz.\n"
        "Iktatószám: VI/2025/1103\n"
        "Kelt: Eger, 2025. november 3."
      )\
      .gap(10).centered("FELSZÓLÍTÓLEVÉL", 14)\
      .gap(8)\
      .text(
        "Tisztelt Kovács Péter Úr!\n\n"
        "Hivatkozással a 2025. október 15-én megkötött, Toyota Corolla 1.6 Comfort típusú, "
        "ABC-123 rendszámú, JTDBT923391234567 alvázszámú gépjárműre vonatkozó adásvételi "
        "szerződésre (a továbbiakban: 'Szerződés'), az alábbiakra hívom fel szíves figyelmét."
      )\
      .gap(6).text("I. A tényállás", bold=True)\
      .text(
        "A gépjármű átvételét követő harmadik napon, 2025. október 18-án észleltem, hogy "
        "hidegindításkor a motorból erős, ritmikus kopogó hang hallható. A jelenség "
        "rendszeresen ismétlődik, és melegedéssel sem szűnik meg teljesen.\n\n"
        "A Miskolci Toyota Kft. szervizét 2025. október 22-én kerestem fel. A szakvélemény "
        "(iktatószám: MSZ-2025/1022) alapján a főtengelycsapágyak olajhézaga a megengedett "
        "maximum közel háromszorosa (0,13–0,14 mm vs. megengedett 0,05 mm), és a hibának "
        "legalább 25 000–35 000 km futásteljesítménye van. A szerviz műszaki véleménye "
        "szerint az eladónak – ha a járművet az elmúlt időszakban vezette – a hidegindítási "
        "zajról tudnia kellett."
      )\
      .gap(6).text("II. Jogi alap", bold=True)\
      .text(
        "A Polgári Törvénykönyvről szóló 2013. évi V. törvény (Ptk.) 6:159. § (1) bekezdése "
        "alapján az eladó kellékszavatossággal tartozik minden olyan hibáért, amely a "
        "teljesítés időpontjában fennállt. A Ptk. 6:162. § (1) bekezdése szerint a "
        "teljesítéstől számított hat hónapon belül felismert hiba esetén vélelmezni kell, "
        "hogy a hiba az átadás időpontjában már fennállt, kivéve, ha e vélelmet az eladó "
        "megdönti.\n\n"
        "Tekintettel arra, hogy az adásvétel 2025. október 15-én, a hiba felfedezése "
        "2025. október 18-án – tehát az átadástól számított 3 napon belül – történt, a "
        "törvényi vélelem egyértelműen fennáll."
      )\
      .gap(6).text("III. Szavatossági igény", bold=True)\
      .text(
        "Felszólítom, hogy jelen felszólítólevél kézhezvételétől számított 15 (tizenöt) napon "
        "belül szíveskedjék az alábbi igények egyikét teljesíteni:\n\n"
        "a) A hiba kijavítása: a főtengelycsapágyak cseréje és az ezzel összefüggő szervizköltség "
        "teljes körű átvállalása; VAGY\n\n"
        "b) Vételárcsökkentés: 480 000 Ft mértékű vételár-visszatérítés, amely a szerviz által "
        "becsült minimális javítási költségnek felel meg.\n\n"
        "Amennyiben a fentiekre a megadott határidőn belül érdemi választ nem kapok, "
        "– a Heves Vármegyei Törvényszéken polgári pert indítok a vételárcsökkentés és a "
        "szavatossági igény érvényesítése iránt, és\n"
        "– az Egri Közjegyző Kamara által kijelölt közjegyző előtt előzetes bizonyítási "
        "eljárást kezdeményezek, különös tekintettel arra, hogy az adásvételi szerződés "
        "tanujaként szereplő Dr. Molnár József (szül.: 1955. február 28.) Parkinson-kórja "
        "előrehaladott stádiuma miatt belátható időn belül elveszítheti nyilatkozattételi "
        "képességét, és vallomásának haladéktalan rögzítése elengedhetetlen."
      )\
      .gap(6).text("IV. Értesítési kötelezettség", bold=True)\
      .text(
        "Ezúton értesítem, hogy az előzetes bizonyítási eljárás megindításáról Önt kézbesítési "
        "megbízott útján vagy postai ajánlott levélben fogom értesíteni. Kérem, hogy a jelen "
        "eljárás befejezéséig szíveskedjék tartózkodási helyét és elérhetőségét változatlanul "
        "fenntartani.\n\n"
        "Eger, 2025. november 3.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\n"
        "Varga István\n\n"
        "Mellékletek:\n"
        "1. sz. melléklet: Miskolci Toyota Kft. szakvélemény (MSZ-2025/1022)\n"
        "2. sz. melléklet: Dr. Fekete Ildikó orvosi igazolás (2025. november 10.)\n"
        "3. sz. melléklet: Adásvételi szerződés másolata (2025. október 15.)"
      )
    pw.save(base / "felszolitolevel_kovacs_peter.pdf")

    print(f"Ügy 1 kész: {base.name}")


# ===========================================================================
# ÜGY 2 – Előzetes bizonyítás, szakértő kirendelése
# Nagy Katalin vs. Fekete Gábor – gépjármű rejtett hiba
# ===========================================================================

def ugy_02():
    base = DOCUMENTS_DIR / "ugy_002_elozetels_biz_szakerto"

    # 1. Adásvételi szerződés – részletes
    pw = pdf(base)
    pw.centered("ADÁSVÉTELI SZERZŐDÉS", 14)\
      .centered("gépjárműre", 12, bold=False)\
      .gap(10).separator()\
      .text(
        "amely létrejött egyrészről:\n\n"
        "Eladó: Fekete Gábor (szül.: Pécs, 1972. szeptember 5.; an.: Horváth Katalin; "
        "személyi igazolvány száma: 654321FG; adóazonosító jel: 7654321098; "
        "lakcím: 7621 Pécs, Király utca 18. II/5.; tel.: +36-30-222-3344)\n\n"
        "másrészről:\n\n"
        "Vevő: Nagy Katalin (szül.: Kaposvár, 1988. január 14.; an.: Németh Julianna; "
        "személyi igazolvány száma: 112233HI; adóazonosító jel: 3456789012; "
        "lakcím: 7400 Kaposvár, Fő utca 32. I/2.; tel.: +36-30-888-2222)\n\n"
        "– a továbbiakban együttesen: 'Felek' – az alulírott napon és helyen, az alábbi feltételek szerint:"
      )\
      .gap(6).text("1. Az adásvétel tárgya", bold=True)\
      .text(
        "Az Eladó eladja, a Vevő megveszi az alábbi gépjárművet (a továbbiakban: 'Jármű'):\n\n"
        "Gyártmány, típus: BMW 320d xDrive (F30)\n"
        "Rendszám: XYZ-456\n"
        "Alvázszám: WBA3A51090F123456\n"
        "Motorszám: N47D20C-987654\n"
        "Évjárat: 2017\n"
        "Szín: fekete metallic (sapphire black)\n"
        "Km-óra állás az átadás időpontjában: 142 800 km\n"
        "Érvényes műszaki vizsga: 2026. október 15.\n"
        "Kötelező felelősségbiztosítás: Allianz Hungária Zrt., kötvényszám: AL-2022-5544321\n\n"
        "Az Eladó az alábbi okmányokat adja át a Vevőnek: forgalmi engedély, törzskönyv (eredeti), "
        "2 pár kulcs (1 hagyományos + 1 tartalék), szervizkönyv (utolsó szerviz: 2025. március, "
        "140 200 km)."
      )\
      .gap(6).text("2. Vételár és fizetési feltételek", bold=True)\
      .text(
        "2.1. A Felek a vételárat 5 800 000 Ft-ban, azaz Ötmillió-nyolcszázezer forintban "
        "állapítják meg.\n\n"
        "2.2. A Vevő a teljes vételárat bankátutalással fizeti meg, legkésőbb a jelen "
        "szerződés aláírásának napján, a következő bankszámlaszámra:\n"
        "Kedvezményezett: Fekete Gábor\n"
        "Bankszámlaszám: 11600006-12345678-00000000 (MBH Bank Nyrt.)\n"
        "Közlemény: BMW 320d XYZ-456 vételár\n\n"
        "2.3. A bankszámlán való jóváírás napjától a jármű tulajdonjoga átszáll a Vevőre. "
        "A felek megállapodnak, hogy a fizikai átadásra az átutalás jóváírásával egyidejűleg kerül sor."
      )\
      .gap(6).text("3. Átadás-átvétel", bold=True)\
      .text(
        "3.1. Az Eladó a Járművet a vételár jóváírásának visszaigazolása után haladéktalanul "
        "átadja a Vevőnek. Az átadás helyszíne: 7621 Pécs, Király utca 18. (Eladó lakcíme).\n\n"
        "3.2. Az átadáskor a Vevő a járművet megtekintette, rövid próbamenetet tett, és az "
        "ezzel kapcsolatos kifogásait az átadás-átvétel időpontjában nem emelte. A km-óra "
        "állás átadáskor: 142 800 km.\n\n"
        "3.3. A kárveszély az átadással száll át a Vevőre."
      )\
      .gap(6).text("4. Szavatosság", bold=True)\
      .text(
        "4.1. Az Eladó szavatol azért, hogy a Jármű az adásvétel időpontjában per- és "
        "tehermentes, harmadik személynek sem zálogjoga, sem elővásárlási joga rajta nincs.\n\n"
        "4.2. Az Eladó kijelenti, hogy a Jármű korábban nem vett részt totálkáros balesetben, "
        "és rejtett karosszéria-javítás tudomása szerint nem történt rajta.\n\n"
        "4.3. A kellékszavatossági igények érvényesítési határideje a Ptk. 6:163. § alapján "
        "2 év, azzal, hogy a Vevőt az átadástól számított 6 hónapon belül felfedezett hibák "
        "esetén a törvényi vélelmet az Eladónak kell megdöntenie.\n\n"
        "4.4. A fenti szavatossági rendelkezések nem érintik a Vevő Fogyasztóvédelmi törvény "
        "szerinti jogait, amennyiben azok alkalmazandók.\n\n"
        "Kelt: Pécs, 2025. szeptember 20.\n\n\n"
        "________________________       ________________________\n"
        "     Fekete Gábor                    Nagy Katalin\n"
        "       (Eladó)                         (Vevő)"
      )
    pw.save(base / "adaveteli_szerzodes_bmw_320d.pdf")

    # 2. Panaszlevél és szavatossági igény – részletes
    pw = pdf(base)
    pw.text(
        "Nagy Katalin\n"
        "7400 Kaposvár, Fő utca 32. I/2.\n"
        "Telefon: +36-30-888-2222\n"
        "E-mail: nagy.katalin@freemail.hu"
      )\
      .gap(10)\
      .text(
        "Fekete Gábor részére\n"
        "7621 Pécs, Király utca 18. II/5.\n\n"
        "Tárgy: Szavatossági igény – BMW 320d xDrive, XYZ-456 rsz.\n"
        "Iktatószám: NK/2025/1014\n"
        "Kelt: Kaposvár, 2025. október 14."
      )\
      .gap(10).centered("PANASZLEVÉL ÉS SZAVATOSSÁGI IGÉNY", 13)\
      .gap(8)\
      .text(
        "Tisztelt Fekete Gábor Úr!\n\n"
        "2025. szeptember 20-án megvásároltam Öntől a BMW 320d xDrive (F30) típusú, XYZ-456 "
        "rendszámú, WBA3A51090F123456 alvázszámú gépjárművet 5 800 000 Ft vételáron. A vételár "
        "megfizetése és az átadás az adásvételi szerződésben foglaltak szerint megtörtént."
      )\
      .gap(6).text("I. A hiba felfedezése és körülményei", bold=True)\
      .text(
        "Az átvételt követő második héten, 2025. október 4-én a járművet normális városi "
        "forgalomban vezetve rendellenes jelenségeket tapasztaltam:\n\n"
        "– A kormányberendezésben teljes kanyarban erős rezgés és húzódás érezhető.\n"
        "– Az első futómű mindkét oldalán lassabb haladáskor (10–30 km/h) kopogó hang hallható, "
        "különösen egyenetlen úton és kanyarban.\n"
        "– Fékezéskor az első jobb keréknél finom pattogó zaj kíséri a lassulást.\n\n"
        "A jelenségek azonnali, rendszeres és visszatérő jelleggel jelentkeztek, ami kizárja a "
        "Vevő általi helytelen használatból eredő okot."
      )\
      .gap(6).text("II. Szerviz-diagnosztika eredménye", bold=True)\
      .text(
        "A Kaposvári BMW Szerviz Kft.-t 2025. október 8-án kerestem fel. A szerviz diagnosztikai "
        "véleménye (iktatószám: KBMW-2025/0887) az alábbi hibákat tárta fel:\n\n"
        "1. Jobb első hajtástengely-csukló (CV joint): a gumiharang felrepedt, kenőzsír "
        "kiszivárgott, a csukló csapágyazása megsérült. Csere szükséges.\n\n"
        "2. Bal első hajtástengely-csukló: korai repedés jelei, megelőző csere javasolt.\n\n"
        "3. Első lengéscsillapítók (bal és jobb egyaránt): az olajszivárgás mértéke 40% "
        "feletti, a csillapítási hatásfok kritikusan alacsony (mért érték a megengedett "
        "minimum alatt). Mindkét egység cseréje indokolt.\n\n"
        "A szerviz műszaki véleménye szerint valamennyi megállapított hiba fokozatos, "
        "hosszabb idő alatt kialakuló kopásos folyamat eredménye, és az adásvétel "
        "időpontjában biztosan fennállt. Becsült javítási összköltség: 320 000 – 450 000 Ft."
      )\
      .gap(6).text("III. Szavatossági igény", bold=True)\
      .text(
        "A Ptk. 6:159. §-a értelmében az Eladó kellékszavatossággal tartozik, mivel a hiba "
        "az átadás időpontjában fennállt. A Ptk. 6:162. § (1) bekezdése alapján a felfedezéstől "
        "(2025. október 4.) az átadásig (2025. szeptember 20.) eltelt idő 14 nap, ami egyértelműen "
        "a 6 hónapos törvényi vélelmi időn belül esik.\n\n"
        "Az igényem: a javítási költség megtérítése, vagy a vételárból 450 000 Ft visszatérítése. "
        "Alternatívaként elfogadható az Eladó által szervezett, teljes körű, dokumentált javítás "
        "márkaszervizben, amelynek elvégzéséről igazolást kérek."
      )\
      .gap(6).text("IV. Határidő és következmények", bold=True)\
      .text(
        "Felszólítom, hogy jelen levél kézhezvételétől számított 8 (nyolc) napon belül "
        "szíveskedjék nyilatkozni a szavatossági igény elismeréséről.\n\n"
        "Amennyiben az előírt határidőn belül írásbeli választ nem kapok, vagy az Ön "
        "válasza az igényt elutasítja, közjegyző előtti előzetes bizonyítási eljárást "
        "kezdeményezek, amelynek célja a jármű jelenlegi műszaki állapotának igazságügyi "
        "gépjárművizsgáló szakértő bevonásával történő közjegyzői okiratba foglalása.\n\n"
        "Kaposvár, 2025. október 14.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\n"
        "Nagy Katalin\n\n"
        "Melléklet: Kaposvári BMW Szerviz Kft. diagnosztikai vélemény (KBMW-2025/0887)"
      )
    pw.save(base / "panaszlevel_fekete_gabornak.pdf")

    # 3. Diagnosztikai vélemény – részletes műszaki
    pw = pdf(base)
    pw.centered("KAPOSVÁRI BMW SZERVIZ KFT.", 13)\
      .centered("Diagnosztikai vélemény – igazságügyi célú megrendelés alapján", 11, bold=False)\
      .gap(6)\
      .text(
        "7400 Kaposvár, Kinizsi utca 4.  |  Tel.: +36-82-444-555  |  Fax: +36-82-444-556\n"
        "Adószám: 23456789-2-14  |  Cg.: 14-09-302456  |  www.kaposvari-bmw.hu"
      )\
      .separator()\
      .text(
        "Iktatószám: KBMW-2025/0887\n"
        "Kelt: 2025. október 8.\n"
        "Megbízó: Nagy Katalin (7400 Kaposvár, Fő utca 32. I/2.)\n"
        "Jármű: BMW 320d xDrive (F30), XYZ-456 rsz., WBA3A51090F123456 alvázszám\n"
        "Vizsgálatot végezte: Fazekas Attila, BMW-minősített szerviz-technikus (okl.: BMW-HU-2016-0234)\n"
        "Vizsgálat helyszíne: Kaposvári BMW Szerviz Kft., 7400 Kaposvár, Kinizsi utca 4."
      )\
      .gap(6).text("I. A vizsgálat előzménye és körülményei", bold=True)\
      .text(
        "Nagy Katalin megbízó 2025. október 7-én telefonon jelezte szervizünknek, hogy az "
        "általa 2025. szeptember 20-án vásárolt BMW 320d xDrive típusú gépjárművén az átvételt "
        "követő két héten belül felfüggesztési és hajtásrendszeri zajok, kormányrezgés "
        "és kopogás jelentkezett. A jármű 2025. október 8-án reggel 8:30-kor érkezett "
        "szervizünkbe saját erőn. A diagnosztikához a megbízó írásbeli beleegyezését adta "
        "a kerekek és a futómű részleges szétszereléséhez."
      )\
      .gap(6).text("II. Elvégzett vizsgálatok", bold=True)\
      .text(
        "1. Elektronikus diagnosztika (BMW ISTA rendszer): Nem regisztrált aktív hibakódot "
        "a futóműben, az ABS- és DSC-rendszerek rendben. Ez összhangban van azzal, hogy "
        "a hibák mechanikai jellegűek, nem elektronikusak.\n\n"
        "2. Kerékemelős vizsgálat – jobb első kerék:\n"
        "   – A hajtástengely-csukló (CV joint) gumiharangja középen felhasadt, a kenőzsír "
        "részben kifolyt. A csuklóban érezhető holtjáték, kézzel megmozdítható. "
        "Megmért holtjáték: 2,1°. Gyári megengedett max.: 0,5°.\n"
        "   – A lengéscsillapító rúdja az alsó harmadban olajos. Manuális lenyomásos "
        "teszt: a lökethossz 35%-kal csökkent (gyári 220 mm helyett 143 mm).\n\n"
        "3. Kerékemelős vizsgálat – bal első kerék:\n"
        "   – A hajtástengely-csukló gumiharangja felületén mikrorepedések láthatók, "
        "szivárgás nem észlelhető, de a kopás előrehaladott stádiuma miatt megelőző "
        "csere indokolt.\n"
        "   – A lengéscsillapító: olajszivárgás 42%, csere szükséges.\n\n"
        "4. Kormányrendszer vizsgálata:\n"
        "   – A jobb oldali összekötőrúd (tie-rod end) gumiperselye elöregedett, "
        "kézzel érezhető játék a csuklásnál. Javasolt csere."
      )\
      .gap(6).text("III. Megállapítások – a hiba keletkezési ideje", bold=True)\
      .text(
        "a) A CV joint gumiharang anyagának fáradása és a kenőzsír-veszteség mértéke "
        "alapján a sérülés legalább 8 000 – 15 000 km-rel korábban kezdődött. Ez azt "
        "jelenti, hogy a gumiharang az adásvétel időpontján (142 800 km) legkésőbb "
        "kb. 128 000 – 135 000 km-nél már sérült volt.\n\n"
        "b) A lengéscsillapítók olajveszteség-mértéke szintén fokozatosan alakult ki; "
        "a jelenlegi 40-42%-os veszteség nem keletkezhetett 14 nap alatt. Az ilyen "
        "mértékű szivárgás jellemzően 1–2 éves folyamatos kopás eredménye.\n\n"
        "c) Mindkét hiba könnyen érzékelhető lett volna az előző tulajdonos számára "
        "rendszeres vezetés közben: kopogás, kormányrezgés, egyenetlen fékezés."
      )\
      .gap(6).text("IV. Javítási költségbecslés", bold=True)\
      .text(
        "Jobb CV joint csere (OEM alkatrész + munkadíj): 85 000 – 110 000 Ft\n"
        "Bal CV joint csere (megelőző, OEM): 80 000 – 105 000 Ft\n"
        "Első lengéscsillapítók (2 db, OEM + munkadíj): 110 000 – 160 000 Ft\n"
        "Összekötőrúd végek cseréje (2 db + futómű-beállítás): 55 000 – 75 000 Ft\n"
        "Összesen (ÁFÁ-val): 330 000 – 450 000 Ft\n\n"
        "Megjegyzés: az alkatrészárak OEM (gyári) minőségre vonatkoznak. Utángyártott "
        "alkatrészekkel a költség 20–30%-kal csökkenthető, de BMW F30 esetén ez nem javasolt."
      )\
      .gap(6).text("V. Aláírás", bold=True)\
      .text(
        "Jelen diagnosztikai véleményt szakmai lelkiismeretnek megfelelően, a valóságnak "
        "megfelelő tartalommal állítottam ki.\n\n"
        "Kaposvár, 2025. október 8.\n\n\n"
        "________________________\n"
        "Fazekas Attila\n"
        "BMW-minősített szerviz-technikus, műszaki vezető\n"
        "Oklevélszám: BMW-HU-2016-0234\n"
        "P.H."
      )
    pw.save(base / "diagnosztikai_velemeny_bmw.pdf")

    # 4. Elutasító válasz – részletes, jogi érvekkel
    pw = pdf(base)
    pw.text(
        "Fekete Gábor\n"
        "7621 Pécs, Király utca 18. II/5.\n"
        "Tel.: +36-30-222-3344"
      )\
      .gap(10)\
      .text(
        "Nagy Katalin részére\n"
        "7400 Kaposvár, Fő utca 32. I/2.\n\n"
        "Tárgy: Válasz szavatossági igényre – BMW 320d xDrive, XYZ-456 rsz.\n"
        "Hivatkozás: NK/2025/1014 ikt. sz. levél\n"
        "Kelt: Pécs, 2025. október 22."
      )\
      .gap(10).centered("VÁLASZLEVÉL – SZAVATOSSÁGI IGÉNY ELUTASÍTÁSA", 13)\
      .gap(8)\
      .text(
        "Tisztelt Nagy Katalin Asszony!\n\n"
        "2025. október 14-én kelt, NK/2025/1014 iktatószámú levelét, amelyben a BMW 320d "
        "xDrive típusú, XYZ-456 rendszámú gépjárművel kapcsolatban szavatossági igényt "
        "terjeszt elő, megkaptam és megvizsgáltam. Álláspontom az alábbi."
      )\
      .gap(6).text("I. Az igény el nem ismerésének indoka", bold=True)\
      .text(
        "Az adásvétel napján, 2025. szeptember 20-án az Ön által idézett hibák egyike sem "
        "volt érzékelhető. A jármű átadásakor Ön próbamenetet tett, amelynek során kifogást "
        "nem emelt; az adásvételi szerződésben az állapottal kapcsolatos észrevételt nem "
        "rögzített.\n\n"
        "A szerviz véleményének azon megállapítását, miszerint a hibák az adásvétel "
        "időpontjában fennálltak, vitatom. A CV joint gumiharang esetében az adásvétel "
        "előtt elvégzett utolsó szerviz (2025. március, 140 200 km) a futóművet "
        "megvizsgálta, és hibát nem talált – erre a szervizkönyv másolatát mellékelem. "
        "Az adásvétel és a hiba bejelentése közötti 14 napban Önnek módja volt a járművet "
        "olyan körülmények között is használni, amelyek a CV joint károsodását okozhatták "
        "(pl. mélyebb sáv, közúti bordák, erőteljes kanyar).\n\n"
        "Fenntartom, hogy a diagnosztikai vélemény a szerviz megbízott által, a Vevő "
        "érdekében készült, és annak pártatlanságát nem tekintem biztosítottnak."
      )\
      .gap(6).text("II. Jogi álláspontom", bold=True)\
      .text(
        "A Ptk. 6:162. § (1) bekezdése értelmében ugyan fennáll a törvényi vélelem, azonban "
        "a 6:162. § (2) bekezdése alapján ez a vélelem megdönthető, ha az Eladó bizonyítja, "
        "hogy a hiba a teljesítés időpontjában még nem állt fenn. A csatolt szervizkönyv "
        "másolata és a 2025. márciusi vizsgálat eredménye éppen ezt támasztja alá.\n\n"
        "Annak érdekében, hogy a jármű valós műszaki állapota független, pártatlan szakértő "
        "bevonásával tisztázható legyen, nem zárkózom el egy független igazságügyi "
        "gépjármű-vizsgáló szakértő megkeresésétől. Kész vagyok egy mindkét fél által "
        "elfogadott szakértő közös kijelölésére.\n\n"
        "Azonban a jelenlegi, egyoldalúan megrendelt szerviz-vélemény alapján a szavatossági "
        "igény elismerésére nem vagyok hajlandó."
      )\
      .gap(6).text("III. Ajánlat", bold=True)\
      .text(
        "Amennyiben Ön is elfogadhatónak tartja, javaslatom: közösen jelöljük ki a "
        "Somogy Vármegyei Igazságügyi Szakértői Kamara által nyilvántartott, gépjármű "
        "szaktárgyú igazságügyi szakértőt, akinek véleménye mindkét félre nézve irányadó "
        "lenne. A szakértői díjat – az általa megállapított felelős arányában – az a fél "
        "viselje, akinek javára a vélemény nem szól.\n\n"
        "Kérem, jelezze 8 napon belül, hogy elfogadja-e ezt az ajánlatot.\n\n"
        "Pécs, 2025. október 22.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\n"
        "Fekete Gábor\n\n"
        "Melléklet: 2025. márciusi BMW szerviz-könyv bejegyzés másolata"
      )
    pw.save(base / "elutasito_valasz_fekete_gabor.pdf")

    print(f"Ügy 2 kész: {base.name}")


# ===========================================================================
# ÜGY 3 – Közjegyző kizárása iránti kérelem
# Tóth Erzsébet vs. Szabó László – hagyatéki eljárás
# ===========================================================================

def ugy_03():
    base = DOCUMENTS_DIR / "ugy_003_kozjegyzo_kizarasa"

    # 1. Közvetítői eljárás lezáró okirata – részletes
    pw = pdf(base)
    pw.centered("KÖZVETÍTŐI ELJÁRÁS LEZÁRÓ OKIRATA", 13)\
      .centered("(eredménytelen eljárás)", 11, bold=False)\
      .gap(8).separator()\
      .gap(4)\
      .text(
        "amely létrejött az alábbi felek között:\n\n"
        "1. fél: Tóth Erzsébet (szül.: Győr, 1963. május 7.; an.: Papp Mária; "
        "személyi ig. szám: 112233TE; lakcím: 9021 Győr, Baross Gábor utca 14. III/9.; "
        "tel.: +36-96-555-7890)\n\n"
        "2. fél: Szabó László (szül.: Győr, 1960. február 19.; an.: Varga Ilona; "
        "személyi ig. szám: 445566SL; lakcím: 9025 Győr, Árpád út 88. I/4.; "
        "tel.: +36-96-444-6677)\n\n"
        "Közvetítő: Dr. Balogh Mária ügyvéd-közvetítő\n"
        "(KSZB lajstromszám: K-2019-0345; ügyvédi kamarai szám: GYR-2004-0112; "
        "iroda: 9021 Győr, Czuczor Gergely utca 6.; tel.: +36-96-333-1122)"
      )\
      .gap(6).text("Az eljárás tárgya és előzményei:", bold=True)\
      .text(
        "Az eljárás tárgya a néhai Tóth Béla (szül.: Győr, 1935. január 12.; elhunyt: "
        "2024. március 3.; utolsó állandó lakcím: 9021 Győr, Baross Gábor utca 14.) "
        "hagyatékával kapcsolatos vagyonmegosztási vita.\n\n"
        "Tóth Béla végrendelet nélkül hunyt el. Törvényes örökösei: Tóth Erzsébet "
        "(leánya) és Szabó László (élettársi viszonyban élt az elhunyttal több mint "
        "20 éven keresztül, azonban a bejegyzett élettársi kapcsolat a hagyatéki "
        "leltár szerint kérdéses). A hagyaték legjelentősebb vagyontárgya az elhunyt "
        "tulajdonát képező, 9021 Győr, Baross Gábor utca 14. szám alatti ingatlan "
        "(hrsz.: 5678/A, becsült forgalmi értéke: 42 000 000 Ft)."
      )\
      .gap(6).text("Az ülések időpontjai és tartalma:", bold=True)\
      .text(
        "1. ülés: 2024. szeptember 10.\n"
        "Megjelentek: mindkét fél személyesen, jogi képviselő nélkül.\n"
        "Tárgyalt kérdések: Tóth Béla hagyatékának köre, az ingatlan és ingóságok leltározása, "
        "Szabó László élettársi státuszának kérdése, az ingatlan fenntartásához való hozzájárulás. "
        "Megállapodás: nem született.\n\n"
        "2. ülés: 2024. október 8.\n"
        "Megjelentek: Tóth Erzsébet személyesen; Szabó László Dr. Fekete Sándor ügyvéddel.\n"
        "Tárgyalt kérdések: Tóth Erzsébet kizárólagos öröklésen alapuló igénye; Szabó László "
        "20 éves együttélésre és közös vagyongyarapodásra alapított igénye; ideiglenes vagyonkezelési "
        "megállapodás lehetősége. Megállapodás: nem született.\n\n"
        "3. ülés: 2024. november 5.\n"
        "Megjelentek: mindkét fél jogi képviselővel.\n"
        "Tárgyalt kérdések: kompromisszumos vételár-megosztás lehetősége; az ingatlan értékesítése "
        "és bevétel megosztása. A felek pozíciói kibékíthetetlenül ellentétesek maradtak."
      )\
      .gap(6).text("Az eljárás eredménye:", bold=True)\
      .text(
        "A felek a közvetítői eljárás során nem jutottak megállapodásra. A közvetítői eljárás "
        "2024. november 5-én eredménytelenül zárult.\n\n"
        "Jelen okirat igazolja, hogy a közvetítői eljárás a közvetítésről szóló 2002. évi "
        "LV. törvény (Kvtv.) rendelkezéseinek megfelelően folyt le.\n\n"
        "Az eljárás során közölt valamennyi nyilatkozat, információ és dokumentum bizalmas; "
        "a közvetítő ezeket az eljárás lezárulta után sem hozhatja nyilvánosságra, és azokat "
        "semmilyen más eljárásban sem használhatja fel (Kvtv. 25. §).\n\n"
        "Győr, 2024. november 5.\n\n\n"
        "________________________       ________________________\n"
        "   Tóth Erzsébet                    Szabó László\n"
        "      (1. fél)                         (2. fél)\n\n\n"
        "________________________\n"
        "   Dr. Balogh Mária\n"
        "   ügyvéd-közvetítő\n"
        "   KSZB lajstromszám: K-2019-0345\n"
        "   P.H."
      )
    pw.save(base / "kozvetitoi_eljaras_megallap_2024.pdf")

    # 2. Hagyatékátadó végzés – részletes
    pw = pdf(base)
    pw.centered("DR. BALOGH MÁRIA KÖZJEGYZŐ", 12)\
      .centered("9021 Győr, Czuczor Gergely utca 6.", 11, bold=False)\
      .centered("Tel.: +36-96-333-1122  |  Fax: +36-96-333-1123", 11, bold=False)\
      .gap(8)\
      .centered("ELJÁRÁST MEGINDÍTÓ VÉGZÉS", 14)\
      .gap(4)\
      .text("Ügyszám: KJZ-GYŐR-2025/0123")\
      .separator()\
      .text(
        "A Győr-Moson-Sopron Vármegyei Területi Közjegyzői Kamara által hagyatéki ügyek "
        "lefolytatására kijelölt Dr. Balogh Mária közjegyző a néhai Tóth Béla "
        "(szül.: Győr, 1935. január 12.; anyja neve: Kovács Ilona; elh.: 2024. március 3.; "
        "utolsó állandó lakcím: 9021 Győr, Baross Gábor utca 14.; TAJ: 987 654 321) "
        "hagyatéka tárgyában – a hagyatéki eljárásról szóló 2010. évi XXXVIII. törvény "
        "(Hetv.) és a közjegyzőkről szóló 1991. évi XLI. törvény (Ktv.) alapján – "
        "az alábbi végzést hozza:"
      )\
      .gap(6).text("I. Megállapítások", bold=True)\
      .text(
        "1. Az elhunyt halálát a Győri Anyakönyvi Hivatal 2024. március 8-i anyakönyvi "
        "kivonata igazolja (anyakönyvi szám: GYR-2024-1234).\n\n"
        "2. A hagyatéki leltárt a Győr-Moson-Sopron Vármegyei Kormányhivatal Győri "
        "Járási Hivatal készítette el és adta át (leltár száma: GYR-JÁR-2024/5678). "
        "A leltár szerinti hagyatéki vagyon:\n"
        "   – Ingatlan: 9021 Győr, Baross Gábor utca 14. (hrsz.: 5678/A), természetben: "
        "65 m² lakóingatlan, forgalmi értéke: becsülten 42 000 000 Ft.\n"
        "   – Bankszámla: OTP Bank Nyrt., folyószámla, egyenleg: 1 246 800 Ft.\n"
        "   – Ingóságok: bútorok, háztartási eszközök (becsült értéke: 800 000 Ft).\n\n"
        "3. Az elhunyt végrendeletet nem hagyott; az örökösök körét a törvényes öröklés "
        "szabályai alapján kell meghatározni.\n\n"
        "4. A feltételezett örökösök:\n"
        "   – Tóth Erzsébet (leánya; szül.: Győr, 1963. május 7.)\n"
        "   – Szabó László: az elhunyttal több mint 20 éven át élettársi kapcsolatban élt; "
        "bejegyzett élettársi kapcsolat nem áll fenn, de az élettársi viszony ténye és "
        "annak jogkövetkezményei (Ptk. 6:515. § és köv. §) bizonyítást igényelnek."
      )\
      .gap(6).text("II. Rendelkező rész – VÉGZÉS", bold=True)\
      .text(
        "A közjegyző a hagyatéki eljárást a KJZ-GYŐR-2025/0123 ügyszámon megindítja.\n\n"
        "A hagyatéki tárgyalás időpontja: 2025. március 12., 10:00 óra.\n"
        "Helyszín: Dr. Balogh Mária közjegyző irodája, 9021 Győr, Czuczor Gergely utca 6.\n\n"
        "Megjelenésre kötelezottek – személyesen vagy jogi képviselő útján:\n"
        "   1. Tóth Erzsébet (feltételezett örökös)\n"
        "   2. Szabó László (feltételezett örökös / élettársi igénnyel)\n\n"
        "Becsatolandó iratok legkésőbb 2025. március 5-ig:\n"
        "   – születési anyakönyvi kivonatok\n"
        "   – az elhunyttal való rokoni kapcsolatot igazoló okiratok\n"
        "   – Szabó László esetén: élettársi kapcsolat fennállását igazoló bizonyítékok "
        "(pl. közös lakcím, közös vásárlások, tanúnyilatkozatok)\n\n"
        "Győr, 2025. február 3.\n\n\n"
        "________________________\n"
        "Dr. Balogh Mária\n"
        "közjegyző\n"
        "Ügyszám: KJZ-GYŐR-2025/0123\n"
        "P.H."
      )
    pw.save(base / "hagyateki_atado_vegzes_kjz_2025_0123.pdf")

    # 3. Meghatalmazás – részletes, teljes körű
    pw = pdf(base)
    pw.centered("ÜGYVÉDI MEGHATALMAZÁS", 14)\
      .gap(10).separator()\
      .gap(8)\
      .text(
        "Alulírott Tóth Erzsébet\n"
        "(szül.: Győr, 1963. május 7.; anyja neve: Papp Mária;\n"
        "személyi igazolvány száma: 112233TE; adóazonosító jele: 2345678901;\n"
        "lakcím: 9021 Győr, Baross Gábor utca 14. III/9.;\n"
        "tel.: +36-96-555-7890; e-mail: toth.erzsebet@gmail.com)\n\n"
        "– a továbbiakban: Meghatalmazó –\n\n"
        "ezennel teljes körűen meghatalmazom\n\n"
        "Dr. Kelemen Csaba ügyvédet\n"
        "(kamarai nyilvántartási szám: GY-2010-0789;\n"
        "irodacím: 9022 Győr, Arany János utca 10.;\n"
        "tel.: +36-96-444-2233; e-mail: dr.kelemen.csaba@ugyved.hu)\n\n"
        "– a továbbiakban: Meghatalmazott –"
      )\
      .gap(6).text("az alábbi eljárásokban és cselekmények elvégzésére:", bold=True)\
      .text(
        "1. A KJZ-GYŐR-2025/0123 ügyszámú hagyatéki eljárásban (néhai Tóth Béla hagyatéka, "
        "közjegyző: Dr. Balogh Mária, 9021 Győr, Czuczor Gergely utca 6.) a Meghatalmazó "
        "nevében és képviseletében eljárni, beleértve:\n"
        "   a) a hagyatéki tárgyaláson megjelenni és nyilatkozatokat tenni;\n"
        "   b) iratokat átvenni és benyújtani;\n"
        "   c) örökösödési igényeket előterjeszteni, azokat indokolni és bizonyítani;\n"
        "   d) jogorvoslattal élni (fellebbezés, felülvizsgálat) és jogorvoslati eljárásban részt venni;\n"
        "   e) az eljárás bármely szakaszában egyezséget kötni, azzal, hogy ingatlanra "
        "vonatkozó, 5 000 000 Ft-ot meghaladó értékű kötelezettségvállaláshoz a Meghatalmazó "
        "előzetes írásbeli hozzájárulása szükséges.\n\n"
        "2. A közjegyző kizárása iránti indítvány (Ktv. 21. § alapján) benyújtásában, "
        "és az ezzel összefüggő eljárási cselekményekben.\n\n"
        "3. Szükség esetén más hatóságok, bíróságok előtt is eljárni (Győri Járásbíróság, "
        "Győri Törvényszék), amennyiben a hagyatéki üggyel összefüggő peres vagy "
        "nemperes eljárás indul.\n\n"
        "4. A Meghatalmazott alvállalkozót (segéd, irodai alkalmazott) is igénybe vehet "
        "az eljárási cselekmények elvégzéséhez."
      )\
      .gap(6).text("A meghatalmazás időbeli hatálya:", bold=True)\
      .text(
        "Jelen meghatalmazás a KJZ-GYŐR-2025/0123 ügyszámú hagyatéki eljárás – és az azzal "
        "összefüggésben indított bármely más eljárás – jogerős befejezéséig érvényes. "
        "A meghatalmazást a Meghatalmazó írásban bármikor visszavonhatja; a visszavonás "
        "hatályossá válik az arról való értesítés kézhezvételével.\n\n"
        "Jelen meghatalmazás közokiratba foglalása nem szükséges; peres eljárásban "
        "ellenjegyzett ügyvédi meghatalmazásként elegendő.\n\n"
        "Győr, 2025. február 15.\n\n\n\n"
        "________________________\n"
        "Tóth Erzsébet\n"
        "(meghatalmazó)\n\n\n"
        "Ellenjegyezte:\n\n\n"
        "________________________\n"
        "Dr. Kelemen Csaba\n"
        "ügyvéd\n"
        "Kamarai szám: GY-2010-0789\n"
        "P.H."
      )
    pw.save(base / "meghatalmazas_dr_kelemen_csaba.pdf")

    # 4. Kizárási indítvány – részletes, jogi hivatkozásokkal
    pw = pdf(base)
    pw.text(
        "Dr. Kelemen Csaba ügyvéd\n"
        "9022 Győr, Arany János utca 10.\n"
        "Kamarai szám: GY-2010-0789\n"
        "Tel.: +36-96-444-2233\n"
        "E-mail: dr.kelemen.csaba@ugyved.hu\n\n"
        "Meghatalmazó: Tóth Erzsébet (9021 Győr, Baross Gábor utca 14. III/9.)"
      )\
      .gap(10)\
      .text(
        "Dr. Balogh Mária közjegyző részére\n"
        "9021 Győr, Czuczor Gergely utca 6.\n\n"
        "Ügyszám: KJZ-GYŐR-2025/0123\n"
        "Tárgy: Kizárási indítvány – Dr. Balogh Mária közjegyző ellen\n"
        "Kelt: Győr, 2025. február 17."
      )\
      .gap(10).centered("KIZÁRÁSI INDÍTVÁNY", 14)\
      .gap(8)\
      .text(
        "A KJZ-GYŐR-2025/0123 ügyszámú hagyatéki eljárásban – amelyben Tóth Erzsébet "
        "(9021 Győr, Baross Gábor utca 14. III/9.) az örökös – a Meghatalmazó nevében "
        "eljárva az alábbiakat terjesztem elő."
      )\
      .gap(6).text("I. A kizárás alapjául szolgáló tényállás", bold=True)\
      .text(
        "Dr. Balogh Mária közjegyző – akit a Győr-Moson-Sopron Vármegyei Területi "
        "Közjegyzői Kamara a KJZ-GYŐR-2025/0123 sz. hagyatéki eljárás lefolytatásával "
        "megbízott – 2024-ben ügyvéd-közvetítőként részt vett ugyanazon hagyatékkal "
        "kapcsolatos közvetítői eljárásban (KSZB lajstromszám: K-2019-0345).\n\n"
        "A közvetítői eljárás 2024. szeptember 10. és 2024. november 5. között három ülésen "
        "folyt le. Az üléseken Dr. Balogh Mária részletes, bizalmas tájékoztatást kapott "
        "mindkét fél vagyoni helyzetéről, igényeiről, érvelési stratégiájáról és azon "
        "személyes körülményeikről, amelyeket a felek kizárólag a közvetítői eljárás "
        "keretében osztottak meg.\n\n"
        "A közvetítői eljárás – ahogyan ezt a csatolt lezáró okirat (2024. november 5.) "
        "igazolja – eredménytelenül zárult."
      )\
      .gap(6).text("II. A kizárás jogi alapja", bold=True)\
      .text(
        "A közjegyzőkről szóló 1991. évi XLI. törvény (Ktv.) 21. § (1) bekezdése szerint:\n\n"
        "'A közjegyző az ügytől köteles magát kizárni, ha [...] e) az ügyben más "
        "minőségben, így különösen bíróként, ügyészként, ügyvédként, közvetítőként vagy "
        "szakértőként már eljárt.'\n\n"
        "Dr. Balogh Mária 2024 szeptembere és novembere között ügyvéd-közvetítőként "
        "járt el abban az ügyben, amelynek hagyatéki eljárásáért most közjegyzőként "
        "felelős. A törvény szövege szerint ez kötelező kizárási ok – nem mérlegelési "
        "kérdés, hanem törvényi kötelezettség.\n\n"
        "A közvetítői eljárás és a hagyatéki eljárás tárgya azonos: néhai Tóth Béla "
        "(szül.: Győr, 1935. január 12.; elhunyt: 2024. március 3.) hagyatéka, "
        "különösen a 9021 Győr, Baross Gábor utca 14. szám alatti ingatlan "
        "megosztásának kérdése."
      )\
      .gap(6).text("III. Az összeférhetetlenség anyagi jogi következménye", bold=True)\
      .text(
        "A Kvtv. 25. §-a értelmében a közvetítői eljárás során az eljárással összefüggésben "
        "tudomásra jutott tény, körülmény, nyilatkozat és okirat bizalmas; ezek más "
        "eljárásban nem használhatók fel. Dr. Balogh Mária az eljárás során mindkét "
        "fél belső érvelési stratégiájáról, vagyoni helyzetéről és igényeinek "
        "korlátairól részletes ismereteket szerzett.\n\n"
        "E körülmény a pártatlan, tárgyilagos közjegyzői eljárás látszatát is sérti, "
        "nemcsak annak tényleges megvalósíthatóságát. Az Európai Emberi Jogi Egyezmény "
        "6. cikke (tisztességes eljáráshoz való jog) alapján a pártatlanság látszatának "
        "hiánya önmagában elegendő az elfogultság megállapításához."
      )\
      .gap(6).text("IV. Kérelem", bold=True)\
      .text(
        "Mindezek alapján kérem, hogy Dr. Balogh Mária közjegyző:\n\n"
        "1. a Ktv. 21. § (1) bekezdés e) pontja alapján a KJZ-GYŐR-2025/0123 ügyszámú "
        "hagyatéki eljárásból magát kizárja;\n\n"
        "2. az ügyet haladéktalanul jelezze a Győr-Moson-Sopron Vármegyei Területi "
        "Közjegyzői Kamarának, amely a Ktv. 21. § (3) bekezdése alapján egy másik "
        "közjegyzőt jelöl ki az eljárás folytatására;\n\n"
        "3. az eljárás során keletkezett valamennyi iratot az újonnan kijelölt "
        "közjegyzőnek adja át.\n\n"
        "Győr, 2025. február 17.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\n"
        "Dr. Kelemen Csaba\n"
        "ügyvéd (kamarai szám: GY-2010-0789)\n"
        "Tóth Erzsébet képviseletében\n\n"
        "Mellékletek:\n"
        "1. sz. melléklet: Közvetítői eljárás lezáró okirata (2024. november 5.)\n"
        "2. sz. melléklet: Tóth Erzsébet meghatalmazása (2025. február 15.)\n"
        "3. sz. melléklet: Hagyatékátadó végzés másolata (KJZ-GYŐR-2025/0123)"
      )
    pw.save(base / "kizarasi_indítvany_toth_erzsebet.pdf")

    print(f"Ügy 3 kész: {base.name}")


# ===========================================================================
# ÜGY 4 – Ellenfél nyilatkozata (törvényes akadály)
# Horváth Béla vs. Simon Nóra – ingatlanvita
# ===========================================================================

def ugy_04():
    base = DOCUMENTS_DIR / "ugy_004_elozetes_biz_ellenfel_akadaly"

    pw = pdf(base)
    pw.centered("KERESETLEVÉL", 14)\
      .gap(4)\
      .text(
        "Budai Törvényszék részére\n1395 Budapest, Pf. 400.\n\n"
        "Felperes: Horváth Béla (szül.: Budapest, 1970. október 20.; an.: Kiss Katalin;\n"
        "lakcím: 1025 Budapest, Törökvész út 34. II/6.)\n"
        "képviseli: Dr. Farkas Tibor ügyvéd (1051 Budapest, Vörösmarty tér 5.)\n\n"
        "Alperes: Simon Nóra (szül.: Budapest, 1975. december 8.; an.: Lukács Éva;\n"
        "lakcím: 1023 Budapest, Lajos utca 12. III/14.)\n\n"
        "Pertárgy értéke: 18 500 000 Ft\nBenyújtás napja: 2025. szeptember 2."
      )\
      .gap(4).text("Kérelem:", bold=True)\
      .text(
        "Felperes kéri a Budai Törvényszéket, hogy kötelezze az alperest az 1023 Budapest, "
        "Lajos utca 12. III/14. sz. ingatlan (hrsz.: 14567/3/A) fele részének természetbeni "
        "kiadására, vagy ennek lehetetlenülése esetén 9 250 000 Ft megváltási díj megfizetésére."
      )\
      .gap(4).text("Tényállás:", bold=True)\
      .text(
        "Felperes és alperes 2019–2024 között élettársi kapcsolatban éltek. Együtt vásárolták "
        "meg az ingatlant 2021-ben, azonban a tulajdoni lapon kizárólag alperes neve szerepel. "
        "Felperes az ingatlan vételárához 9 250 000 Ft-tal járult hozzá, amit banki "
        "utalásokkal igazol.\n\n"
        "Budapest, 2025. szeptember 2.\n\n\n"
        "________________________\nDr. Farkas Tibor\n(felperes képviselője)"
      )
    pw.save(base / "keresetlevel_horvath_bela_p12345_2025.pdf")

    pw = pdf(base)
    pw.centered("BUDAI TÖRVÉNYSZÉK", 13)\
      .centered("Perindítási értesítő", 12, bold=False)\
      .gap(6).text("Ügyiratszám: P.12345/2025/1.")\
      .separator()\
      .text(
        "Simon Nóra\n1023 Budapest, Lajos utca 12. III/14.\n\n"
        "Értesítem, hogy Horváth Béla felperes Ön ellen P.12345/2025 ügyszámon polgári pert "
        "indított a Budai Törvényszéken ingatlan természetbeni megosztása tárgyában.\n\n"
        "Kérem, hogy az értesítés kézhezvételétől számított 30 napon belül ellenkérelmet "
        "szíveskedjék benyújtani.\n\n"
        "Budapest, 2025. szeptember 15.\n\n\n"
        "________________________\nDr. Újvári Péter\ntanácsvezető bíró\nP.H."
      )
    pw.save(base / "birosagi_perindítasi_ertesíto_p12345.pdf")

    pw = pdf(base)
    pw.centered("DR. VÁSÁRHELYI ANDREA KÖZJEGYZŐ", 13)\
      .centered("Közjegyzői értesítő", 12, bold=False)\
      .gap(4).text("1054 Budapest, Hold utca 4.\nÜgyszám: KJZ-BP-2025/2210")\
      .separator()\
      .text(
        "Simon Nóra\n1023 Budapest, Lajos utca 12. III/14.\n\n"
        "Értesítem, hogy Horváth Béla kérelmező a KJZ-BP-2025/2210 sz. eljárásban előzetes "
        "bizonyítás iránt kérelmet terjesztett elő az 1023 Budapest, Lajos utca 12. III/14. "
        "sz. ingatlan műszaki állapotának rögzítése céljából (szakértői szemle).\n\n"
        "Az eljárással kapcsolatban Önt, mint kérelmezetttet, felszólítom, hogy jelen értesítés "
        "kézhezvételétől számított 8 napon belül nyilatkozzék arról, hogy az előzetes bizonyítás "
        "lefolytatásának törvényes akadályát látja-e.\n\n"
        "Budapest, 2025. október 5.\n\n\n"
        "________________________\nDr. Vásárhelyi Andrea\nközjegyző\nP.H."
      )
    pw.save(base / "kozjegyzoi_ertesito_kjz_bp_2025_2210.pdf")

    pw = pdf(base)
    pw.text(
        "Dr. Márton Zsófia ügyvéd\n"
        "1023 Budapest, Margit körút 22. II/8.\n"
        "Kamarai szám: BP-2015-1122\nTel.: +36-1-234-5678"
      )\
      .gap(8)\
      .text(
        "Dr. Vásárhelyi Andrea közjegyző részére\n"
        "1054 Budapest, Hold utca 4.\n"
        "Ügyszám: KJZ-BP-2025/2210"
      )\
      .gap(8).centered("NYILATKOZAT – TÖRVÉNYES AKADÁLY FENNÁLL", 13)\
      .gap(4)\
      .text(
        "Tisztelt Dr. Vásárhelyi Andrea Közjegyző Asszony!\n\n"
        "Simon Nóra megbízásából eljárva, a KJZ-BP-2025/2210 ügyszámú előzetes bizonyítási "
        "eljárással kapcsolatban az alábbiakra hívom fel a Tisztelt Közjegyző figyelmét.\n\n"
        "A kérelmező, Horváth Béla, az üggyel összefüggő polgári pert indított a Budai "
        "Törvényszéken P.12345/2025 ügyszámon, amelyről a bírósági perindítási értesítőt "
        "másolatban csatolom.\n\n"
        "A polgári perrendtartásról szóló 2016. évi CXXX. törvény (Pp.) 337. § alapján, "
        "ha az üggyel kapcsolatban polgári per van folyamatban, az előzetes bizonyítás "
        "lefolytatásának törvényes akadálya áll fenn. A Kjnp. 17. § értelmében a közjegyző "
        "az akadály fennállása esetén a kérelmet elutasítja.\n\n"
        "Kérem, szíveskedjék az előzetes bizonyítás iránti kérelmet elutasítani.\n\n"
        "Budapest, 2025. október 13.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\n"
        "Dr. Márton Zsófia\n(Simon Nóra képviselője)"
      )
    pw.save(base / "nyilatkozat_per_folyamatban_simon_nora.pdf")

    print(f"Ügy 4 kész: {base.name}")


# ===========================================================================
# ÜGY 5 – Ellenfél beleegyezik
# Kis Tamás vs. Németh Andrea – gépjármű vizsgálat
# ===========================================================================

def ugy_05():
    base = DOCUMENTS_DIR / "ugy_005_elozetes_biz_ellenfel_beleegyezik"

    pw = pdf(base)
    pw.centered("ADÁSVÉTELI SZERZŐDÉS – GÉPJÁRMŰ", 13)\
      .gap(6)\
      .text(
        "Eladó: Németh Andrea (szül.: Debrecen, 1980. április 3.; an.: Bodnár Klára;\n"
        "lakcím: 4024 Debrecen, Piac utca 55. II/10.)\n\n"
        "Vevő: Kis Tamás (szül.: Nyíregyháza, 1990. július 22.; an.: Oláh Mária;\n"
        "lakcím: 4400 Nyíregyháza, Dózsa György utca 8. I/3.)\n\n"
        "Tárgy: Ford Focus 1.5 EcoBoost\nRendszám: DEF-789\n"
        "Alvázszám: WF0DXXGCDDHS12345\nÉvjárat: 2018 | Szín: kék | Km: 98 500 km\n\n"
        "Vételár: 3 200 000 Ft – átutalt 2025. augusztus 5-én.\n\n"
        "Az Eladó szavatol a jármű tehermentességéért és jó műszaki állapotáért.\n\n"
        "Kelt: Debrecen, 2025. augusztus 5.\n\n\n"
        "________________________       ________________________\n"
        "    Németh Andrea                    Kis Tamás\n"
        "      (Eladó)                          (Vevő)"
      )
    pw.save(base / "adaveteli_szerzodes_ford_focus.pdf")

    pw = pdf(base)
    pw.text("Kis Tamás\n4400 Nyíregyháza, Dózsa György utca 8. I/3.\nTelefon: +36-42-333-1100")\
      .gap(8).text("Dr. Pásztor Balázs közjegyző részére\n4024 Debrecen, Simonffy utca 4.")\
      .gap(8).centered("ELŐZETES BIZONYÍTÁS IRÁNTI KÉRELEM", 13)\
      .gap(4)\
      .text(
        "Kérelmező: Kis Tamás (szül.: Nyíregyháza, 1990. július 22.)\n"
        "Kérelmezett: Németh Andrea (szül.: Debrecen, 1980. április 3.)\n\n"
        "Kérelmező 2025. augusztus 5-én megvásárolta Németh Andreától a Ford Focus 1.5 EcoBoost, "
        "DEF-789 rsz., WF0DXXGCDDHS12345 alvázszámú gépjárművet.\n\n"
        "Az átvételt követő 10. napon a váltóban rendellenes zajok és a váltóolaj "
        "szennyezettsége volt tapasztalható. Kérem a Tisztelt Közjegyzőt, hogy szakértő "
        "kirendelésével rögzítse a jármű jelenlegi műszaki állapotát, különösen a "
        "váltómű és a hajtásrendszer állapotát.\n\n"
        "Kérelmezett lakóhelye: 4024 Debrecen, Piac utca 55. II/10.\n\n"
        "Nyíregyháza, 2025. augusztus 25.\n\n\n"
        "________________________\nKis Tamás"
      )
    pw.save(base / "elozetes_biz_kerelme_kis_tamas.pdf")

    pw = pdf(base)
    pw.centered("DR. PÁSZTOR BALÁZS KÖZJEGYZŐ", 13)\
      .centered("Közjegyzői értesítő", 12, bold=False)\
      .gap(4).text("4024 Debrecen, Simonffy utca 4.\nÜgyszám: KJZ-DE-2025/0456")\
      .separator()\
      .text(
        "Németh Andrea\n4024 Debrecen, Piac utca 55. II/10.\n\n"
        "Értesítem, hogy Kis Tamás kérelmező a KJZ-DE-2025/0456 ügyszámon előzetes bizonyítás "
        "iránt kérelmet nyújtott be a Ford Focus DEF-789 rsz. gépjármű műszaki állapotának "
        "rögzítése céljából.\n\n"
        "Felszólítom, hogy 8 napon belül nyilatkozzék:\n"
        "  a) fennáll-e törvényes akadály az előzetes bizonyítás ellen, és\n"
        "  b) biztosítja-e a jármű szakértői vizsgálathoz való hozzáférését.\n\n"
        "Debrecen, 2025. szeptember 2.\n\n\n"
        "________________________\nDr. Pásztor Balázs\nközjegyző\nP.H."
      )
    pw.save(base / "kozjegyzoi_ertesito_kjz_de_2025_0456.pdf")

    pw = pdf(base)
    pw.text("Németh Andrea\n4024 Debrecen, Piac utca 55. II/10.\nTelefon: +36-52-777-8899")\
      .gap(8)\
      .text(
        "Dr. Pásztor Balázs közjegyző részére\n"
        "4024 Debrecen, Simonffy utca 4.\n"
        "Ügyszám: KJZ-DE-2025/0456"
      )\
      .gap(8).centered("NYILATKOZAT – TÖRVÉNYES AKADÁLY NINCS, BELEEGYEZEM", 12)\
      .gap(4)\
      .text(
        "Tisztelt Dr. Pásztor Balázs Közjegyző Úr!\n\n"
        "A KJZ-DE-2025/0456 ügyszámú előzetes bizonyítási eljárásban, a Ford Focus "
        "DEF-789 rsz. (WF0DXXGCDDHS12345) gépjárművel kapcsolatban az alábbiakról nyilatkozom.\n\n"
        "1. Törvényes akadály fennállását nem látom. Az üggyel összefüggésben sem polgári per, "
        "sem más közjegyzői eljárás nincs folyamatban.\n\n"
        "2. A szakértői vizsgálathoz hozzáférést biztosítok: a gépjármű jelenleg a 4024 Debrecen, "
        "Piac utca 55. előtti utcán parkol; a kulcsokat a vizsgálat napján átadom.\n\n"
        "3. Az előzetes bizonyítás lefolytatásához hozzájárulok.\n\n"
        "Debrecen, 2025. szeptember 10.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\nNémeth Andrea"
      )
    pw.save(base / "nyilatkozat_beleegyezes_nemeth_andrea.pdf")

    print(f"Ügy 5 kész: {base.name}")


# ===========================================================================
# ÜGY 6 – Szakértő, jogi érdek alapján (ellenfél nélkül)
# Dr. Farkas Zoltán – ingatlan állapotfelmérés
# ===========================================================================

def ugy_06():
    base = DOCUMENTS_DIR / "ugy_006_elozetes_biz_szakerto_jogi_erdek"

    pw = pdf(base)
    pw.centered("INGATLAN-ADÁSVÉTELI ELŐSZERZŐDÉS", 13)\
      .gap(6)\
      .text(
        "amely létrejött egyrészről:\n\n"
        "Eladó: Gál Zsuzsanna (szül.: Budapest, 1958. március 30.; an.: Kovács Mária;\n"
        "lakcím: 1142 Budapest, XIV. ker., Erzsébet királyné útja 44. II/3.)\n\n"
        "másrészről:\n\n"
        "Vevő: Dr. Farkas Zoltán (szül.: Budapest, 1976. november 9.; an.: Szabó Ilona;\n"
        "lakcím: 1133 Budapest, Kárpát utca 32. IV/16.)\n\n"
        "Tárgy ingatlan:\n"
        "   Budapest XIV. ker., hrsz.: 12345/6\n"
        "   Természetes megnevezés: lakás, 3 szoba, 78 m²\n"
        "   Cím: 1142 Budapest, Erzsébet királyné útja 44. II/3.\n\n"
        "Előszerződéses vételár: 42 500 000 Ft\n"
        "Foglaló: 4 250 000 Ft (már megfizetett)\n"
        "Végleges adásvétel tervezett időpontja: 2025. december 15.\n\n"
        "Az Eladó kijelenti, hogy az ingatlan per- és tehermentes.\n\n"
        "Budapest, 2025. október 1.\n\n\n"
        "________________________       ________________________\n"
        "   Gál Zsuzsanna                  Dr. Farkas Zoltán\n"
        "     (Eladó)                           (Vevő)"
      )
    pw.save(base / "eloszerzodes_ingatlan_bp14_hrsz_12345_6.pdf")

    pw = pdf(base)
    pw.text("Dr. Farkas Zoltán\n1133 Budapest, Kárpát utca 32. IV/16.\nTelefon: +36-1-987-6543")\
      .gap(8).text("Gál Zsuzsanna részére\n1142 Budapest, Erzsébet királyné útja 44. II/3.")\
      .gap(8).centered("KÁRBEJELENTÉS ÉS TÁJÉKOZTATÁS", 13)\
      .gap(4)\
      .text(
        "Tisztelt Gál Zsuzsanna Asszony!\n\n"
        "A 2025. október 1-én kötött előszerződés alapján az ingatlan megtekintésekor "
        "(2025. november 12-én) az alábbi, előszerződés megkötésekor nem ismert "
        "állapotokat tapasztaltam:\n\n"
        "  – A fürdőszoba és a szomszéd lakás közötti falon nedvesedés, penészfoltok "
        "láthatók, amelyek a csempék mögül is előtörnek.\n"
        "  – A terasz padlóburkolata több ponton megrepedezett, a vízelvezető csatorna "
        "eltömődött, esőzés után a terasz vízzel telik meg.\n"
        "  – A kazánszobában a fűtési csöveken korrózió figyelhető meg.\n\n"
        "Fentiek a tájékoztatási kötelezettség megsértését jelentik.\n\n"
        "Kérem, hogy 8 napon belül álláspontját közölje, és nyilatkozzon arról, hogy "
        "hozzájárul-e a hibák rögzítése céljából végzett műszaki szakértői szemléhez. "
        "Amennyiben erre nem kerül sor, közjegyző előtti előzetes bizonyítási eljárást indítok.\n\n"
        "Budapest, 2025. november 14.\n\n\n"
        "________________________\nDr. Farkas Zoltán"
      )
    pw.save(base / "karbejelentes_gal_zsuzsanna.pdf")

    pw = pdf(base)
    pw.text("Gál Zsuzsanna\n1142 Budapest, Erzsébet királyné útja 44. II/3.")\
      .gap(8).text("Dr. Farkas Zoltán részére\n1133 Budapest, Kárpát utca 32. IV/16.")\
      .gap(8).centered("VÁLASZLEVÉL", 13)\
      .gap(4)\
      .text(
        "Tisztelt Dr. Farkas Zoltán Úr!\n\n"
        "Kárbejelentő levelét megkaptam. Tájékoztatom, hogy az Ön által jelzett "
        "állapotokkal nem értek egyet. Az ingatlan az előszerződés aláírásakor "
        "megfelelő állapotban volt.\n\n"
        "A szakértői szemléhez való hozzájárulást megtagadom, tekintettel arra, hogy "
        "az ingatlan az én tulajdonom.\n\n"
        "Budapest, 2025. november 21.\n\n\n"
        "Gál Zsuzsanna"
      )
    pw.save(base / "valaszlevel_gal_zsuzsanna_elzarkozik.pdf")

    pw = pdf(base)
    pw.centered("MEGHATALMAZÁS", 14)\
      .gap(8)\
      .text(
        "Alulírott Dr. Farkas Zoltán (szül.: Budapest, 1976. november 9.;\n"
        "an.: Szabó Ilona; lakcím: 1133 Budapest, Kárpát utca 32. IV/16.)\n\n"
        "meghatalmazom\n\n"
        "Dr. Lengyel Beáta ügyvédet\n"
        "(irodacím: 1054 Budapest, Széchenyi István tér 7–8.;\n"
        "kamarai szám: BP-2012-0456; tel.: +36-1-555-9900)\n\n"
        "arra, hogy nevemben a Budapest XIV. kerület, hrsz.: 12345/6 számú ingatlannal "
        "kapcsolatos előzetes bizonyítási eljárásban teljes körűen eljárjon, közjegyző "
        "előtt nyilatkozzék, és minden szükséges eljárási cselekményt elvégezzen.\n\n"
        "Budapest, 2025. november 24.\n\n\n\n"
        "________________________\nDr. Farkas Zoltán (meghatalmazó)"
      )
    pw.save(base / "meghatalmazas_dr_lengyel_beata.pdf")

    print(f"Ügy 6 kész: {base.name}")


# ===========================================================================
# ÜGY 7 – Szakértő kirendelése (eljárás folyamán)
# Papp Ágnes vs. Rácz István
# ===========================================================================

def ugy_07():
    base = DOCUMENTS_DIR / "ugy_007_elozetes_biz_szakerto_beadvany"

    pw = pdf(base)
    pw.centered("DR. HALÁSZ VIKTOR KÖZJEGYZŐ", 13)\
      .centered("Eljárást megindító végzés", 12, bold=False)\
      .gap(4).text("5600 Békéscsaba, Luther utca 2.\nÜgyszám: KJZ-BC-2025/5678")\
      .separator()\
      .text(
        "Kérelmező: Papp Ágnes (szül.: Békéscsaba, 1967. október 3.; an.: Oláh Julianna;\n"
        "lakcím: 5600 Békéscsaba, Andrássy út 22. I/4.)\n\n"
        "Kérelmezett: Rácz István (szül.: Orosháza, 1964. május 18.; an.: Mészáros Erzsébet;\n"
        "lakcím: 5900 Orosháza, Dózsa György utca 7. II/5.)\n\n"
        "Tárgy: A Békéscsaba, hrsz.: 22345/7 sz. ingatlanos 2024-ben elvégzett tetőfelújítási "
        "munkálatok minőségének rögzítése."
      )\
      .gap(4).text("VÉGZÉS", bold=True)\
      .text(
        "Az előzetes bizonyítási eljárást megindítom. A kérelemben foglalt tényállás "
        "alapján megállapítható, hogy az előzetes bizonyítás lefolytatásának törvényes "
        "akadálya nincs. A kérelmezettnek 8 napon belül kell nyilatkoznia.\n\n"
        "Békéscsaba, 2025. október 20.\n\n\n"
        "________________________\nDr. Halász Viktor\nközjegyző\nP.H."
      )
    pw.save(base / "eljarast_megindito_vegzes_kjz_bc_5678.pdf")

    pw = pdf(base)
    pw.text("Papp Ágnes\n5600 Békéscsaba, Andrássy út 22. I/4.\nTelefon: +36-66-555-3344")\
      .gap(8).text("Dr. Halász Viktor közjegyző részére\n5600 Békéscsaba, Luther utca 2.")\
      .gap(8).centered("ELŐZETES BIZONYÍTÁS IRÁNTI KÉRELEM", 13)\
      .gap(4)\
      .text(
        "Kérelmező Papp Ágnes az alábbi tárgyban terjeszti elő kérelmét.\n\n"
        "A Békéscsaba, hrsz.: 22345/7 sz. ingatlanos (Kossuth tér 14. fszt. 1.) 2024 tavaszán "
        "tetőfelújítási munkákat végeztettem Rácz Istvánnal, mint kivitelezővel. "
        "A szerződéses ár: 1 850 000 Ft, amelyet teljes egészében kifizettem.\n\n"
        "A 2025 őszi esős időszakban a tetőn több helyen beázás keletkezett, ami az általam "
        "lakott felső szinti lakásban komoly károkat okozott. A beázás oka valószínűsíthetően "
        "a nem szakszerűen elvégzett tető-szigetelési munkák.\n\n"
        "A bizonyíték elveszésének veszélye áll fenn, mivel a beázási nyomok és a hibás "
        "csatlakozások a következő munkálatok során megsemmisülhetnek.\n\n"
        "Kérem, szíveskedjék építészeti (tetőszerkezeti) szakértőt kirendelni.\n\n"
        "Békéscsaba, 2025. október 10.\n\n\n"
        "________________________\nPapp Ágnes"
      )
    pw.save(base / "kerelem_papp_agnes_elozetes_biz.pdf")

    pw = pdf(base)
    pw.centered("DR. HALÁSZ VIKTOR KÖZJEGYZŐ", 13)\
      .centered("Értesítő – eljárás menete", 12, bold=False)\
      .gap(4).text("5600 Békéscsaba, Luther utca 2.\nÜgyszám: KJZ-BC-2025/5678")\
      .separator()\
      .text(
        "Papp Ágnes kérelmező és Rácz István kérelmezett részére:\n\n"
        "Értesítem a feleket, hogy a KJZ-BC-2025/5678 sz. eljárásban az alábbi menetrend "
        "szerint folytatom az eljárást:\n\n"
        "  – Kérelmezett nyilatkozatának beérkezési határideje: 2025. november 3.\n"
        "  – Kérelmezett nyilatkozott: nincs törvényes akadály, beleegyezik.\n"
        "  – Szakértő kirendelésére javaslatot kérek a felektől 2025. november 15-ig.\n\n"
        "Kérem, hogy a szakértői kérdések körét és a vizsgálathoz szükséges adatokat, "
        "dokumentumokat 2025. november 15-ig szíveskedjék megküldeni.\n\n"
        "Békéscsaba, 2025. november 5.\n\n\n"
        "________________________\nDr. Halász Viktor\nközjegyző\nP.H."
      )
    pw.save(base / "kozjegyzo_ertesito_eljaras_menet.pdf")

    pw = pdf(base)
    pw.text("Rácz István\n5900 Orosháza, Dózsa György utca 7. II/5.\nTelefon: +36-68-444-2299")\
      .gap(8)\
      .text(
        "Dr. Halász Viktor közjegyző részére\n"
        "5600 Békéscsaba, Luther utca 2.\n"
        "Ügyszám: KJZ-BC-2025/5678"
      )\
      .gap(8).centered("NYILATKOZAT – BELEEGYEZÉS ÉS SZAKÉRTŐI JAVASLAT", 12)\
      .gap(4)\
      .text(
        "Tisztelt Dr. Halász Viktor Közjegyző Úr!\n\n"
        "A KJZ-BC-2025/5678 sz. eljárással kapcsolatban az alábbiakat nyilatkozom.\n\n"
        "Az előzetes bizonyítás lefolytatásának törvényes akadályát nem látom. "
        "A helyszíni szemléhez és a szakértői vizsgálathoz hozzájárulok.\n\n"
        "Megjegyzéseim a szakértői kérdésekhez:\n"
        "  – Kérem megvizsgálni, hogy a beázás oka valóban a tetőfelújítással összefüggő, "
        "vagy más tényezőre (pl. kémény, tetőablak) vezethető-e vissza.\n"
        "  – A munkák elvégzésekor 2024. április 10-én fotódokumentációt készítettem, "
        "amelyet a szakértő rendelkezésére bocsátok.\n\n"
        "Orosháza, 2025. november 10.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\nRácz István"
      )
    pw.save(base / "nyilatkozat_racz_istvan_beleegyezes.pdf")

    print(f"Ügy 7 kész: {base.name}")


# ===========================================================================
# ÜGY 8 – Tanúvallomás megtagadása
# Dr. Vincze György ügyvéd tanúként idézve
# ===========================================================================

def ugy_08():
    base = DOCUMENTS_DIR / "ugy_008_tanu_vallomas_megtagadas"

    pw = pdf(base)
    pw.centered("PEST VÁRMEGYEI TÖRVÉNYSZÉK", 13)\
      .centered("T A N Ú I D É Z É S", 14)\
      .gap(6).text("Ügyiratszám: P.9876/2025/14.")\
      .separator()\
      .text(
        "Dr. Vincze György ügyvéd\n"
        "1054 Budapest, Alkotmány utca 16. II/8.\n\n"
        "Értesítem, hogy a P.9876/2025 ügyszámú polgári perben tanúként idézem az alábbi tárgyalásra:\n\n"
        "Időpont: 2025. december 9., 10:30 óra\n"
        "Helyszín: Pest Vármegyei Törvényszék, 1055 Budapest, Markó utca 25., VIII. em. 823. tárgyalóterem\n\n"
        "A per tárgya: Lakatos Réka felperes vs. Boros Tibor alperes – ingatlan-adásvételi "
        "szerződés érvénytelenítése iránt.\n\n"
        "Megjegyzés: Önt abban a minőségben idézik, hogy az érintett adásvételi szerződést "
        "ügyvédként ellenjegyezte.\n\n"
        "Kérem, hogy megjelenési kötelezettségének tegyen eleget. Ha vallomástételi akadályra "
        "kíván hivatkozni, azt írásban jelezze.\n\n"
        "Budapest, 2025. november 18.\n\n\n"
        "________________________\nDr. Szentgyörgyi Péter\ntanácsvezető bíró\nP.H."
      )
    pw.save(base / "tanuidezes_vincze_gyorgy_p9876_2025.pdf")

    pw = pdf(base)
    pw.centered("MEGBÍZÁSI SZERZŐDÉS – JOGI KÉPVISELET", 13)\
      .gap(6)\
      .text(
        "amely létrejött egyrészről:\n\n"
        "Megbízott: Dr. Vincze György ügyvéd\n"
        "(kamarai szám: BP-2005-0234; iroda: 1054 Budapest, Alkotmány utca 16. II/8.)\n\n"
        "másrészről:\n\n"
        "Megbízó: Boros Tibor (szül.: Budapest, 1968. július 15.; an.: Farkas Katalin;\n"
        "lakcím: 1113 Budapest, Bocskai út 22. IV/2.)\n\n"
        "A megbízás tárgya: az 1113 Budapest, Bocskai út 22. IV/2. sz. ingatlan (hrsz.: 8765/4) "
        "adásvételével kapcsolatos teljes körű jogi képviselet, az adásvételi szerződés "
        "szerkesztése és ellenjegyzése.\n\n"
        "A megbízás kelte: 2023. március 1.\n\n"
        "A megbízott titoktartásra köteles az eljárás során megismert valamennyi adat, körülmény "
        "és nyilatkozat tekintetében (1998. évi XI. tv. 8. §).\n\n"
        "Budapest, 2023. március 1.\n\n\n"
        "________________________       ________________________\n"
        "  Dr. Vincze György                  Boros Tibor\n"
        "    (megbízott)                       (megbízó)"
      )
    pw.save(base / "megbizasi_szerzodes_vincze_boros_2023.pdf")

    pw = pdf(base)
    pw.centered("BUDAPEST FŐVÁROS ÜGYVÉDI KAMARA", 13)\
      .centered("Tagsági igazolás", 12, bold=False)\
      .gap(4)\
      .text("1054 Budapest, Széchenyi István tér 8.\nTel.: +36-1-266-3556")\
      .separator()\
      .text(
        "Alulírott Budapest Főváros Ügyvédi Kamarája igazolja, hogy\n\n"
        "Dr. Vincze György (szül.: Esztergom, 1975. január 22.; an.: Cseh Mária)\n"
        "kamarai nyilvántartási szám: BP-2005-0234\n\n"
        "2005. február 1. óta a Budapest Főváros Ügyvédi Kamara tagja, ügyvédi praxist folytat. "
        "Tagságát nem szüneteltette, fegyelmi büntetés alatt nem áll.\n\n"
        "Az ügyvédekről szóló 1998. évi XI. törvény 8. §-a alapján az ügyvédet a megbízásával "
        "kapcsolatban tudomására jutott tények tekintetében titoktartási kötelezettség terheli; "
        "e kötelezettség alól a megbízó felmentést adhat.\n\n"
        "Jelen igazolást hatósági és bírósági eljárásban való felhasználás céljából állítjuk ki.\n\n"
        "Budapest, 2025. november 25.\n\n\n"
        "________________________\nDr. Bodnár Attila\nkamarai elnök\nP.H."
      )
    pw.save(base / "kamarai_tagsagi_igazolas_vincze_gyorgy.pdf")

    pw = pdf(base)
    pw.text(
        "Dr. Vincze György ügyvéd\n"
        "1054 Budapest, Alkotmány utca 16. II/8.\n"
        "Kamarai szám: BP-2005-0234\nTel.: +36-1-700-4433"
      )\
      .gap(8)\
      .text(
        "Pest Vármegyei Törvényszék részére\n"
        "1055 Budapest, Markó utca 25.\n"
        "Ügyiratszám: P.9876/2025/14."
      )\
      .gap(8).centered("ÉRTESÍTÉS VALLOMÁSTÉTEL AKADÁLYÁRÓL", 13)\
      .gap(4)\
      .text(
        "Tisztelt Bíróság!\n\n"
        "A P.9876/2025/14. sz. tanúidézéssel kapcsolatban az alábbiakról értesítem a Tisztelt Bíróságot.\n\n"
        "A tárgyaláson az adásvételi szerződés szerkesztőjeként és ellenjegyzőjeként idéztek be. "
        "Tájékoztatom a Bíróságot, hogy a szerződés kapcsán az ügyféllel közölt, illetve általam "
        "megismert tények az ügyvédi titoktartás védelme alatt állnak [1998. évi XI. tv. 8. §].\n\n"
        "Erre tekintettel – az ügyféli felmentés hiányában – a vallomástételt megtagadom. "
        "A megtagadás jogalapjáról szóló részletes nyilatkozatot a tárgyaláson szóban is "
        "előadom, illetve szükség esetén írásbeli formában is benyújtom.\n\n"
        "Kérem a Bíróságot, hogy jelen értesítést vegye figyelembe.\n\n"
        "Budapest, 2025. november 28.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\nDr. Vincze György\nügyvéd"
      )
    pw.save(base / "ertesites_vallomasmegtag_birosagnak.pdf")

    print(f"Ügy 8 kész: {base.name}")


# ===========================================================================
# ÜGY 9 – Tanúbizonyítási indítvány
# Hegedűs Margit vs. Czigány Tibor
# ===========================================================================

def ugy_09():
    base = DOCUMENTS_DIR / "ugy_009_elozetes_biz_tanu_inditvany"

    pw = pdf(base)
    pw.centered("DR. SOÓS RENÁTA KÖZJEGYZŐ", 13)\
      .centered("Eljárást megindító végzés", 12, bold=False)\
      .gap(4).text("8800 Nagykanizsa, Fő út 5.\nÜgyszám: KJZ-NK-2025/3333")\
      .separator()\
      .text(
        "Kérelmező: Hegedűs Margit (szül.: Zalaegerszeg, 1955. augusztus 2.; an.: Takács Ilona;\n"
        "lakcím: 8800 Nagykanizsa, Deák tér 11. I/5.)\n\n"
        "Kérelmezett: Czigány Tibor (szül.: Nagykanizsa, 1952. december 14.; an.: Horváth Erzsébet;\n"
        "lakcím: 8800 Nagykanizsa, Petőfi utca 3. fszt.)\n\n"
        "Az előzetes bizonyítási eljárást megindítom a kérelmező kölcsöntartozással kapcsolatos "
        "ügyében. Az eljárás tárgya: annak tanúbizonyítással való rögzítése, hogy a kérelmezett "
        "2023. február 10-én kölcsönt vett fel a kérelmezőtől.\n\n"
        "Nagykanizsa, 2025. október 28.\n\n\n"
        "________________________\nDr. Soós Renáta\nközjegyző\nP.H."
      )
    pw.save(base / "eljarast_megindito_vegzes_kjz_nk_3333.pdf")

    pw = pdf(base)
    pw.centered("KÖLCSÖNSZERZŐDÉS", 14)\
      .gap(8)\
      .text(
        "amely létrejött egyrészről:\n\n"
        "Kölcsönadó: Hegedűs Margit (szül.: Zalaegerszeg, 1955. augusztus 2.; an.: Takács Ilona;\n"
        "lakcím: 8800 Nagykanizsa, Deák tér 11. I/5.)\n\n"
        "másrészről:\n\n"
        "Kölcsönvevő: Czigány Tibor (szül.: Nagykanizsa, 1952. december 14.; an.: Horváth Erzsébet;\n"
        "lakcím: 8800 Nagykanizsa, Petőfi utca 3. fszt.)\n\n"
        "1. A kölcsön összege: 1 200 000 Ft (Egymillió-kettőszázezer forint)\n\n"
        "2. A kölcsön folyósításának időpontja: 2023. február 10., készpénzben.\n\n"
        "3. Visszafizetési határidő: 2024. február 10.\n\n"
        "4. Kamat: kamatmentes.\n\n"
        "5. A kölcsönvevő kijelenti, hogy az összeget az előbb megjelölt időpontig visszafizeti. "
        "Késedelmes teljesítés esetén Ptk. szerinti késedelmi kamatot köteles fizetni.\n\n"
        "Kelt: Nagykanizsa, 2023. február 10.\n\n\n"
        "________________________       ________________________\n"
        "  Hegedűs Margit                    Czigány Tibor\n"
        "  (kölcsönadó)                     (kölcsönvevő)"
      )
    pw.save(base / "kolcsonszerzodes_hegedus_cigany_2023.pdf")

    pw = pdf(base)
    pw.centered("TANÚNYILATKOZAT", 14)\
      .gap(8)\
      .text(
        "Alulírott Fekete Imre (szül.: Nagykanizsa, 1958. március 17.; an.: Szabó Erzsébet;\n"
        "lakcím: 8800 Nagykanizsa, Kossuth Lajos utca 21. II/4.; tel.: +36-93-555-1177)\n\n"
        "az alábbi nyilatkozatot teszem:\n\n"
        "2023. február 10-én jelen voltam, amikor Hegedűs Margit 1 200 000 Ft összegű "
        "készpénzt adott át Czigány Tibornak a nagykanizsai Deák téri lakásban. Az átadás "
        "körülményeit pontosan emlékszem: Hegedűs Margit egy borítékban adta a pénzt, amelyet "
        "Czigány Tibor megszámlált és visszaigazolt. Czigány Tibor azt mondta, hogy egy éven "
        "belül visszafizeti.\n\n"
        "Egészségi állapotom jelenleg megfelelő, azonban 72 éves korúként emlékezetem és "
        "egészségem esetleges romlásával számolnom kell.\n\n"
        "Jelen nyilatkozatot közjegyző előtti meghallgatáshoz szükséges előkészítő iratként teszem.\n\n"
        "Nagykanizsa, 2025. november 1.\n\n\n"
        "________________________\nFekete Imre (tanú)"
      )
    pw.save(base / "tanunyilatkozat_fekete_imre.pdf")

    pw = pdf(base)
    pw.text("Hegedűs Margit\n8800 Nagykanizsa, Deák tér 11. I/5.\nTelefon: +36-93-444-7788")\
      .gap(8).text("Czigány Tibor részére\n8800 Nagykanizsa, Petőfi utca 3. fszt.")\
      .gap(8).centered("FIZETÉSI FELSZÓLÍTÁS", 13)\
      .gap(4)\
      .text(
        "Tisztelt Czigány Tibor Úr!\n\n"
        "Hivatkozással a 2023. február 10-én kötött kölcsönszerződésre, amelynek értelmében "
        "1 200 000 Ft kölcsönt nyújtottam Önnek 2024. február 10-i visszafizetési határidővel.\n\n"
        "A visszafizetési határidő 2024. február 10-én lejárt. Sem az összeg, sem annak részlete "
        "nem érkezett vissza számlámra, és személyesen sem fizette azt vissza. Többszöri telefonos "
        "megkeresésre sem reagált.\n\n"
        "Fentiekre tekintettel felszólítom, hogy jelen levél kézhezvételétől számított 8 napon "
        "belül az 1 200 000 Ft tőkét és az arra számítandó Ptk. szerinti törvényes késedelmi "
        "kamatot fizesse meg.\n\n"
        "Amennyiben a fizetés nem történik meg, közjegyző előtti bizonyítási eljárást, majd "
        "bírósági eljárást indítok.\n\n"
        "Nagykanizsa, 2025. október 15.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\nHegedűs Margit"
      )
    pw.save(base / "fizetesi_felszolitas_cigany_tibor.pdf")

    print(f"Ügy 9 kész: {base.name}")


# ===========================================================================
# ÜGY 10 – Okirati bizonyítási indítvány
# Lakatos Péter vs. Molnár Éva
# ===========================================================================

def ugy_10():
    base = DOCUMENTS_DIR / "ugy_010_elozetes_biz_okirat_inditvany"

    pw = pdf(base)
    pw.centered("DR. TÓTH PÉTER KÖZJEGYZŐ", 13)\
      .centered("Eljárást megindító végzés", 12, bold=False)\
      .gap(4).text("6721 Szeged, Tisza Lajos körút 44.\nÜgyszám: KJZ-SZ-2025/7890")\
      .separator()\
      .text(
        "Kérelmező: Lakatos Péter (szül.: Szeged, 1981. június 4.; an.: Balogh Veronika;\n"
        "lakcím: 6724 Szeged, Budapesti út 3. II/7.)\n\n"
        "Kérelmezett: Molnár Éva (szül.: Hódmezővásárhely, 1978. október 19.; an.: Papp Margit;\n"
        "lakcím: 6800 Hódmezővásárhely, Andrássy út 17. I/1.)\n\n"
        "Az előzetes bizonyítási eljárást megindítom. Tárgya: bútoripari termékek "
        "szállítási-átvételi vitája, különösen az átvételi elismervény és a szállítólevél "
        "hitelességének bizonyítása.\n\n"
        "Szeged, 2025. november 3.\n\n\n"
        "________________________\nDr. Tóth Péter\nközjegyző\nP.H."
      )
    pw.save(base / "eljarast_megindito_vegzes_kjz_sz_7890.pdf")

    pw = pdf(base)
    pw.centered("LAKATOS BÚTORIPARI KFT.", 13)\
      .centered("Szállítólevél / Átvételi elismervény", 12, bold=False)\
      .gap(4)\
      .text("6724 Szeged, Budapesti út 3.  |  Tel.: +36-62-555-8800\nAdószám: 11223344-2-06")\
      .separator()\
      .text(
        "Szállítólevél szám: SZL-2025/0820\n"
        "Kiállítás dátuma: 2025. augusztus 20.\n\n"
        "Vevő (átvevő): Molnár Éva egyéni vállalkozó\n"
        "6800 Hódmezővásárhely, Andrássy út 17. I/1.\n"
        "Adószám: 8877665544\n\n"
        "Szállítás tárgya:\n"
        "  1. Nappali bútor garnitúra (Natura sorozat, tölgy, 5 részes)  – 1 db  –  680 000 Ft\n"
        "  2. Étkezőasztal (180×90 cm, bükk)                             – 1 db  –  185 000 Ft\n"
        "  3. Étkezőszékek (bükk, kárpitozott)                           – 6 db  –  252 000 Ft\n"
        "  4. Hálószoba szekrénysor (fehér, 400 cm)                      – 1 db  –  340 000 Ft\n"
        "                                                       Összesen: 1 457 000 Ft\n\n"
        "Szállítás helye: 6800 Hódmezővásárhely, Andrássy út 17.\n"
        "Szállítás időpontja: 2025. augusztus 20., 09:30 – 12:15\n\n"
        "Az árukat átvette és azok állapotát megfelelőnek találta:\n\n\n"
        "________________________       ________________________\n"
        "  Lakatos Péter                      Molnár Éva\n"
        "  (szállító)                         (átvevő)"
      )
    pw.save(base / "szallitolevel_szl_2025_0820.pdf")

    pw = pdf(base)
    pw.text("Lakatos Péter (Lakatos Bútoripari Kft.)\n6724 Szeged, Budapesti út 3. II/7.\nTelefon: +36-62-555-8800")\
      .gap(8).text("Molnár Éva részére\n6800 Hódmezővásárhely, Andrássy út 17. I/1.")\
      .gap(8).centered("FIZETÉSI FELSZÓLÍTÁS", 13)\
      .gap(4)\
      .text(
        "Tisztelt Molnár Éva Asszony!\n\n"
        "Hivatkozással a 2025. augusztus 20-án kiállított SZL-2025/0820 sz. szállítólevélre "
        "és az ahhoz tartozó számlára, amelynek értéke 1 457 000 Ft.\n\n"
        "A számla fizetési határideje 2025. szeptember 20. volt. Az összeget cégünk nem kapta meg. "
        "A többszöri telefonos egyeztetés eredménytelen volt; Ön az átvételre vonatkozóan "
        "ellentmondó nyilatkozatokat tett.\n\n"
        "Fentiekre tekintettel felszólítom, hogy az 1 457 000 Ft vételárat és a Ptk. szerinti "
        "késedelmi kamatot 8 napon belül fizesse meg.\n\n"
        "Az SZL-2025/0820 sz. szállítólevelet az előzetes bizonyítási eljárásban okiratként "
        "kívánom csatolni az átvétel bizonyítása céljából.\n\n"
        "Szeged, 2025. október 28.\n\n\n"
        "Tisztelettel:\n\n"
        "________________________\nLakatos Péter"
      )
    pw.save(base / "fizetesi_felszolitas_molnar_eva.pdf")

    pw = pdf(base)
    pw.text("Molnár Éva\n6800 Hódmezővásárhely, Andrássy út 17. I/1.")\
      .gap(8).text("Lakatos Péter részére\n6724 Szeged, Budapesti út 3. II/7.")\
      .gap(8).centered("NYILATKOZAT – ALÁÍRÁS VITATÁSA", 13)\
      .gap(4)\
      .text(
        "Tisztelt Lakatos Péter Úr!\n\n"
        "Fizetési felszólítását megkaptam. Az alábbiakban teszem meg nyilatkozatomat.\n\n"
        "Vitatom a szállítólevélen lévő aláírásom hitelességét. Az SZL-2025/0820 sz. "
        "szállítólevélen szereplő aláírás nem az enyém, a dokumentum hamisított. Erre "
        "tekintettel az átvétel tényét tagadom, és a számla kifizetésére nem vagyok köteles.\n\n"
        "Amennyiben bírósági vagy közjegyzői eljárást kíván indítani, az aláírás "
        "valódiságának vizsgálatát kérem szakértőtől.\n\n"
        "Hódmezővásárhely, 2025. november 7.\n\n\n"
        "Molnár Éva"
      )
    pw.save(base / "tagado_nyilatkozat_molnar_eva.pdf")

    print(f"Ügy 10 kész: {base.name}")


# ===========================================================================
# MAIN
# ===========================================================================

if __name__ == "__main__":
    # Töröljük a régi, hibás karakterkódolású fájlokat
    import shutil
    if DOCUMENTS_DIR.exists():
        shutil.rmtree(DOCUMENTS_DIR)
    DOCUMENTS_DIR.mkdir()

    print("Tesztadatok generálása (Calibri, teljes Unicode)...")
    print(f"Célkönyvtár: {DOCUMENTS_DIR}\n")

    ugy_01()
    ugy_02()
    ugy_03()
    ugy_04()
    ugy_05()
    ugy_06()
    ugy_07()
    ugy_08()
    ugy_09()
    ugy_10()

    print(f"\nKész! 10 ügy × 4 PDF = 40 dokumentum generálva.")
