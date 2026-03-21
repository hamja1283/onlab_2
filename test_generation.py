#!/usr/bin/env python3
"""Dokumentumgenerátor teszt – elozetels_bizonyitas_tanu

Cél: min. 80% tapasztalt jogász értékelés szerint.
Futtatás: az onlab-app könyvtárból:
    python test_generation.py
"""

import json
import logging
import os
import sys
from pathlib import Path

# ── Path és env beállítás MIELŐTT bármely app modul importálódik ──────────────
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

# .env betöltés
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
except ImportError:
    pass  # ha nincs python-dotenv, feltételezzük hogy env var-ok be vannak állítva

# Test DB – NE írja felül az éles adatbázist
TEST_DB_PATH = ROOT / "data" / "test_gen.db"
TEST_DB_PATH.parent.mkdir(exist_ok=True)
os.environ["DATABASE_PATH"] = str(TEST_DB_PATH)

# ── App importok ──────────────────────────────────────────────────────────────
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Minden modell importálása a Base.metadata.create_all()-hoz
from app.database import Base
import app.models.case
import app.models.document
import app.models.extracted_field
import app.models.conversation
import app.models.message
import app.models.raw_text
import app.models.generated_document
import app.models.document_template

from app.models.case import Case
from app.models.document_template import DocumentTemplate
from app.models.generated_document import GeneratedDocument, GeneratedDocField
from app.seeds.template_seeder import seed_templates
from app.services.generator_service import run_generation
from app.services.llm_service import get_llm_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("test_gen")


# ── Test adat: elozetels_bizonyitas_tanu ──────────────────────────────────────
TANU_TEST = {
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
            "szerződés megkötésekor tudott a Toyota Yaris Hybrid gépjármű fékrendszerének hibájáról, "
            "de ezt elhallgatta. Dr. Fekete Mária jelen volt a jármű átadásánál és hallotta az eladó "
            "verbális nyilatkozatait a jármű műszaki állapotáról."
        ),
        "veszelyhely": (
            "Dr. Fekete Mária 2022 óta G20 – Parkinson-kórban szenved, jelenleg Hoehn–Yahr II–III. "
            "stádiumban van. Kezelőorvosa Dr. Varga Tibor (Semmelweis Egyetem Neurológiai Klinika) "
            "2024. január 20-ai igazolása szerint a betegség 1–2 éven belül várható erős progressziója "
            "miatt a tanú memóriakapacitása és vallomásképessége belátható időn belül jelentősen romlik. "
            "A bizonyíték elvesztésének valós veszélye fennáll."
        ),
        "ugy_lenyege": (
            "Dr. Kovács Péter 2023. június 3-án vásárolta meg Szabó Lászlótól a RZS-567 rendszámú "
            "Toyota Yaris Hybrid személygépkocsit (alvázszám: JTDBW923400231456) 3 800 000 Ft vételárért. "
            "Az átadás ugyanaznap, a 1134 Budapest, Dózsa György út 18. szám alatt történt. "
            "A vásárlásnál tanúként jelen volt Dr. Fekete Mária."
        ),
        "vita_oka": (
            "Az Autó-Tech Kft. 2023. szeptember 12-ei JK-2023/456 számú szakvéleménye szerint a hátsó "
            "fékbetétek vastagsága mindössze 0,8 mm volt (az előírt minimum 3,0 mm helyett), ami már az "
            "átadás előtt fennállt. Az eladó a hibáról tudott, de elhallgatta. Dr. Kovács Péter "
            "2023. szeptember 20-ai felszólítólevelére az eladó nem reagált. A javítási költség "
            "410 000–530 000 Ft."
        ),
        "tanu_vallomasa": (
            "Dr. Fekete Mária jelen volt az átadásnál, és hallotta, hogy Szabó László kijelentette: "
            "'a jármű teljesen rendben van, frissen szervizelt'. A tanú látott az eladónál egy "
            "szervizkönyvet, amelyet az eladó rövid ideig mutatott, majd visszavett. A tanú vallomása "
            "közvetlenül bizonyítja az eladó megtévesztő magatartását."
        ),
        "bizonyitek_tipusa": (
            "Mellékletként csatolandó: 1) Az adásvételi szerződés másolata (2023. június 3.); "
            "2) Az Autó-Tech Kft. JK-2023/456 számú szakvéleménye (2023. szeptember 12.); "
            "3) Dr. Varga Tibor 2024. január 20-ai orvosi igazolása (Semmelweis Egyetem Neurológiai "
            "Klinika); 4) A 2023. szeptember 20-ai felszólítólevél másolata."
        ),
    },
    "extra_context": (
        "Az eljárás célja az előzetes bizonyítás elrendelése a tanú súlyos egészségi állapota miatti "
        "bizonyítási veszélyhelyzet fennállása okán. Jogi képviselő nélkül járok el."
    ),
    "case_summary": (
        "Gépjármű kellékszavatossági vita: Dr. Kovács Péter 2023. június 3-án vásárolt egy RZS-567 "
        "rendszámú Toyota Yaris Hybridet Szabó Lászlótól 3 800 000 Ft-ért. A szakvélemény szerint "
        "a fékrendszer hibája az átadás előtt fennállt. A kizárólagos tanú, Dr. Fekete Mária "
        "Parkinson-beteg, állapota 1–2 éven belül kritikusan romlik."
    ),
}

