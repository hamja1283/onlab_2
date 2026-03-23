#!/usr/bin/env python3
"""Dokumentumgenerátor teszt – mind a 10 template

Cél: minden template min. 80% tapasztalt jogász értékelés szerint.
Futtatás az onlab-app könyvtárból:
    .\.venv\Scripts\python.exe test_all_templates.py
"""

import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
except ImportError:
    pass

TEST_DB_PATH = ROOT / "data" / "test_all.db"
TEST_DB_PATH.parent.mkdir(exist_ok=True)
os.environ["DATABASE_PATH"] = str(TEST_DB_PATH)

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base
import app.models.case, app.models.document, app.models.extracted_field
import app.models.conversation, app.models.message, app.models.raw_text
import app.models.generated_document, app.models.document_template

from app.models.case import Case
from app.models.document_template import DocumentTemplate
from app.models.generated_document import GeneratedDocument, GeneratedDocField
from app.seeds.template_seeder import seed_templates
from app.services.generator_service import run_generation
from app.services.llm_service import get_llm_service

import google.generativeai as genai

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("test_all")

OUT_DIR = ROOT / "data" / "test_outputs"
OUT_DIR.mkdir(exist_ok=True)

# ══════════════════════════════════════════════════════════════════════════════
# TEST ADATOK – mind a 10 template
# ══════════════════════════════════════════════════════════════════════════════

