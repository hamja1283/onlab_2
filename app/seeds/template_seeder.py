import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from sqlalchemy.orm import Session

from app.models.document_template import DocumentTemplate

TEMPLATES_DIR = Path(__file__).parent.parent / "static" / "docx_templates"


def _load_example_text(template_type: str) -> str | None:
    """Betölti a mintadokumentum szövegét a .txt fájlból, ha létezik."""
    txt_path = TEMPLATES_DIR / f"{template_type}_example.txt"
    if not txt_path.exists():
        return None
    try:
        return txt_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return txt_path.read_text(encoding="latin-1")


COMMON_FIELDS = [
    {"key": "kerelmezo_nev", "label": "Kérelmező neve", "category": "Kérelmező", "required": True},
    {"key": "kerelmezo_cim", "label": "Kérelmező lakóhelye", "category": "Kérelmező", "required": True},
    {"key": "kerelmezo_szuletes", "label": "Születési hely, idő", "category": "Kérelmező", "required": True},
    {"key": "kerelmezo_anya", "label": "Anyja neve", "category": "Kérelmező", "required": True},
    {"key": "kerelmezo_email", "label": "Email", "category": "Kérelmező", "required": False},
    {"key": "kerelmezo_telefon", "label": "Telefon", "category": "Kérelmező", "required": False},
    {"key": "kerelmezett_nev", "label": "Kérelmezett neve", "category": "Kérelmezett", "required": True},
    {"key": "kerelmezett_cim", "label": "Kérelmezett lakóhelye", "category": "Kérelmezett", "required": True},
    {"key": "kozjegyzo_nev", "label": "Közjegyző neve", "category": "Hatóság", "required": True},
    {"key": "kozjegyzo_cim", "label": "Közjegyző címe", "category": "Hatóság", "required": True},
    {"key": "alairas_hely_datum", "label": "Aláírás helye és dátuma", "category": "Aláírás", "required": True},
]