# ── Értékelő prompt ───────────────────────────────────────────────────────────
LAWYER_EVAL_PROMPT = """\
Te egy 20+ éves tapasztalattal rendelkező, aktívan praktizáló magyar ügyvéd vagy,
aki polgári peres és nemperes eljárásokban (különösen közjegyző előtti előzetes bizonyítás) jártas.

Az alábbi HTML formátumú jogi dokumentumot értékeld 0–100 pontos skálán.

━━━ ÉRTÉKELÉSI SZEMPONTOK (összesen 100 pont) ━━━━━━━━━━━━━━━━━━

1. JOGSZABÁLYI HIVATKOZÁSOK HELYESSÉGE (25 pont)
   - Helyes Kjnp. hivatkozások: 17. § (1) b), 4. § (1), 9. § (1), 12. § (2)?
   - Helyes Ptk. hivatkozások: 6:157. §, 6:159. §, 6:162. §?
   - Helyes Pp. hivatkozás: 278–282. §? (TILOS: "Pp. 207. §" – nem létezik)
   - Nincs fiktív §-szám?
   - "Tisztelt Bíróság" NEM szerepel (közjegyző előtti eljárás, nem bírósági per!)?

2. TÉNYÁLLÁS TELJESSÉGE ÉS PONTOSSÁGA (25 pont)
   - Felek neve, jármű adatai (rendszám: RZS-567, alvázszám: JTDBW923400231456), vételár,
     dátum, helyszín, tanú neve megvan?
   - Szakvélemény: Autó-Tech Kft., 2023. szeptember 12., JK-2023/456, 0,8 mm vs. 3,0 mm mért érték?
   - Felszólítólevél dátuma (2023. szeptember 20.) és javítási költség sáv (410 000–530 000 Ft)?
   - Tanú BNO kódja (G20 – Parkinson-kór), stádiuma (Hoehn–Yahr II–III.), prognózisa
     (1–2 éven belül romlik), orvos neve (Dr. Varga Tibor), intézménye (Semmelweis Egyetem
     Neurológiai Klinika), igazolás dátuma (2024. január 20.)?

3. JOGI ÉRVELÉS MINŐSÉGE (25 pont)
   - Van-e két sorszámozott alfejezet:
     "1. A kellékszavatossági igény megalapozottsága" és
     "2. Az előzetes bizonyítás szükségessége – bizonyítási veszélyhelyzet"?
   - A kellékszavatossági jogalap szakszerűen, a konkrét tényállásra alkalmazva van kifejtve?
   - A bizonyítási veszélyhelyzet a tanú konkrét orvosi adataira hivatkozva van megalapozva?
   - Jogszabályok tartalma parafrazálva (NEM szó szerint idézve)?

4. FORMAI MEGFELELÉS ÉS KÉRELEM TELJESSÉGE (25 pont)
   - Helyes számformátum: szóközös ezres tagolás (3 800 000 Ft), NEM pontos (3.800.000 Ft)?
   - Tényállás és jogi érvelés harmadik személyű fogalmazás?
   - Kérelem tartalmazza: tanú megidézése lakcímmel, legalább 4 konkrét kérdés a tanúhoz,
     Kjnp. 4. § alapján illetékességi nyilatkozat, Kjnp. 12. § alapján jogi képviselet nyilatkozat,
     párhuzamos eljárás kizárási nyilatkozat?
   - Mellékletek helyesen: F/1., F/2. stb. jelöléssel, NEM "IV. Mellékletek" fejezetcímként?

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

DOKUMENTUM (HTML):
{html}

Válaszolj KIZÁRÓLAG valid JSON-ban, az alábbi struktúra szerint:
{{
  "total_score": <0-100 egész szám>,
  "breakdown": {{
    "jogszabalyi_hivatkozasok": <0-25>,
    "tenyallas_teljes_pontos": <0-25>,
    "jogi_erv_minoseg": <0-25>,
    "formai_kerelem": <0-25>
  }},
  "critical_errors": ["...lista a kritikus hibákról (jogszabályszám-hibák, tiltott megszólítás stb.)"],
  "missing_data": ["...lista a hiányzó kötelező adatokról"],
  "warnings": ["...lista a kisebb problémákról"],
  "positive": ["...lista ami jól sikerült"],
  "overall_verdict": "...2-3 mondatos összefoglaló"
}}"""