ALL_TEST_CASES = {

    # ── 1. Előzetes bizonyítás – tanúmeghallgatás ─────────────────────────────
    "elozetels_bizonyitas_tanu": {
        "case_summary": (
            "Gépjármű kellékszavatossági vita: Dr. Kovács Péter 2023. június 3-án vásárolt "
            "egy RZS-567 rendszámú Toyota Yaris Hybridet Szabó Lászlótól 3 800 000 Ft-ért. "
            "A szakvélemény szerint a fékrendszer hibája az átadás előtt fennállt. "
            "A kizárólagos tanú, Dr. Fekete Mária Parkinson-beteg, állapota 1–2 éven belül "
            "kritikusan romlik."
        ),
        "form_data": {
            "kerelmezo_nev": "Dr. Kovács Péter",
            "kerelmezo_cim": "1052 Budapest, Váci utca 42. II/5.",
            "kerelmezo_szuletes": "Budapest, 1978. március 14.",
            "kerelmezo_anya": "Horváth Erzsébet",
            "kerelmezo_email": "kovacs.peter@email.hu",
            "kerelmezo_telefon": "+36 30 555 1234",
            "kerelmezett_nev": "Szabó László",
            "kerelmezett_cim": "1134 Budapest, Dózsa György út 18. III/12.",
            "kozjegyzo_nev": "Dr. Molnár Katalin",
            "kozjegyzo_cim": "1054 Budapest, Alkotmány utca 7.",
            "alairas_hely_datum": "Budapest, 2024. február 15.",
            "tanu_nev": "Dr. Fekete Mária",
            "tanu_cim": "1141 Budapest, Örs vezér tere 5. II/8.",
            "jarmu_rendszam": "RZS-567",
            "jarmu_alvaz": "JTDBW923400231456",
            "vetelar": "3 800 000 Ft",
            "szerzodes_datum": "2023. június 3.",
        },
        "qa_answers": {
            "cel": (
                "A tanúvallomással bizonyítani kívánom, hogy az eladó (Szabó László) az adásvételi "
                "szerződés megkötésekor tudott a Toyota Yaris Hybrid fékrendszerének hibájáról. "
                "Dr. Fekete Mária jelen volt az átadásnál és hallotta az eladó nyilatkozatait."
            ),
            "veszelyhely": (
                "Dr. Fekete Mária 2022 óta G20 – Parkinson-kórban szenved, Hoehn–Yahr II–III. stádiumban. "
                "Kezelőorvosa Dr. Varga Tibor (Semmelweis Egyetem Neurológiai Klinika) 2024. január 20-ai "
                "igazolása szerint a betegség 1–2 éven belül várható progressziója miatt a tanú "
                "vallomásképessége belátható időn belül jelentősen romlik."
            ),
            "ugy_lenyege": (
                "Dr. Kovács Péter 2023. június 3-án vásárolta meg Szabó Lászlótól a RZS-567 rendszámú "
                "Toyota Yaris Hybrid gépkocsit (alvázszám: JTDBW923400231456) 3 800 000 Ft-ért. "
                "Az átadás a 1134 Budapest, Dózsa György út 18. szám alatt történt, "
                "tanúként Dr. Fekete Mária volt jelen."
            ),
            "vita_oka": (
                "Az Autó-Tech Kft. 2023. szeptember 12-ei JK-2023/456 számú szakvéleménye szerint "
                "a hátsó fékbetétek vastagsága 0,8 mm volt (előírt minimum: 3,0 mm), ami az átadás "
                "előtt fennállt. Kérelmező 2023. szeptember 20-ai felszólítólevelére nem reagáltak. "
                "A javítási költség 410 000–530 000 Ft."
            ),
            "tanu_vallomasa": (
                "Dr. Fekete Mária hallotta, hogy az eladó kijelentette: 'a jármű teljesen rendben van'. "
                "A tanú látott egy szervizkönyvet, amelyet az eladó rövid ideig mutatott, majd visszavett. "
                "Vallomása közvetlenül bizonyítja az eladó megtévesztő magatartását."
            ),
            "bizonyitek_tipusa": (
                "Mellékletek: 1) Adásvételi szerződés (2023. június 3.); "
                "2) Autó-Tech Kft. JK-2023/456 szakvélemény (2023. szeptember 12.); "
                "3) Dr. Varga Tibor orvosi igazolása (2024. január 20., Semmelweis Neurológiai Klinika); "
                "4) Felszólítólevél másolata (2023. szeptember 20.)."
            ),
        },
        "extra_context": "Jogi képviselő nélkül járok el. Az eljárás célja a bizonyítási veszélyhelyzet miatti előzetes bizonyítás elrendelése.",
    },

    # ── 2. Előzetes bizonyítás – szakértő kirendelése ─────────────────────────
    "elozetels_bizonyitas_szakerto": {
        "case_summary": (
            "Nagy Zoltán 2023. október 10-én vásárolt egy KXB-441 rendszámú Honda Civic-et "
            "Fekete Autó Kft-től 4 200 000 Ft-ért. Három hónap után az automatikus váltó meghibásodott. "
            "A kérelmező szakértői vizsgálatot kíván elrendeltetni a hiba eredetének megállapítása végett."
        ),
        "form_data": {
            "kerelmezo_nev": "Nagy Zoltán",
            "kerelmezo_cim": "1117 Budapest, Irinyi József utca 34. IV/14.",
            "kerelmezo_szuletes": "Győr, 1985. július 22.",
            "kerelmezo_anya": "Tóth Katalin",
            "kerelmezo_email": "nagy.zoltan@email.hu",
            "kerelmezo_telefon": "+36 20 444 5678",
            "kerelmezett_nev": "Fekete Autó Kft.",
            "kerelmezett_cim": "1106 Budapest, Fehér út 10.",
            "kozjegyzo_nev": "Dr. Bíró Tamás",
            "kozjegyzo_cim": "1051 Budapest, Dorottya utca 4.",
            "alairas_hely_datum": "Budapest, 2024. március 5.",
            "jarmu_rendszam": "KXB-441",
            "jarmu_alvaz": "SHHFK274XDU123789",
            "elleg_osszeg": "4 200 000 Ft",
            "szerzodes_datum": "2023. október 10.",
        },
        "qa_answers": {
            "szakertoi_cel": (
                "A szakértői vizsgálat célja megállapítani, hogy a Honda Civic automatikus váltójának "
                "meghibásodása (2024. január 8.) az átadás előtt fennálló rejtett gyártási hibából ered-e, "
                "vagy használat közbeni kopásból. Az AutoSzaki Kft. 2024. február 2-ai SZ-2024/012 számú "
                "szakvéleménye szerint a váltó olajnyomása 3,2 bar volt (előírt: minimum 8 bar), "
                "ami nem normális kopásra utal, javítási költség 650 000–820 000 Ft."
            ),
            "vita_oka": (
                "Kérelmező a 2024. február 12-ei felszólítólevelére az eladó nem reagált. "
                "Az eladó vitatja, hogy a hiba az átadás előtt fennállt. "
                "Kérelmező jogi érdeke a hiba eredetének közjegyző által rögzített megállapítása, "
                "mert az esetleges perben ez lesz a fő bizonyíték."
            ),
            "ugy_elozmenye": (
                "Az adásvételi szerződést 2023. október 10-én kötötték, a jármű átadása ugyanaznap történt "
                "a Fehér út 10. szám alatt. Kérelmező a járművet üzleti célra (futárszolgálat) "
                "használta, napi 80-100 km. A váltóhiba 2024. január 8-án, 91 nappal az átadás után "
                "lépett fel; a Ptk. 6:162. § (1) szerinti 6 hónapos vélelem az eladót terheli."
            ),
            "szakertoi_kerdesek": (
                "1. A váltó meghibásodása az átadás előtt fennálló rejtett hibából ered-e? "
                "2. Mekkora volt az olajnyomás az átadás idején? "
                "3. A 3,2 bar olajnyomás normális használati kopással magyarázható-e 91 nap alatt? "
                "4. Mennyi a javítás becsült költsége? "
                "5. Mekkora az esetleges értékcsökkenés a hiba következtében?"
            ),
            "bizonyitek_tipusa": (
                "Mellékletek: 1) Adásvételi szerződés (2023. október 10.); "
                "2) AutoSzaki Kft. SZ-2024/012 szakvélemény (2024. február 2.); "
                "3) Felszólítólevél (2024. február 12.); "
                "4) Fényképek a meghibásodásról (8 db)."
            ),
        },
        "extra_context": (
            "A jármű jelenleg a kérelmező telephelyén áll, a szakértő számára hozzáférhető. "
            "Jogi képviselő nélkül járok el, az eljárás helye a kérelmező lakóhelye szerint illetékes közjegyző."
        ),
    },

    # ── 3. Közjegyző kizárása ─────────────────────────────────────────────────
    "kozjegyzo_kizarasa": {
        "case_summary": (
            "Dr. Somogyi Béla közjegyző előtt KJ-2024/123 ügyszámon előzetes bizonyítási eljárás folyik "
            "Varga Péter kérelmező és Horváth László kérelmezett között. "
            "Utólag derült ki, hogy Dr. Somogyi Béla 2023-ban ugyanebben az ügyben mediátorként vett részt, "
            "ezért kizárása indokolt."
        ),
        "form_data": {
            "kerelmezo_nev": "Varga Péter",
            "kerelmezo_cim": "1032 Budapest, Bécsi út 122. II/8.",
            "kerelmezo_szuletes": "Pécs, 1975. november 3.",
            "kerelmezo_anya": "Szabó Ildikó",
            "kerelmezo_email": "varga.peter@email.hu",
            "kerelmezo_telefon": "+36 30 777 2345",
            "kerelmezett_nev": "Horváth László",
            "kerelmezett_cim": "1121 Budapest, Normafa út 7.",
            "kozjegyzo_nev": "Dr. Somogyi Béla",
            "kozjegyzo_cim": "1054 Budapest, Hold utca 3.",
            "alairas_hely_datum": "Budapest, 2024. március 10.",
            "ugyszam": "KJ-2024/123",
            "kizarando_kozjegyzo": "Dr. Somogyi Béla",
            "vegzes_datum": "2024. február 28.",
            "kizarasi_ok": "közvetítői eljárásban való korábbi részvétel",
            "kerelmezo_kepviselo_nev": "",
            "kerelmezo_kepviselo_cim": "",
            "kerelmezett_kepviselo_nev": "",
        },
        "qa_answers": {
            "eredeti_ugyszam": (
                "A KJ-2024/123 ügyszámon Dr. Somogyi Béla közjegyző előtt folyik az előzetes bizonyítási "
                "eljárás, amelyet kérelmező 2024. január 15-én indított gépjármű kellékszavatossági "
                "igénye alátámasztása céljából."
            ),
            "kizarasi_ok": (
                "Dr. Somogyi Béla 2023. szeptember 5-én és 2023. október 12-én a felek közötti "
                "mediációs eljárásban mediátorként vett részt (mediációs eljárás száma: MED-2023/456). "
                "A Kjnp. 8. § és a közjegyzőkről szóló 1991. évi XLI. törvény 21. § (1) bekezdés "
                "alapján, aki korábban közvetítői eljárásban vett részt, kizárt az eljárásból."
            ),
            "elozetes_eljaras": (
                "Dr. Somogyi Béla mediátorként mindkét fél meghallgatásán részt vett, megismerte "
                "az ügy részleteit és a felek álláspontját. Ezt az információt az eljáró közjegyző "
                "nem ismerheti meg, mert az elfogultságát és a pártatlanságát sérti."
            ),
            "vegzes_tartalma": (
                "A 2024. február 28-ai végzésével Dr. Somogyi Béla tanúkihallgatást rendelt el "
                "2024. április 15-re. Kérelmező az eljárás folytatása előtt kéri a kizárásról "
                "szóló döntést, hogy az eljárás jogsértő módon ne folytatódjon."
            ),
            "jogserto_magatartas": (
                "A Kjnp. 8. § és a Kjnp. 2. § (1) bekezdése alapján a közjegyző köteles kizárását "
                "kérelmezni, ha korábban az üggyel összefüggő közvetítői eljárásban vett részt. "
                "A kizárás elmaradása a pártatlan eljáráshoz való alapvető jogot sérti."
            ),
        },
        "extra_context": "Kérjük a kizárási kérelmet soron kívül elbírálni, mivel az eljárás legközelebbi határnapja 2024. április 15.",
    },

    # ── 4. Ellenfél nyilatkozata – törvényes akadály ──────────────────────────
    "elozetes_biz_ellenfel_akadaly": {
        "case_summary": (
            "KJ-2024/89 ügyszámon előzetes bizonyítási eljárás folyik. "
            "A kérelmező (Nagy Zoltán) előzetes bizonyítást kíván elrendeltetni. "
            "Az ellenfél (Fekete Autó Kft.) jelzi, hogy ugyanebben az ügyben polgári per "
            "már folyamatban van a Budapest Környéki Törvényszéken (P-2024/234 ügyszámon), "
            "ami törvényes akadályt képez."
        ),
        "form_data": {
            "kerelmezo_nev": "Nagy Zoltán",
            "kerelmezo_cim": "1117 Budapest, Irinyi József utca 34. IV/14.",
            "kerelmezo_szuletes": "Győr, 1985. július 22.",
            "kerelmezo_anya": "Tóth Katalin",
            "kerelmezo_email": "",
            "kerelmezo_telefon": "",
            "kerelmezett_nev": "Fekete Autó Kft.",
            "kerelmezett_cim": "1106 Budapest, Fehér út 10.",
            "kozjegyzo_nev": "Dr. Bíró Tamás",
            "kozjegyzo_cim": "1051 Budapest, Dorottya utca 4.",
            "alairas_hely_datum": "Budapest, 2024. március 12.",
            "ugyszam": "KJ-2024/89",
            "akadaly_tipusa": "folyamatban lévő polgári per ugyanabban az ügyben",
            "per_birosag": "Budapest Környéki Törvényszék (P-2024/234)",
            "kerelmezett_kepviselo_nev": "Dr. Kiss Ádám ügyvéd",
            "kerelmezett_kepviselo_cim": "1051 Budapest, Október 6. utca 7.",
        },
        "qa_answers": {
            "akadaly_lenyege": (
                "A Budapest Környéki Törvényszéken P-2024/234 ügyszámon 2024. február 20-án "
                "benyújtott keresetlevél alapján polgári per folyamatban van ugyanabban az ügyben. "
                "A Kjnp. 17. § (2) bekezdése és a Pp. 337. § (2) bekezdése alapján az előzetes "
                "bizonyítás nem rendelhető el, ha a per már megindult."
            ),
            "per_elozmenye": (
                "A keresetlevelet Nagy Zoltán nyújtotta be 2024. február 20-án, pertárgy: "
                "kellékszavatossági igény (4 200 000 Ft + 650 000–820 000 Ft javítási költség). "
                "A per tárgya teljesen megegyezik az előzetes bizonyítás tárgyával – a KXB-441 "
                "rendszámú Honda Civic automatikus váltójának hibájával."
            ),
            "ugy_lenyege": (
                "A kérelmező egy Honda Civic (KXB-441) gépjárművet vásárolt 2023. október 10-én "
                "4 200 000 Ft-ért, majd váltóhiba keletkezett. Az előzetes bizonyítás iránti kérelemben "
                "szakértői vizsgálatot kíván elrendeltetni a hiba eredetének megállapítása végett."
            ),
            "kerelem_tartalma": (
                "Kérjük a Tisztelt Közjegyzőt, hogy az előzetes bizonyítás iránti kérelmet "
                "utasítsa el, mivel a Kjnp. 17. § (2) bekezdése és a Pp. 337. §-a alapján "
                "törvényes akadály áll fenn: az ügyben polgári per folyamatban van."
            ),
        },
        "extra_context": "Dr. Kiss Ádám ügyvéd útján, a kérelmezett meghatalmazottjaként nyújtjuk be e nyilatkozatot.",
    },

    # ── 5. Ellenfél nyilatkozata – nincs akadály, beleegyezik ────────────────
    "elozetes_biz_ellenfel_beleegyezik": {
        "case_summary": (
            "KJ-2024/90 ügyszámon a kérelmező (Balog Csaba) szakértői vizsgálatot kér egy "
            "MNP-889 rendszámú Volkswagen Golf vonatkozásában. "
            "Az ellenfél (Fekete Kereskedés Bt.) nyilatkozik, hogy nincs törvényes akadály "
            "és beleegyezik a vizsgálatba."
        ),
        "form_data": {
            "kerelmezo_nev": "Balog Csaba",
            "kerelmezo_cim": "1043 Budapest, Árpád út 55. I/3.",
            "kerelmezo_szuletes": "Miskolc, 1990. február 14.",
            "kerelmezo_anya": "Fekete Margit",
            "kerelmezo_email": "",
            "kerelmezo_telefon": "",
            "kerelmezett_nev": "Fekete Kereskedés Bt.",
            "kerelmezett_cim": "1211 Budapest, Csepeli út 22.",
            "kozjegyzo_nev": "Dr. Vásárhelyi Éva",
            "kozjegyzo_cim": "1054 Budapest, Széchenyi tér 8.",
            "alairas_hely_datum": "Budapest, 2024. március 8.",
            "ugyszam": "KJ-2024/90",
            "vizsgalat_targya": "MNP-889 rendszámú Volkswagen Golf fékrendszere és futóműve",
            "jarmu_rendszam": "MNP-889",
            "jarmu_alvaz": "WVWZZZ1KZAM123456",
            "kerelmezett_kepviselo_nev": "",
            "kerelmezett_kepviselo_cim": "",
        },
        "qa_answers": {
            "beleegyezes_tetelei": (
                "A Fekete Kereskedés Bt. beleegyezik abba, hogy a közjegyző által kirendelt "
                "igazságügyi gépjármű-szakértő megvizsgálja az MNP-889 rendszámú Volkswagen Golf "
                "fékrendszerét és futóművét. Nincs ellenvetése a vizsgálat elvégzése ellen."
            ),
            "vizsgalat_targyanak_helye": (
                "A jármű jelenleg a kérelmező tulajdonában van, 1043 Budapest, Árpád út 55. szám "
                "alatt tárolva. A kérelmező vállalta, hogy a vizsgálat napján a járművet a "
                "szakértő rendelkezésére bocsátja, hozzáférést biztosít és jelen lesz."
            ),
            "ugy_lenyege": (
                "Balog Csaba 2023. november 20-án vásárolta meg az MNP-889 rendszámú "
                "Volkswagen Golfot 3 100 000 Ft-ért. 2024. január végén fékcsikorgás és "
                "megnövekedett fékút jelentkezett. A Motorex Kft. 2024. február 15-ei "
                "MX-2024/34 szakvéleménye szerint a fékkorongok vastagsága 6,2 mm volt "
                "(minimális határ: 12 mm), javítási költség 310 000–390 000 Ft."
            ),
            "akadaly_hianya": (
                "Nyilatkozunk, hogy az ügyben sem bírósági per, sem más közjegyző előtt "
                "nemperes eljárás nincs folyamatban. A Kjnp. 9. § (1) bekezdése és a "
                "Pp. 337. § alapján törvényes akadály nem áll fenn az előzetes bizonyítással szemben."
            ),
        },
        "extra_context": "A kérelmezett saját jogán, jogi képviselő nélkül nyilatkozik. A vizsgálat elvégzéséhez minden szükséges feltételt biztosít.",
    },

    # ── 6. Előzetes bizonyítás – szakértő (jogi érdek, ellenfél nélkül) ──────
    "elozetes_biz_szakerto_jogi_erdek": {
        "case_summary": (
            "Horváth Béla lakóházát (1152 Budapest, Petőfi út 34., hrsz. 12345/A) "
            "a szomszéd telken 2023 novemberétől folyó építési munkálatok következtében "
            "repedések és süllyedés érte. A szomszéd ismeretlen építtető(k) – ellenfél nem "
            "azonosítható –, ezért jogi érdek alapján, ellenfél megjelölése nélkül kér "
            "szakértői bizonyítást az állapot rögzítésére."
        ),
        "form_data": {
            "kerelmezo_nev": "Horváth Béla",
            "kerelmezo_cim": "1152 Budapest, Petőfi út 34.",
            "kerelmezo_szuletes": "Budapest, 1962. szeptember 30.",
            "kerelmezo_anya": "Molnár Erzsébet",
            "kerelmezo_email": "horvath.bela@email.hu",
            "kerelmezo_telefon": "+36 70 333 9876",
            "kerelmezett_nev": "",
            "kerelmezett_cim": "",
            "kozjegyzo_nev": "Dr. Fekete Zsuzsa",
            "kozjegyzo_cim": "1151 Budapest, Wesselényi utca 11.",
            "alairas_hely_datum": "Budapest, 2024. március 1.",
            "szakerto_kompetencia": "igazságügyi építészeti és statikai szakértő",
            "vizsgalat_targya": "1152 Budapest, Petőfi út 34. hrsz. 12345/A alatti lakóház állapota, repedések, süllyedés mértéke",
            "vizsgalat_helye": "1152 Budapest, Petőfi út 34. (hrsz. 12345/A)",
            "szakertoi_kerdesek": (
                "1. Milyen repedések és süllyedések keletkeztek az épületen? "
                "2. A károk a szomszéd telken folyó építési munkálatokkal okozati összefüggésben állnak-e? "
                "3. Mekkora az épület értékcsökkenése? "
                "4. Mi a helyreállítás becsült költsége?"
            ),
            "kerelmezo_fajtaja": "magánszemély",
            "kerelmezo_kepviselo_nev": "",
            "kerelmezo_kepviselo_cim": "",
        },
        "qa_answers": {
            "jogi_erdek": (
                "Kérelmező jogi érdeke, hogy az ingatlanán keletkezett károk mértéke, eredete és "
                "az okozati összefüggés a szomszéd építési munkálatokkal hitelt érdemlően rögzítésre "
                "kerüljön. A szomszéd telken az ismeretlen építtető hatóság engedélye nélkül mélyalapozást "
                "végez, az építtető személye jelenleg ismeretlen; az azonosítás után kártérítési igényt "
                "kíván érvényesíteni."
            ),
            "szakertoi_kerdesek": (
                "1. Milyen és mekkora repedések láthatók az épületen (méret, irány, elhelyezkedés)? "
                "2. A 2023. november előtt készített fotókhoz képest milyen változás állapítható meg? "
                "3. Az épület süllyedése mérhető-e és mekkora? "
                "4. Okozati összefüggés fennáll-e a szomszéd telken 2023. november óta folyó munkálatokkal? "
                "5. Az ingatlan piaci értéke mennyivel csökkent? "
                "6. A helyreállítás becsült költsége?"
            ),
            "vizsgalat_tartalma": (
                "A vizsgálat tárgya a kérelmező 1152 Budapest, Petőfi út 34. hrsz. 12345/A alatti "
                "ingatlana. A repedések 2023. december 15-én jelentek meg először, "
                "2024 januárjában súlyosbodtak. A 2024. február 20-ai épületdiagnosztikai felmérés "
                "(Bau-Expert Kft., BE-2024/12) 3,2 cm-es süllyedést és 0,8–1,2 mm szélességű "
                "szerkezeti repedéseket rögzített."
            ),
            "ellenfél_hianya": (
                "Az építési munkálatokat ismeretlen vállalkozó végzi a szomszéd telek tulajdonosa "
                "(1152 Budapest, Petőfi út 36.) engedélyével. Az építtető cég személye a Fejér "
                "Vármegyei Kormányhivatal Építésügyi Osztályánál megindított hatósági eljárásban sem "
                "volt még megállapítható. Ezért ellenfél megjelölése nélkül, a Kjnp. 17. § (3) "
                "bekezdése alapján kérem az eljárás lefolytatását."
            ),
            "ugy_elozmenye": (
                "Kérelmező 2023. december 16-án jelezte a szomszéd telken lévő személyeknek a károkat, "
                "de elutasító választ kapott. A Bau-Expert Kft. 2024. február 20-ai BE-2024/12 "
                "szakvéleménye megállapította a süllyedést és a repedéseket. Az épület azóta is "
                "romlik, további dokumentálás szükséges."
            ),
        },
        "extra_context": "Jogi képviselő nélkül járok el. A vizsgálat elvégzéséhez az ingatlant teljes körűen rendelkezésre bocsátom.",
    },

    # ── 7. Előzetes bizonyítás – szakértő beadvány (eljárás folyamán) ─────────
    "elozetes_biz_szakerto_beadvany": {
        "case_summary": (
            "KJ-2024/91 ügyszámon Dr. Farkas Péter közjegyző előtt előzetes bizonyítási eljárás folyik. "
            "A kérelmező (Szilágyi Gábor) beadvánnyal kéri igazságügyi gépjármű-szakértő kirendelését "
            "az eljárás keretében, és vállalja a jármű hozzáférhetőségét."
        ),
        "form_data": {
            "kerelmezo_nev": "Szilágyi Gábor",
            "kerelmezo_cim": "1181 Budapest, Üllői út 382. II/5.",
            "kerelmezo_szuletes": "Debrecen, 1988. március 25.",
            "kerelmezo_anya": "Kovács Anna",
            "kerelmezo_email": "szilagyi.gabor@email.hu",
            "kerelmezo_telefon": "+36 30 111 4567",
            "kerelmezett_nev": "Autóház Prémium Kft.",
            "kerelmezett_cim": "1182 Budapest, Üllői út 400.",
            "kozjegyzo_nev": "Dr. Farkas Péter",
            "kozjegyzo_cim": "1182 Budapest, Kossuth utca 5.",
            "alairas_hely_datum": "Budapest, 2024. március 15.",
            "ugyszam": "KJ-2024/91",
            "szakerto_kompetencia": "igazságügyi gépjármű-szakértő",
            "vizsgalat_targya": "RRK-223 rendszámú BMW 320i motor és váltó állapota",
            "vizsgalat_helye": "1181 Budapest, Üllői út 382. – kérelmező telephelye",
            "szakertoi_kerdesek": (
                "1. A motorban és váltóban talált hibák az átadás előtt fennálltak-e? "
                "2. A hibák normális használatból erednek-e? "
                "3. Mekkora a javítás becsült költsége?"
            ),
            "kerelmezett_kepviselo_nev": "",
            "kerelmezett_kepviselo_cim": "",
        },
        "qa_answers": {
            "szakertoi_cel": (
                "A KJ-2024/91 ügyszámú eljárásban a kérelmező igazságügyi gépjármű-szakértő "
                "kirendelését kéri, hogy megállapítsák: az RRK-223 rendszámú BMW 320i motor- és "
                "váltóhiba (2024. február 3.) az átadás előtt fennálló gyártási hibából ered-e, "
                "vagy normális kopásból. A Motortech Kft. 2024. február 20-ai MT-2024/55 "
                "szakvéleménye szerint a hengerfej tömítés szivárgást mutat, "
                "javítási költség 480 000–620 000 Ft."
            ),
            "szakertoi_kerdesek": (
                "1. A hengerfej tömítés szivárgása az átadás (2023. november 15.) előtt fennállt-e? "
                "2. A mért olajfogyás (0,8 l/1000 km) normális értéket mutat-e BMW 320i esetén? "
                "3. A váltóban talált forgácsszennyeződés a gyártásból ered-e vagy kopásból? "
                "4. Mennyi a tényleges javítási költség? "
                "5. Van-e értékcsökkenés a hiba következtében?"
            ),
            "vizsgalat_targyanak_helye": (
                "A jármű a kérelmező 1181 Budapest, Üllői út 382. szám alatti telephelyén áll. "
                "Kérelmező vállalja, hogy a vizsgálat napján (amelyet a közjegyző tűz ki) "
                "a járművet a szakértő rendelkezésére bocsátja, és szükség esetén próbaútra is "
                "lehetőséget biztosít."
            ),
            "ugy_elozmenye": (
                "Kérelmező 2023. november 15-én vásárolta meg az RRK-223 BMW 320i-t "
                "Autóház Prémium Kft-től 6 800 000 Ft-ért. A motorhiba 2024. február 3-án "
                "jelentkezett (81 nappal az átadás után), a felszólítólevélre (2024. február 25.) "
                "az eladó nem reagált. Az eljárás 2024. március 1-én indult."
            ),
            "hozzaferes": (
                "Kérelmező a jármű teljes körű vizsgálatához hozzáférést biztosít. "
                "Rendelkezésre bocsátja az adásvételi szerződést, a szervizkönyvet, "
                "a MT-2024/55 szakvéleményt és a 2024. február 25-ei felszólítólevelet. "
                "Próbaút esetén sofőrt és üzemanyagot biztosít."
            ),
        },
        "extra_context": "Jogi képviselő nélkül járok el. A vizsgálat elvégzésére a lehető legkorábbi időpontot kérem.",
    },

    # ── 8. Tanúvallomás megtagadása ───────────────────────────────────────────
    "tanu_vallomas_megtagadas": {
        "case_summary": (
            "KJ-2024/123 ügyszámon Dr. Somogyi Béla közjegyző tanúként idézte be "
            "Dr. Kiss Ádám ügyvédet (1051 Budapest, Október 6. utca 7.), aki korábban "
            "Horváth László kérelmezett képviselője volt. Dr. Kiss Ádám az ügyvédi titoktartási "
            "kötelezettsége alapján megtagadja a vallomástételt."
        ),
        "form_data": {
            "kerelmezo_nev": "Varga Péter",
            "kerelmezo_cim": "1032 Budapest, Bécsi út 122.",
            "kerelmezo_szuletes": "Pécs, 1975. november 3.",
            "kerelmezo_anya": "Szabó Ildikó",
            "kerelmezo_email": "",
            "kerelmezo_telefon": "",
            "kerelmezett_nev": "Horváth László",
            "kerelmezett_cim": "1121 Budapest, Normafa út 7.",
            "kozjegyzo_nev": "Dr. Somogyi Béla",
            "kozjegyzo_cim": "1054 Budapest, Hold utca 3.",
            "alairas_hely_datum": "Budapest, 2024. március 20.",
            "tanu_nev": "Dr. Kiss Ádám",
            "tanu_cim": "1051 Budapest, Október 6. utca 7.",
            "tanu_szuletes": "Budapest, 1970. május 18.",
            "tanu_anya": "Veres Mária",
            "tanu_telefon": "+36 30 888 1234",
            "tanu_email": "kiss.adam@ugyvediiroda.hu",
            "ugyszam": "KJ-2024/123",
            "megtagadas_oka": "ügyvédi titoktartási kötelezettség",
        },
        "qa_answers": {
            "megtagadas_jogalapja": (
                "Dr. Kiss Ádám az ügyvédekről szóló 2017. évi LXXVIII. törvény (Üttv.) 9. § "
                "(1) bekezdése és 10. § (1) bekezdése alapján megtagadja a vallomástételt. "
                "Ügyvédi titoknak minősül minden, amit Dr. Kiss Ádám Horváth László képviselőjeként "
                "megtudott az ügy tárgyáról, a felek tárgyalásairól és a KJ-2024/123 eljárással "
                "összefüggő tényekről."
            ),
            "titoktar_kotelezettseg": (
                "Dr. Kiss Ádám 2023. augusztus – 2024. március között képviselte Horváth Lászlót "
                "a felek közötti jogvitában és a közjegyző előtti eljárásban. "
                "Az Üttv. 9. § (1) bekezdése alapján az ügyvédi titoktartás az ügyvédi "
                "tevékenység körében tudomására jutott minden adatra és tényre kiterjed, "
                "időbeli korlát nélkül. Az ügyfél (Horváth László) nem mentesítette "
                "Dr. Kiss Ádámot a titoktartás alól."
            ),
            "felmentest_ker": (
                "Dr. Kiss Ádám nem kér felmentést a titoktartás alól. Amennyiben Horváth László "
                "írásban felmentést adna az Üttv. 9. § (2) bekezdése alapján, Dr. Kiss Ádám "
                "kész a vallomástételre, de csak az ügyfél által megjelölt körben. "
                "Felmentés hiányában a vallomást megtagadja."
            ),
            "ugy_lenyege": (
                "A KJ-2024/123 ügyszámon gépjármű kellékszavatossági jogvita tárgyában "
                "folyik az előzetes bizonyítási eljárás. Dr. Kiss Ádám Horváth László "
                "kérelmezetti képviselőjeként részt vett a tárgyalásokon és a felek "
                "közötti levelezésben. Az általa megtudott tények ügyvédi titokvédelmet élveznek."
            ),
        },
        "extra_context": "Dr. Kiss Ádám kizárólag a titoktartási kötelezettség fennállásáról tesz nyilatkozatot. A vallomás megtagadásáról kéri a közjegyző határozatát.",
    },

    # ── 9. Tanúbizonyítási indítvány ─────────────────────────────────────────
    "elozetes_biz_tanu_inditvany": {
        "case_summary": (
            "KJ-2024/91 ügyszámon folyó eljárásban Szilágyi Gábor kérelmező tanúbizonyítási "
            "indítványt terjeszt elő. A tanú Balogh Gábor szervizmérnök, aki az RRK-223 "
            "rendszámú BMW 320i utolsó szervizét végezte az eladónál, és tud a jármű "
            "korábbi hibáiról."
        ),
        "form_data": {
            "kerelmezo_nev": "Szilágyi Gábor",
            "kerelmezo_cim": "1181 Budapest, Üllői út 382. II/5.",
            "kerelmezo_szuletes": "Debrecen, 1988. március 25.",
            "kerelmezo_anya": "Kovács Anna",
            "kerelmezo_email": "",
            "kerelmezo_telefon": "",
            "kerelmezett_nev": "Autóház Prémium Kft.",
            "kerelmezett_cim": "1182 Budapest, Üllői út 400.",
            "kozjegyzo_nev": "Dr. Farkas Péter",
            "kozjegyzo_cim": "1182 Budapest, Kossuth utca 5.",
            "alairas_hely_datum": "Budapest, 2024. március 18.",
            "ugyszam": "KJ-2024/91",
            "tanu_nev": "Balogh Gábor",
            "tanu_szuletes": "Budapest, 1982. január 10.",
            "bizonyitando_teny": "Az RRK-223 rendszámú BMW 320i hengerfej tömítésének szivárgása és olajfogyása az eladónál az átadás előtt ismert és dokumentált volt.",
            "surgo_ok": "Balogh Gábor az Autóház Prémium Kft.-nél 2024. április 1-jén lejáró szerződéssel dolgozik, ezután valószínűleg nem érhető el.",
            "kerelmezett_kepviselo_nev": "",
            "kerelmezett_kepviselo_cim": "",
        },
        "qa_answers": {
            "tanu_tudomasa": (
                "Balogh Gábor szervizmérnök az Autóház Prémium Kft. szervizrészlegében dolgozik, "
                "és személyesen végezte az RRK-223 rendszámú BMW 320i 2023. október 20-ai szervizét "
                "(szervizjegy száma: SZ-2023/445). A szervizjegyen rögzítette a hengerfej tömítés "
                "enyhe szivárgását és a 0,6 l/1000 km olajfogyást, de a vezetőség utasítására "
                "ezt az eladó a vásárlónak nem jelezte."
            ),
            "bizonyitando_teny": (
                "A tanúvallomással bizonyítani kívánjuk, hogy: "
                "1) Az eladó (Autóház Prémium Kft.) tudott az RRK-223 BMW hengerfej tömítés "
                "szivárgásáról az átadás előtt; "
                "2) A 2023. október 20-ai szervizjegen (SZ-2023/445) rögzítve volt a hiba; "
                "3) Az eladó szándékosan elhallgatta a vásárló előtt a hibát."
            ),
            "surgo_ok": (
                "Balogh Gábor munkaszerződése 2024. április 1-jén jár le, ezt követően "
                "valószínűleg külföldre költözik (Ausztriába), és nem lesz elérhető. "
                "A szervizjegy (SZ-2023/445) digitálisan van tárolva, amelyet a cég "
                "bármikor törölhet. A bizonyíték elvesztésének valós veszélye áll fenn."
            ),
            "ugy_lenyege": (
                "Szilágyi Gábor 2023. november 15-én vásárolta az RRK-223 BMW 320i-t "
                "6 800 000 Ft-ért, a motorhiba 81 nappal később (2024. február 3.) jelentkezett. "
                "A Pp. 284-299. § alapján tanúbizonyítást kér a szervizmérnök korábbi "
                "tudomásának és az elhallgatás tényének megállapítása végett."
            ),
        },
        "extra_context": "Az indítvánnyal egyidejűleg kérjük a SZ-2023/445 szervizjegy bírósági megőrzésének elrendelését is. Jogi képviselő nélkül járunk el.",
    },

    # ── 10. Okirati bizonyítási indítvány ─────────────────────────────────────
    "elozetes_biz_okirat_inditvany": {
        "case_summary": (
            "KJ-2024/91 ügyszámon folyó eljárásban Szilágyi Gábor kérelmező okirati "
            "bizonyítási indítványt terjeszt elő. Az adásvételi szerződés és a "
            "2023. október 20-ai szervizjegy (SZ-2023/445) csatolásával kívánja bizonyítani "
            "az eladó tudomását a BMW 320i hibájáról."
        ),
        "form_data": {
            "kerelmezo_nev": "Szilágyi Gábor",
            "kerelmezo_cim": "1181 Budapest, Üllői út 382. II/5.",
            "kerelmezo_szuletes": "Debrecen, 1988. március 25.",
            "kerelmezo_anya": "Kovács Anna",
            "kerelmezo_email": "",
            "kerelmezo_telefon": "",
            "kerelmezett_nev": "Autóház Prémium Kft.",
            "kerelmezett_cim": "1182 Budapest, Üllői út 400.",
            "kozjegyzo_nev": "Dr. Farkas Péter",
            "kozjegyzo_cim": "1182 Budapest, Kossuth utca 5.",
            "alairas_hely_datum": "Budapest, 2024. március 18.",
            "ugyszam": "KJ-2024/91",
            "okirat_megnevezese": "Adásvételi szerződés (2023. november 15.) és SZ-2023/445 szervizjegy (2023. október 20.)",
            "bizonyitando_teny": "Az eladó tudott az RRK-223 BMW 320i hengerfej tömítés hibájáról az adásvétel előtt.",
            "jarmu_rendszam": "RRK-223",
            "jarmu_alvaz": "WBA3A5C50DF123456",
            "kerelmezett_kepviselo_nev": "",
            "kerelmezett_kepviselo_cim": "",
        },
        "qa_answers": {
            "okirat_tartalma": (
                "1) Adásvételi szerződés (2023. november 15.): tartalmazza az RRK-223 BMW 320i "
                "adatait, az eladó nyilatkozatát a jármű hibamentességéről és az alvázszámot "
                "(WBA3A5C50DF123456). "
                "2) SZ-2023/445 szervizjegy (2023. október 20.): az Autóház Prémium Kft. saját "
                "szervize által kiállított dokumentum, amely rögzíti a hengerfej tömítés szivárgását "
                "és a 0,6 l/1000 km olajfogyást – mindkét okirat a kérelmező birtokban van."
            ),
            "bizonyitando_teny": (
                "Az adásvételi szerződéssel (2023. november 15.) bizonyítandó, hogy az eladó "
                "írásban nyilatkozott a jármű hibamentességéről, miközben az SZ-2023/445 "
                "szervizjegy (2023. október 20.) igazolja, hogy 26 nappal az eladás előtt "
                "dokumentálva volt a hengerfej tömítés szivárgása. "
                "A két okirat együttesen bizonyítja az eladó megtévesztő magatartását."
            ),
            "okirat_birtoka": (
                "Az adásvételi szerződés másolata a kérelmező birtokában van. "
                "Az SZ-2023/445 szervizjegyet a kérelmező az Autóház Prémium Kft. szervizvezetőjétől "
                "2024. február 28-án kézhez kapta. Mindkét okiratot az indítvánnyal együtt "
                "eredeti példányban csatolja."
            ),
            "ugy_elozmenye": (
                "A KJ-2024/91 eljárás 2024. március 1-én indult. Dr. Farkas Péter közjegyző "
                "2024. március 10-ei végzésével szakértőt rendelt ki. Kérelmező az okirati "
                "indítványt az eljárás keretében terjeszti elő, a Pp. 267. §, 275. § és 320. § "
                "alapján, a szakértői vizsgálatot megalapozó tényállás alátámasztása céljából."
            ),
        },
        "extra_context": "Kérjük az okiratok hiteles másolatának az eljárás irataihoz csatolását és megőrzését. Jogi képviselő nélkül járunk el.",
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# ÉRTÉKELŐ PROMPT (generikus, required_elements alapú)
# ══════════════════════════════════════════════════════════════════════════════

GENERIC_EVAL_PROMPT = """\
Te egy 20+ éves tapasztalattal rendelkező, aktívan praktizáló magyar ügyvéd és igazságügyi szakértő vagy,
aki polgári peres és nemperes eljárásokban jártas, és rendszeresen értékel beadványokat szakértőként.

FONTOS: Légy RENDKÍVÜL SZIGORÚ. Ez egy minőségi ellenőrzés. Olyan szemmel nézd, mintha te lennél az
ellenfél ügyvédje, aki minden hibát meg akar találni, VAGY mintha a bíró/közjegyző szemével néznéd,
aki az iratot befogadja vagy visszautasítja. Ne adj puszta jóindulatból pontot.

Dokumentum típusa: {template_display_name}

Az alábbi HTML formátumú jogi dokumentumot értékeld 0–100 pontos skálán.

━━━ ÉRTÉKELÉSI SZEMPONTOK (összesen 100 pont) ━━━━━━━━━━━━━━━━━━

1. JOGSZABÁLYI HIVATKOZÁSOK HELYESSÉGE (25 pont)
   LEVONÁSOK – mindegyik hibát külön-külön kell levonni:
   - Nem létező §-szám: -10 pont/db (pl. Pp. 207. §, amely nem létezik a 2016-os Pp.-ben)
   - Rossz törvény hivatkozása (pl. Ptk. 3. könyv nemperes eljárásban): -8 pont/db
   - Pontatlan bekezdés (pl. 6:162. § helyett 6:158. §): -5 pont/db
   - Hiányzó kötelező hivatkozás (pl. Kjnp. 4. § illetékesség, Kjnp. 12. § képviselet): -5 pont/db
   - "Tisztelt Bíróság" megszólítás közjegyző előtti eljárásban: AZONNALI -15 pont

2. TARTALOM TELJESSÉGE ÉS PONTOSSÁGA (25 pont)
   Az alábbi kötelező elemek mindegyike megvan-e a dokumentumban:
{required_elements_list}
   LEVONÁSOK:
   - Minden hiányzó kötelező elem: -4 pont/db
   - Kitalált adat (amit egyik bevitelből sem lehet levezetni): -8 pont/db
   - Pontatlan adat (pl. rossz összeg, rossz dátum): -5 pont/db
   - Hiányzó konkrét mért érték (mm, bar, l/1000km), ami a bevitelben szerepelt: -4 pont/db

3. JOGI ÉRVELÉS MINŐSÉGE (25 pont)
   LEVONÁSOK:
   - Sablonos, nem a tényállásra alkalmazott érvelés (copy-paste jogszabály): -8 pont/db
   - Logikai ugrás, hiányzó kapcsolat tény és jogi következmény között: -6 pont/db
   - Jogszabály szó szerinti idézése (parafrazálás helyett): -4 pont/db
   - Az ügy lényege szempontjából irreleváns érvelési elem: -3 pont/db
   - Helyes de hiányos érvelés (pl. csak az egyik jogalap szerepel): -5 pont/db

4. FORMAI MEGFELELÉS (25 pont)
   FONTOS előzetes megjegyzések:
   - A szóközös ezres tagolás (pl. "3 800 000 Ft", "410 000 Ft") HELYES magyar szabvány – NE vond le!
     Csak a pontos tagolás (pl. "3.800.000 Ft") helytelen.
   - A dokumentum végén, a kérelem rész UTÁN elhelyezett kötelező jogi nyilatkozatok (illetékesség,
     jogi képviselet, párhuzamos eljárás kizárása) MINDIG első személyben állnak – ez jogilag helyes,
     NE vond le érte pontot a tényállás/érvelés személyrag-szabálya alapján.
   LEVONÁSOK:
   - Pontos (.) ezres tagolás a törzsszövegben (pl. "3.800.000 Ft"): -5 pont
   - Első/második személyű tényállás vagy jogi érvelés (a kötelező nyilatkozatokon kívül): -6 pont
   - Hiányzó kötelező strukturális elem (pl. nincs mellékletjegyzék, nincs aláírásblokk): -5 pont/db
   - Fejlécben hiányzó kötelező adat (közjegyző neve/cím, ügyszám ha kell): -4 pont/db
   - Helytelen fejezet- vagy alfejezetszámozás: -3 pont

CALIBRÁCIÓ: A 90–100 pont tartomány CSAK akkor adható, ha a dokumentum ügyvédi irodában azonnal
benyújtható lenne, egyetlen érdemi hibával sem. 80–89: jó, de van 1-2 javítandó pont. 70–79: közepes,
több hiba javítandó. 60–69: gyenge, komoly hiányosságokkal. 60 alatt: nem nyújtható be.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

DOKUMENTUM (HTML):
{html}

Válaszolj KIZÁRÓLAG valid JSON-ban:
{{
  "total_score": <0-100 egész szám>,
  "breakdown": {{
    "jogszabalyi_hivatkozasok": <0-25>,
    "tartalom_teljes_pontos": <0-25>,
    "jogi_erv_minoseg": <0-25>,
    "formai_megfeleles": <0-25>
  }},
  "critical_errors": ["...kritikus hibák listája – minden egyes hibát tételesen sorolj fel"],
  "missing_data": ["...hiányzó kötelező adatok – minden egyes hiányosságot tételesen"],
  "warnings": ["...kisebb problémák, amelyek rontják a minőséget de nem kritikusak"],
  "positive": ["...ami valóban jól sikerült – csak azt írd, ami tényleg hibátlan"],
  "overall_verdict": "...2-3 mondatos szigorú összefoglaló, ügyvédi szemmel"
}}"""


# ══════════════════════════════════════════════════════════════════════════════
# SEGÉDFÜGGVÉNYEK
# ══════════════════════════════════════════════════════════════════════════════

def setup_test_db():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    engine = create_engine(
        f"sqlite:///{TEST_DB_PATH}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


def create_test_record(db: Session, template_type: str, test_data: dict) -> int:
    case = Case(
        name=f"Test – {template_type}",
        path="./test",
        case_summary=test_data.get("case_summary", ""),
    )
    db.add(case)
    db.flush()

    template = db.query(DocumentTemplate).filter_by(template_type=template_type).first()
    if not template:
        raise RuntimeError(f"Template nem talalhato: {template_type}")

    gen_doc = GeneratedDocument(case_id=case.id, template_id=template.id, status="generating")
    db.add(gen_doc)
    db.flush()

    for key, value in test_data["form_data"].items():
        db.add(GeneratedDocField(generated_doc_id=gen_doc.id, field_key=key, field_value=value))

    db.add(GeneratedDocField(
        generated_doc_id=gen_doc.id,
        field_key="_qa_answers",
        field_value=json.dumps(test_data["qa_answers"], ensure_ascii=False),
    ))
    db.add(GeneratedDocField(
        generated_doc_id=gen_doc.id,
        field_key="_extra_context",
        field_value=test_data.get("extra_context", ""),
    ))

    db.commit()
    return gen_doc.id


def evaluate_as_lawyer(html: str, template_display_name: str, required_elements: list) -> dict:
    llm = get_llm_service()
    req_list = "\n".join(f"   - {e}" for e in required_elements)
    prompt = GENERIC_EVAL_PROMPT.format(
        template_display_name=template_display_name,
        required_elements_list=req_list,
        html=html[:10000],
    )
    response = llm._generate_fast(
        prompt,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            temperature=0.0,
        ),
    )
    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]
    return json.loads(raw.strip())


def write(text: str):
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def print_template_result(template_type: str, display_name: str, score: int, result: dict):
    passed = score >= 80
    lines = [
        f"\n{'='*65}",
        f"  {display_name}",
        f"  Pontszam: {score}/100  {'[ATMENT]' if passed else '[NEM ERTE EL]'}",
        f"{'='*65}",
    ]
    bd = result.get("breakdown", {})
    for k, v in bd.items():
        bar = "#" * int(v) + "." * (25 - int(v)) if isinstance(v, int) else ""
        lines.append(f"  {k:35s}: {v:>2}  {bar}")

    if result.get("critical_errors"):
        lines.append("\n[KRITIKUS HIBAK]:")
        for e in result["critical_errors"]:
            lines.append(f"   - {e}")
    if result.get("missing_data"):
        lines.append("\n[HIANYZO ADATOK]:")
        for m in result["missing_data"]:
            lines.append(f"   - {m}")
    if result.get("warnings"):
        lines.append("\n[FIGYELMEZTETESEK]:")
        for w in result["warnings"]:
            lines.append(f"   - {w}")
    if result.get("positive"):
        lines.append("\n[JOL SIKERULT]:")
        for p in result["positive"]:
            lines.append(f"   + {p}")
    lines.append(f"\nOsszegzes: {result.get('overall_verdict', '')}")

    write("\n".join(lines) + "\n")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def save_summary(results_summary: dict):
    summary_path = OUT_DIR / "summary.json"
    summary_path.write_text(
        json.dumps(results_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    log.info("=== Dokumentumgenerator teszt – mind a 10 template ===")

    SessionFactory = setup_test_db()
    log.info(f"Test DB: {TEST_DB_PATH}")

    with SessionFactory() as db:
        seed_templates(db)
    log.info("Templates seedelve.")

    # Template display name + required elements lekérése DB-ből
    with SessionFactory() as db:
        templates_meta = {
            t.template_type: {
                "display_name": t.display_name,
                "required_elements": json.loads(t.required_elements_json),
            }
            for t in db.query(DocumentTemplate).all()
        }

    # Checkpoint: meglévő eredmények betöltése
    summary_path = OUT_DIR / "summary.json"
    results_summary = {}
    if summary_path.exists():
        try:
            results_summary = json.loads(summary_path.read_text(encoding="utf-8"))
            completed = [k for k, v in results_summary.items() if "error" not in v]
            if completed:
                log.info(f"Checkpoint: {len(completed)} template mar kesz, folytatjuk a tobbit.")
        except Exception:
            results_summary = {}

    last_ran = False  # szünethez: csak ténylegesen futtatott után szünetelünk

    for i, (template_type, test_data) in enumerate(ALL_TEST_CASES.items(), 1):
        meta = templates_meta.get(template_type, {})
        display_name = meta.get("display_name", template_type)
        required_elements = meta.get("required_elements", [])

        # Checkpoint: ha már van sikeres eredmény, átugorjuk
        existing = results_summary.get(template_type, {})
        if existing and "error" not in existing:
            log.info(f"[{i}/10] {display_name} – mar kesz ({existing.get('score', '?')}/100), atugrom.")
            result_file = OUT_DIR / f"{template_type}_result.json"
            if result_file.exists():
                try:
                    eval_result = json.loads(result_file.read_text(encoding="utf-8"))
                    print_template_result(template_type, display_name, existing["score"], eval_result)
                except Exception:
                    pass
            last_ran = False
            continue

        if last_ran:
            log.info("  Szunet 5mp...")
            time.sleep(5)

        log.info(f"[{i}/10] {display_name}")

        # Rekord létrehozása
        with SessionFactory() as db:
            gen_id = create_test_record(db, template_type, test_data)

        # Generálás
        log.info(f"  Generalas...")
        with SessionFactory() as db:
            run_generation(gen_id, db)

        # Eredmény kiolvasása
        with SessionFactory() as db:
            gen_doc = db.get(GeneratedDocument, gen_id)
            if gen_doc.status == "error":
                log.error(f"  Generalas hiba: {gen_doc.error_message}")
                results_summary[template_type] = {"score": 0, "error": gen_doc.error_message}
                save_summary(results_summary)
                last_ran = True
                continue

            latest = gen_doc.versions[-1] if gen_doc.versions else None
            if not latest:
                log.error("  Nincs generalalt verzio!")
                results_summary[template_type] = {"score": 0, "error": "no version"}
                save_summary(results_summary)
                last_ran = True
                continue

            html = latest.content
            hard_warnings = json.loads(gen_doc.warnings_json) if gen_doc.warnings_json else []

        # HTML mentés
        out_html = OUT_DIR / f"{template_type}.html"
        out_html.write_text(f"<!DOCTYPE html><html><body>{html}</body></html>", encoding="utf-8")

        if hard_warnings:
            log.warning(f"  Hard figyelmeztetesek: {len(hard_warnings)}")
            for w in hard_warnings:
                log.warning(f"    - {w}")

        # Értékelés
        log.info(f"  Ertekeles (jogasz LLM)...")
        try:
            eval_result = evaluate_as_lawyer(html, display_name, required_elements)
        except Exception as e:
            log.error(f"  Ertekeles hiba: {e}")
            results_summary[template_type] = {"score": 0, "error": str(e)}
            save_summary(results_summary)
            last_ran = True
            continue

        score = eval_result.get("total_score", 0)
        results_summary[template_type] = {
            "display_name": display_name,
            "score": score,
            "passed": score >= 80,
            "breakdown": eval_result.get("breakdown", {}),
        }

        # Eredmény mentés (JSON + checkpoint)
        (OUT_DIR / f"{template_type}_result.json").write_text(
            json.dumps(eval_result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        save_summary(results_summary)

        print_template_result(template_type, display_name, score, eval_result)
        last_ran = True

    # ── Összefoglaló ──────────────────────────────────────────────────────────
    write("\n" + "=" * 65 + "\n")
    write("VEGEREDMENY OSSZEFOGLALO\n")
    write("=" * 65 + "\n")

    passed_count = 0
    for ttype, res in results_summary.items():
        if "error" in res:
            write(f"  [HIBA  ] {ttype}: {res['error']}\n")
        else:
            score = res["score"]
            flag = "[OK ]" if score >= 80 else "[---]"
            write(f"  {flag} {res['display_name']}: {score}/100\n")
            if score >= 80:
                passed_count += 1

    total = len(results_summary)
    write(f"\nAtment: {passed_count}/{total} template\n")
    write("=" * 65 + "\n\n")

    # Összefoglaló JSON
    summary_path = OUT_DIR / "summary.json"
    summary_path.write_text(
        json.dumps(results_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info(f"Osszefoglalo: {summary_path}")


if __name__ == "__main__":
    main()