TEMPLATES_DATA = [
    {
        "template_type": "elozetels_bizonyitas_tanu",
        "display_name": "Előzetes bizonyítás – tanúmeghallgatás iránti kérelem",
        "extra_fields": [
            {"key": "tanu_nev", "label": "Tanú neve", "category": "Tanú", "required": True},
            {"key": "tanu_cim", "label": "Tanú lakóhelye", "category": "Tanú", "required": True},
            {"key": "jarmu_rendszam", "label": "Jármű rendszáma", "category": "Tárgy", "required": False},
            {"key": "jarmu_alvaz", "label": "Alvázszám", "category": "Tárgy", "required": False},
            {"key": "vetelar", "label": "Vételár", "category": "Tárgy", "required": False},
            {"key": "szerzodes_datum", "label": "Szerződés dátuma", "category": "Tárgy", "required": False},
        ],
        "questions": [
            {"id": "cel", "question": "Mi az előzetes bizonyítás célja? Mit kíván bizonyítani a tanúvallomással?"},
            {"id": "veszelyhely", "question": "Miért szükséges most bizonyítani? Mi a veszély, hogy a bizonyíték elvész (pl. tanú betegsége, elköltözés)?"},
            {"id": "ugy_lenyege", "question": "Mi volt az ügylet lényege (pl. gépjármű adásvétel, kölcsön)? Mikor és hol kötötték?"},
            {"id": "vita_oka", "question": "Mi a vita lényege a felek között? Mi az, amiben nem értenek egyet?"},
            {"id": "tanu_vallomasa", "question": "Mit tud a tanú az ügyről? Milyen körülmények között volt jelen?"},
            {"id": "bizonyitek_tipusa", "question": "Milyen egyéb bizonyítékot csatolnak mellékletként (pl. orvosi lelet, szerződés másolat)?"},
        ],
        "required_elements": [
            "Kérelmező neve és adatai",
            "Kérelmezett neve és adatai",
            "Tanú neve és adatai",
            "Bizonyítani kívánt tény megjelölése",
            "Előzetes bizonyítás szükségességének indoka (bizonyítási veszélyhelyzet)",
            "Bizonyítási eszköz megjelölése (tanúmeghallgatás)",
            "Kjnp. 17. § (1) b) pont hivatkozás",
            "Kjnp. 4. § alapján illetékességi nyilatkozat",
            "Kjnp. 12. § alapján jogi képviseletre vonatkozó nyilatkozat",
            "Párhuzamos eljárások kizárásáról szóló nyilatkozat",
            "Tanú egészségi állapotának (orvosi adat, BNO kód) megjelölése mint bizonyítási veszélyhelyzet alapja",
            "Mellékletek listája a kérelem után (nem IV. fejezetként, F/1. F/2. jelöléssel)",
        ],
    },
    {
        "template_type": "elozetels_bizonyitas_szakerto",
        "display_name": "Előzetes bizonyítás – szakértő kirendelése",
        "extra_fields": [
            {"key": "jarmu_rendszam", "label": "Jármű rendszáma", "category": "Tárgy", "required": False},
            {"key": "jarmu_alvaz", "label": "Alvázszám", "category": "Tárgy", "required": False},
            {"key": "elleg_osszeg", "label": "Ellenleg összeg", "category": "Tárgy", "required": False},
            {"key": "szerzodes_datum", "label": "Szerződés dátuma", "category": "Tárgy", "required": False},
        ],
        "questions": [
            {"id": "szakertoi_cel", "question": "Mi a szakértői vizsgálat tárgya és célja?"},
            {"id": "vita_oka", "question": "Mi a vita lényege? Miben nem értenek egyet a felek?"},
            {"id": "ugy_elozmenye", "question": "Mi az ügy előzménye? Mikor, mit, hogyan adtak át/vásároltak?"},
            {"id": "szakertoi_kerdesek", "question": "Milyen konkrét kérdésekre kell a szakértőnek választ adnia?"},
            {"id": "bizonyitek_tipusa", "question": "Milyen mellékleteket csatolnak (pl. fényképek, szerződés)?"},
        ],
        "required_elements": [
            "Kérelmező neve és adatai",
            "Kérelmezett neve és adatai",
            "Szakértői vizsgálat tárgya",
            "Szakértőnek feltett kérdések",
            "Előzetes bizonyítás szükségességének indoka",
        ],
    },
    {
        "template_type": "kozjegyzo_kizarasa",
        "display_name": "Közjegyző kizárása iránti kérelem",
        "extra_fields": [
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "kizarando_kozjegyzo", "label": "Kizárandó közjegyző neve", "category": "Ügy", "required": True},
            {"key": "vegzes_datum", "label": "Végzés dátuma", "category": "Ügy", "required": False},
            {"key": "kizarasi_ok", "label": "Kizárási ok", "category": "Ügy", "required": True},
            {"key": "kerelmezo_kepviselo_nev", "label": "Kérelmező képviselőjének neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezo_kepviselo_cim", "label": "Kérelmező képviselőjének címe", "category": "Képviselők", "required": False},
            {"key": "kerelmezett_kepviselo_nev", "label": "Kérelmezett képviselőjének neve", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "eredeti_ugyszam", "question": "Mi az eredeti eljárás ügyszáma?"},
            {"id": "kizarasi_ok", "question": "Mi a kizárási ok? (pl. közvetítői eljárásban vett részt a közjegyző)"},
            {"id": "elozetes_eljaras", "question": "Milyen eljárásban vett részt korábban a kizárandó közjegyző?"},
            {"id": "vegzes_tartalma", "question": "Mi volt a közjegyző által hozott végzés tartalma?"},
            {"id": "jogserto_magatartas", "question": "Milyen jogszabályt sért a közjegyző részvétele az eljárásban?"},
        ],
        "required_elements": [
            "Kérelmező neve és adatai",
            "Kizárandó közjegyző neve",
            "Kizárási ok részletes kifejtése",
            "Jogszabályi hivatkozás",
            "Kérelem pontosan megfogalmazva",
        ],
    },
    # --- 7 új template (document 4-10) ---
    {
        "template_type": "elozetes_biz_ellenfel_akadaly",
        "display_name": "Előzetes bizonyítás – ellenfél nyilatkozata (törvényes akadály)",
        "extra_fields": [
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "akadaly_tipusa", "label": "Akadály típusa (pl. polgári per folyamatban)", "category": "Ügy", "required": True},
            {"key": "per_birosag", "label": "Per bíróságának neve", "category": "Ügy", "required": False},
            {"key": "kerelmezett_kepviselo_nev", "label": "Kérelmezett képviselőjének neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezett_kepviselo_cim", "label": "Kérelmezett képviselőjének címe", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "akadaly_lenyege", "question": "Mi az előzetes bizonyítás törvényes akadálya? (pl. polgári per folyamatban)"},
            {"id": "per_elozmenye", "question": "Mikor és hol nyújtottak be keresetlevelet? Mi a per tárgya?"},
            {"id": "ugy_lenyege", "question": "Mi az ügy lényege? Miről szól az előzetes bizonyítás iránti kérelem?"},
            {"id": "kerelem_tartalma", "question": "Milyen döntést kér a közjegyzőtől? (pl. kérelem elutasítása)"},
        ],
        "required_elements": [
            "Kérelmezett neve és adatai",
            "Ügyszám megjelölése",
            "Akadály típusának részletes kifejtése",
            "Jogszabályi hivatkozás (Kjnp. 17. §, Pp. 337. §)",
            "Döntési kérelem",
        ],
    },
    {
        "template_type": "elozetes_biz_ellenfel_beleegyezik",
        "display_name": "Előzetes bizonyítás – ellenfél nyilatkozata (nincs akadály, beleegyezik)",
        "extra_fields": [
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "vizsgalat_targya", "label": "Vizsgálat tárgya", "category": "Ügy", "required": True},
            {"key": "jarmu_rendszam", "label": "Jármű rendszáma", "category": "Tárgy", "required": False},
            {"key": "jarmu_alvaz", "label": "Alvázszám", "category": "Tárgy", "required": False},
            {"key": "kerelmezett_kepviselo_nev", "label": "Kérelmezett képviselőjének neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezett_kepviselo_cim", "label": "Kérelmezett képviselőjének címe", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "beleegyezes_tetelei", "question": "Miben egyezik bele az ellenfél? Milyen vizsgálatot támogat?"},
            {"id": "vizsgalat_targyanak_helye", "question": "Hol van a vizsgálat tárgya? Ki adja át a szakértőnek?"},
            {"id": "ugy_lenyege", "question": "Mi az ügy lényege? Milyen jogvita áll a felek között?"},
            {"id": "akadaly_hianya", "question": "Miért nincs törvényes akadálya az előzetes bizonyításnak?"},
        ],
        "required_elements": [
            "Kérelmezett neve és adatai",
            "Ügyszám megjelölése",
            "Akadály hiányának nyilatkozata",
            "Vizsgálat tárgyának és hozzáférhetőségének megjelölése",
            "Jogszabályi hivatkozás (Kjnp. 9. §, Pp. 337. §)",
        ],
    },
    {
        "template_type": "elozetes_biz_szakerto_jogi_erdek",
        "display_name": "Előzetes bizonyítás – szakértő (jogi érdek alapján, ellenfél nélkül)",
        "extra_fields": [
            {"key": "szakerto_kompetencia", "label": "Szakértő szakterülete / kompetenciája", "category": "Szakértő", "required": True},
            {"key": "vizsgalat_targya", "label": "Vizsgálat tárgya", "category": "Szakértő", "required": True},
            {"key": "vizsgalat_helye", "label": "Vizsgálat helye (hrsz. vagy cím)", "category": "Szakértő", "required": True},
            {"key": "szakertoi_kerdesek", "label": "Szakértői kérdések", "category": "Szakértő", "required": True},
            {"key": "kerelmezo_fajtaja", "label": "Kérelmező típusa (magánszemély/gazdasági társaság)", "category": "Kérelmező", "required": False},
            {"key": "kerelmezo_kepviselo_nev", "label": "Kérelmező képviselőjének neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezo_kepviselo_cim", "label": "Kérelmező képviselőjének címe", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "jogi_erdek", "question": "Mi a jogi érdek a bizonyíték megszerzésére? Milyen tény vagy állapot megállapítása szükséges?"},
            {"id": "szakertoi_kerdesek", "question": "Milyen konkrét kérdésekre kell a szakértőnek válaszolnia? Sorolja fel pontosan."},
            {"id": "vizsgalat_tartalma", "question": "Mi a vizsgálat tárgya és helye? Mit kell megvizsgálni?"},
            {"id": "ellenfél_hianya", "question": "Miért nincs megjelölve ellenfél? (ismeretlen / nem szükséges / b) eset)"},
            {"id": "ugy_elozmenye", "question": "Mi az ügy előzménye? Hogyan keletkezett a kár vagy vita?"},
        ],
        "required_elements": [
            "Kérelmező neve és adatai",
            "Jogi érdek részletes megjelölése (Kjnp. 17. § (1) b) pont)",
            "Szakértő szakterülete és a vizsgálat tárgya",
            "Szakértői kérdések részletes listája",
            "Bizonyítási indítvány",
            "Jogszabályi hivatkozás (Kjnp. 17. § (3))",
        ],
    },
    {
        "template_type": "elozetes_biz_szakerto_beadvany",
        "display_name": "Előzetes bizonyítás – szakértő kirendelése (eljárás folyamán)",
        "extra_fields": [
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "szakerto_kompetencia", "label": "Szakértő szakterülete", "category": "Szakértő", "required": True},
            {"key": "vizsgalat_targya", "label": "Vizsgálat tárgya", "category": "Szakértő", "required": True},
            {"key": "vizsgalat_helye", "label": "Vizsgálat helye", "category": "Szakértő", "required": True},
            {"key": "szakertoi_kerdesek", "label": "Szakértői kérdések", "category": "Szakértő", "required": True},
            {"key": "kerelmezett_kepviselo_nev", "label": "Képviselő neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezett_kepviselo_cim", "label": "Képviselő címe", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "szakertoi_cel", "question": "Mi a szakértői vizsgálat célja? Mit kell a szakértőnek bizonyítani?"},
            {"id": "szakertoi_kerdesek", "question": "Milyen konkrét kérdésekre kell a szakértőnek válaszolnia?"},
            {"id": "vizsgalat_targyanak_helye", "question": "Hol és mi a vizsgálat tárgya? Ki biztosít hozzáférést a szakértőnek?"},
            {"id": "ugy_elozmenye", "question": "Mi az előzetes bizonyítási eljárás eddigi menete? Mi a vita lényege?"},
            {"id": "hozzaferes", "question": "Hogyan biztosítja a vizsgálat lehetőségét? Mit bocsát a szakértő rendelkezésére?"},
        ],
        "required_elements": [
            "Kérelmező/kérelmezett neve és adatai",
            "Ügyszám megjelölése",
            "Szakértő szakterülete",
            "Vizsgálat tárgya és helye",
            "Szakértői kérdések listája",
            "Hozzáférés biztosításának nyilatkozata",
            "Jogszabályi hivatkozás (Kjnp. 17. § (3), Kjnp. 21. §)",
        ],
    },
    {
        "template_type": "tanu_vallomas_megtagadas",
        "display_name": "Tanúvallomás megtagadása",
        "extra_fields": [
            {"key": "tanu_nev", "label": "Tanú neve", "category": "Tanú", "required": True},
            {"key": "tanu_cim", "label": "Tanú lakóhelye", "category": "Tanú", "required": True},
            {"key": "tanu_szuletes", "label": "Tanú születési helye, ideje", "category": "Tanú", "required": True},
            {"key": "tanu_anya", "label": "Tanú anyja neve", "category": "Tanú", "required": True},
            {"key": "tanu_telefon", "label": "Tanú telefonszáma", "category": "Tanú", "required": False},
            {"key": "tanu_email", "label": "Tanú e-mail", "category": "Tanú", "required": False},
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "megtagadas_oka", "label": "Megtagadás oka (pl. ügyvédi titok)", "category": "Ügy", "required": True},
        ],
        "questions": [
            {"id": "megtagadas_jogalapja", "question": "Mi a vallomásmegtagadás jogi alapja? (pl. ügyvédi titok, orvosi titok, hozzátartozói mentesség)"},
            {"id": "titoktar_kotelezettseg", "question": "Milyen titoktartási kötelezettség terheli a tanút? Melyik jogszabály alapján?"},
            {"id": "felmentest_ker", "question": "Kér-e felmentést a titoktartás alól? Ha igen, milyen feltételek esetén tesz vallomást?"},
            {"id": "ugy_lenyege", "question": "Mi az ügy tárgya, amelyben tanúként idézték? Mi az összefüggés a titoktartással?"},
        ],
        "required_elements": [
            "Tanú neve és adatai",
            "Ügyszám megjelölése",
            "Megtagadás oka és jogi alapja",
            "Titoktartási kötelezettség jogszabályi hivatkozása",
            "Feltételes vallomástételi nyilatkozat (ha releváns)",
        ],
    },
    {
        "template_type": "elozetes_biz_tanu_inditvany",
        "display_name": "Előzetes bizonyítás – tanúbizonyítási indítvány",
        "extra_fields": [
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "tanu_nev", "label": "Tanú neve", "category": "Tanú", "required": True},
            {"key": "tanu_szuletes", "label": "Tanú születési adatai", "category": "Tanú", "required": False},
            {"key": "bizonyitando_teny", "label": "Bizonyítandó tény", "category": "Ügy", "required": True},
            {"key": "surgo_ok", "label": "Sürgősség oka (ha sürgős)", "category": "Ügy", "required": False},
            {"key": "kerelmezett_kepviselo_nev", "label": "Képviselő neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezett_kepviselo_cim", "label": "Képviselő címe", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "tanu_tudomasa", "question": "Mit tud a tanú az ügyről? Hogyan szerzett tudomást a bizonyítandó tényről?"},
            {"id": "bizonyitando_teny", "question": "Pontosan mit kíván bizonyítani a tanúvallomással?"},
            {"id": "surgo_ok", "question": "Miért szükséges sürgősen meghallgatni a tanút? (pl. egészségi állapot romlása, külföldi tartózkodás)"},
            {"id": "ugy_lenyege", "question": "Mi az ügy tárgya? Mi a vita a felek között?"},
        ],
        "required_elements": [
            "Kérelmező/kérelmezett neve",
            "Ügyszám megjelölése",
            "Tanú neve és adatai (külön mellékletként is elfogadható)",
            "Bizonyítandó tény megjelölése",
            "Sürgősség indoka (ha releváns)",
            "Jogszabályi hivatkozás (Pp. 284-299. §)",
        ],
    },
    {
        "template_type": "elozetes_biz_okirat_inditvany",
        "display_name": "Előzetes bizonyítás – okirati bizonyítási indítvány",
        "extra_fields": [
            {"key": "ugyszam", "label": "Ügyszám", "category": "Ügy", "required": True},
            {"key": "okirat_megnevezese", "label": "Okirat megnevezése", "category": "Okirat", "required": True},
            {"key": "bizonyitando_teny", "label": "Bizonyítandó tény", "category": "Okirat", "required": True},
            {"key": "jarmu_rendszam", "label": "Jármű rendszáma (ha releváns)", "category": "Tárgy", "required": False},
            {"key": "jarmu_alvaz", "label": "Alvázszám (ha releváns)", "category": "Tárgy", "required": False},
            {"key": "kerelmezett_kepviselo_nev", "label": "Képviselő neve", "category": "Képviselők", "required": False},
            {"key": "kerelmezett_kepviselo_cim", "label": "Képviselő címe", "category": "Képviselők", "required": False},
        ],
        "questions": [
            {"id": "okirat_tartalma", "question": "Milyen okiratot kívánsz becsatolni? Mit tartalmaz ez az okirat?"},
            {"id": "bizonyitando_teny", "question": "Pontosan mit bizonyít ez az okirat az ügyben?"},
            {"id": "okirat_birtoka", "question": "Az okirat a beadványozó birtokában van-e? Csatolva lesz a beadványhoz?"},
            {"id": "ugy_elozmenye", "question": "Mi az előzetes bizonyítási eljárás eddigi menete? Mit rendelt el eddig a közjegyző?"},
        ],
        "required_elements": [
            "Kérelmező/kérelmezett neve",
            "Ügyszám megjelölése",
            "Okirat megnevezése",
            "Bizonyítandó tény megjelölése",
            "Okirat csatolásának bejelentése",
            "Jogszabályi hivatkozás (Pp. 267. §, Pp. 275. §, Pp. 320. §)",
        ],
    },
]