# ── Segédfüggvények ───────────────────────────────────────────────────────────

def setup_test_db():
    """Friss test DB létrehozása."""
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    engine = create_engine(
        f"sqlite:///{TEST_DB_PATH}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


def create_test_records(db: Session, test_data: dict) -> int:
    """Test Case + GeneratedDocument + mezők létrehozása."""
    case = Case(
        name="Test ügy – tanu_elozetes_biz",
        path="./test",
        case_summary=test_data.get("case_summary", ""),
    )
    db.add(case)
    db.flush()

    template = db.query(DocumentTemplate).filter_by(
        template_type="elozetels_bizonyitas_tanu"
    ).first()
    if not template:
        raise RuntimeError("Template 'elozetels_bizonyitas_tanu' nem található az adatbázisban!")

    gen_doc = GeneratedDocument(
        case_id=case.id,
        template_id=template.id,
        status="generating",
    )
    db.add(gen_doc)
    db.flush()

    for key, value in test_data["form_data"].items():
        db.add(GeneratedDocField(
            generated_doc_id=gen_doc.id,
            field_key=key,
            field_value=value,
        ))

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


def evaluate_as_lawyer(html: str) -> dict:
    """LLM értékelés tapasztalt jogász szemszögéből (GeminiService-n keresztül, key rotálással)."""
    import time
    import google.generativeai as genai
    from app.config import get_settings
    from app.services.llm_service import GeminiService

    llm = get_llm_service()
    settings = get_settings()

    prompt = LAWYER_EVAL_PROMPT.format(html=html[:10000])

    # GeminiService._generate()-t használjuk a kulcsrotálás miatt
    response = llm._generate(
        prompt,
        generation_config=genai.GenerationConfig(response_mime_type="application/json"),
    )
    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]
    return json.loads(raw.strip())


