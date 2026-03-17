"""Formátum validáció kinyert mezőkre."""

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class ValidationResult:
    is_valid: Optional[bool]  # None ha nincs validációs szabály a mezőhöz
    message: Optional[str]


_IBAN_COUNTRY_LENGTHS = {"HU": 28}


def _validate_iban(value: str) -> bool:
    value = value.replace(" ", "").upper()
    country = value[:2]
    expected = _IBAN_COUNTRY_LENGTHS.get(country)
    if expected and len(value) != expected:
        return False
    rearranged = value[4:] + value[:4]
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    return int(numeric) % 97 == 1


def _validate_adoszam(value: str) -> bool:
    """Cég adószám: 11 jegyű, ellenőrző számjegy."""
    digits = re.sub(r"\D", "", value)
    if len(digits) != 11:
        return False
    weights = [9, 7, 3, 1, 9, 7, 3, 1]
    total = sum(int(digits[i]) * weights[i] for i in range(8))
    check = (10 - (total % 10)) % 10
    return int(digits[8]) == check


_DATE_PATTERNS = [
    r"\d{4}\.\d{2}\.\d{2}",
    r"\d{4}\. \w+ \d{1,2}\.",
    r"\d{4}-\d{2}-\d{2}",
]

_VALIDATORS = {
    "ugyszam": (
        re.compile(r"[A-ZÁÉÍÓÖŐÚÜŰ]+\.\d+\.\d+/\d{4}"),
        "Magyar ügyszám formátum: pl. P.21.101/2024",
    ),
    "cegjegyzekszam": (
        re.compile(r"\d{2}-\d{2}-\d{6}"),
        "Cégjegyzékszám formátum: XX-XX-XXXXXX",
    ),
    "adoazonosito_jel": (
        re.compile(r"^\d{10}$"),
        "Adóazonosító jel: 10 jegyű szám",
    ),
    "tulajdoni_hanyad": (
        re.compile(r"^\d+/\d+$"),
        "Tulajdoni hányad formátum: pl. 1/2",
    ),
}

_DATE_FIELDS = {"keltezesi_datum", "alairasi_datum", "hataridok"}


def validate(field_key: str, value: Optional[str]) -> ValidationResult:
    if value is None:
        return ValidationResult(is_valid=None, message=None)

    value = value.strip()

    # Speciális validációk
    if field_key == "iban":
        ok = _validate_iban(value)
        return ValidationResult(is_valid=ok, message=None if ok else "Érvénytelen IBAN szám")

    if field_key == "adoszam":
        ok = _validate_adoszam(value)
        return ValidationResult(is_valid=ok, message=None if ok else "Érvénytelen adószám")

    if field_key in _DATE_FIELDS:
        ok = any(re.search(p, value) for p in _DATE_PATTERNS)
        return ValidationResult(
            is_valid=ok, message=None if ok else "Nem ismert dátumformátum"
        )

    if field_key in _VALIDATORS:
        pattern, msg = _VALIDATORS[field_key]
        ok = bool(pattern.search(value))
        return ValidationResult(is_valid=ok, message=None if ok else msg)

    return ValidationResult(is_valid=None, message=None)