def _create_docx_template(template_type: str, display_name: str) -> str:
    """Létrehozza a DOCX sablonfájlt és visszaadja az elérési útját."""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{template_type}.docx"
    filepath = TEMPLATES_DIR / filename

    doc = Document()

    # Margók beállítása
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    # Közjegyző adatai – jobbra igazítva, a cím előtt
    kozjegyzo_para = doc.add_paragraph()
    kozjegyzo_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    kozjegyzo_run = kozjegyzo_para.add_run("{{ kozjegyzo_nev }} részére\n{{ kozjegyzo_cim }}")
    kozjegyzo_run.font.name = "Times New Roman"
    kozjegyzo_run.font.size = Pt(12)

    doc.add_paragraph()

    # Felek táblázata: bal = kérelmező, jobb = kérelmezett
    header_table = doc.add_table(rows=1, cols=2)
    header_table.style = "Table Grid"
    cell_left = header_table.cell(0, 0)
    cell_right = header_table.cell(0, 1)
    cell_left.text = "Kérelmező:\n{{ kerelmezo_nev }}\n{{ kerelmezo_cim }}"
    cell_right.text = "Kérelmezett:\n{{ kerelmezett_nev }}\n{{ kerelmezett_cim }}"
    for cell in [cell_left, cell_right]:
        for para in cell.paragraphs:
            for run in para.runs:
                run.font.name = "Times New Roman"
                run.font.size = Pt(12)

    doc.add_paragraph()

    # Cím
    title_para = doc.add_paragraph(display_name.upper())
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_para.runs[0]
    title_run.font.name = "Times New Roman"
    title_run.font.size = Pt(14)
    title_run.bold = True

    doc.add_paragraph()

    # Tényállás szekció
    p1 = doc.add_paragraph("I. TÉNYÁLLÁS")
    p1.runs[0].bold = True
    p1.runs[0].font.name = "Times New Roman"
    p1.runs[0].font.size = Pt(12)

    tenyallas_para = doc.add_paragraph("{{ LLM_TENYALLAS }}")
    tenyallas_para.runs[0].font.name = "Times New Roman"
    tenyallas_para.runs[0].font.size = Pt(12)

    doc.add_paragraph()

    # Jogi érvelés szekció
    p2 = doc.add_paragraph("II. JOGI ÉRVELÉS")
    p2.runs[0].bold = True
    p2.runs[0].font.name = "Times New Roman"
    p2.runs[0].font.size = Pt(12)

    jogi_para = doc.add_paragraph("{{ LLM_JOGI_ERVEL }}")
    jogi_para.runs[0].font.name = "Times New Roman"
    jogi_para.runs[0].font.size = Pt(12)

    doc.add_paragraph()

    # Kérelem szekció
    p3 = doc.add_paragraph("III. KÉRELEM")
    p3.runs[0].bold = True
    p3.runs[0].font.name = "Times New Roman"
    p3.runs[0].font.size = Pt(12)

    kerelem_para = doc.add_paragraph("{{ LLM_KERELEM }}")
    kerelem_para.runs[0].font.name = "Times New Roman"
    kerelem_para.runs[0].font.size = Pt(12)

    doc.add_paragraph()
    doc.add_paragraph()

    # Aláírás blokk
    sig_para = doc.add_paragraph("{{ alairas_hely_datum }}")
    sig_para.runs[0].font.name = "Times New Roman"
    sig_para.runs[0].font.size = Pt(12)

    doc.add_paragraph()

    sig_line = doc.add_paragraph("_" * 40)
    sig_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sig_line.runs[0].font.name = "Times New Roman"
    sig_line.runs[0].font.size = Pt(12)

    name_para = doc.add_paragraph("{{ kerelmezo_nev }}")
    name_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    name_para.runs[0].font.name = "Times New Roman"
    name_para.runs[0].font.size = Pt(12)

    doc.save(str(filepath))
    return f"app/static/docx_templates/{filename}"