def print_result(result: dict) -> None:
    score = result.get("total_score", 0)
    breakdown = result.get("breakdown", {})
    passed = score >= 80

    lines = []
    lines.append("")
    lines.append("=" * 65)
    lines.append(f"  OSSZPONTSZAM: {score}/100  {'[ATMENT]' if passed else '[NEM ERTE EL A 80%-OT]'}")
    lines.append("=" * 65)

    lines.append("\nReszletes pontszamok:")
    labels = {
        "jogszabalyi_hivatkozasok": "Jogszabalyi hivatkozasok (max 25)",
        "tenyallas_teljes_pontos":  "Tenyallas teljes/pontos  (max 25)",
        "jogi_erv_minoseg":         "Jogi erv minosege        (max 25)",
        "formai_kerelem":           "Forma + kerelem teljes.  (max 25)",
    }
    for key, label in labels.items():
        v = breakdown.get(key, "?")
        bar = "#" * int(v) + "." * (25 - int(v)) if isinstance(v, int) else ""
        lines.append(f"  {label}: {v:>2}  {bar}")

    if result.get("critical_errors"):
        lines.append("\n[KRITIKUS HIBAK]:")
        for e in result["critical_errors"]:
            lines.append(f"   - {e}")

    if result.get("missing_data"):
        lines.append("\n[HIANYZO KOTELEZO ADATOK]:")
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
    lines.append("=" * 65)
    lines.append("")

    output = "\n".join(lines)
    sys.stdout.buffer.write(output.encode("utf-8"))
    sys.stdout.buffer.write(b"\n")
    sys.stdout.buffer.flush()


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    log.info("=== Dokumentumgenerátor teszt: elozetels_bizonyitas_tanu ===")

    # 1. Test DB setup
    SessionFactory = setup_test_db()
    log.info(f"Test DB: {TEST_DB_PATH}")

    # 2. Templates seedelése
    with SessionFactory() as db:
        seed_templates(db)
    log.info("Templates seedelve (10 db).")

    # 3. Test rekordok létrehozása
    with SessionFactory() as db:
        gen_id = create_test_records(db, TANU_TEST)
    log.info(f"Test rekordok létrehozva: gen_id={gen_id}")

    # 4. Generálás
    log.info("Dokumentum generálása (analyze_case + generate_document + validate)...")
    with SessionFactory() as db:
        run_generation(gen_id, db)

    # 5. Eredmény kiolvasása
    with SessionFactory() as db:
        gen_doc = db.get(GeneratedDocument, gen_id)
        if gen_doc.status == "error":
            log.error(f"Generálás hiba: {gen_doc.error_message}")
            return

        latest = gen_doc.versions[-1] if gen_doc.versions else None
        if not latest:
            log.error("Nincs generált verzió!")
            return

        html = latest.content
        hard_warnings = json.loads(gen_doc.warnings_json) if gen_doc.warnings_json else []

    # HTML mentés
    out_html = ROOT / "data" / "test_output_tanu.html"
    out_html.write_text(
        f"<!DOCTYPE html><html><body>{html}</body></html>",
        encoding="utf-8",
    )
    log.info(f"HTML kimenet: {out_html}")

    if hard_warnings:
        log.warning(f"Hard/LLM figyelmeztetések ({len(hard_warnings)}):")
        for w in hard_warnings:
            log.warning(f"  - {w}")

    # 6. Jogász értékelés
    log.info("LLM értékelés (tapasztalt jogász szimulálása)...")
    result = evaluate_as_lawyer(html)

    # 7. Eredmény kiírás + mentés
    print_result(result)

    result_path = ROOT / "data" / "test_result_tanu.json"
    result_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(f"Értékelés mentve: {result_path}")

    score = result.get("total_score", 0)
    if score < 80:
        log.warning(f"Cél nem teljesült ({score}/100). Nézd meg: {out_html}")
    else:
        log.info(f"✅ Cél teljesült: {score}/100")


if __name__ == "__main__":
    main()