def seed_templates(db: Session) -> None:
    """Idempotens: csak ha még nem létezik a rekord. Meglévőknél required_elements frissítése."""
    existing = {t.template_type for t in db.query(DocumentTemplate).all()}

    for tpl_data in TEMPLATES_DATA:
        if tpl_data["template_type"] in existing:
            # Frissítjük a required_elements-t a már létező template-eknél is
            existing_tpl = db.query(DocumentTemplate).filter_by(
                template_type=tpl_data["template_type"]
            ).first()
            if existing_tpl:
                existing_tpl.required_elements_json = json.dumps(
                    tpl_data["required_elements"], ensure_ascii=False
                )
            continue

        docx_path = _create_docx_template(tpl_data["template_type"], tpl_data["display_name"])

        all_fields = COMMON_FIELDS + tpl_data["extra_fields"]

        template = DocumentTemplate(
            template_type=tpl_data["template_type"],
            display_name=tpl_data["display_name"],
            docx_template_path=docx_path,
            example_text=_load_example_text(tpl_data["template_type"]),
            form_fields_json=json.dumps(all_fields, ensure_ascii=False),
            questions_json=json.dumps(tpl_data["questions"], ensure_ascii=False),
            required_elements_json=json.dumps(tpl_data["required_elements"], ensure_ascii=False),
        )
        db.add(template)

    db.commit()
