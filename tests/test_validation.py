import pytest
from app.services.validation_service import validate


# --- Cégjegyzékszám ---

def test_valid_cegjegyzekszam():
    assert validate("cegjegyzekszam", "01-09-123456").is_valid is True

def test_invalid_cegjegyzekszam():
    assert validate("cegjegyzekszam", "12345").is_valid is False


# --- Adóazonosító jel ---

def test_valid_adoazonosito():
    assert validate("adoazonosito_jel", "8123456789").is_valid is True

def test_invalid_adoazonosito_short():
    assert validate("adoazonosito_jel", "123").is_valid is False

def test_invalid_adoazonosito_letters():
    assert validate("adoazonosito_jel", "812345678X").is_valid is False


# --- Tulajdoni hányad ---

def test_valid_tulajdoni_hanyad():
    assert validate("tulajdoni_hanyad", "1/2").is_valid is True

def test_valid_tulajdoni_hanyad_large():
    assert validate("tulajdoni_hanyad", "3/4").is_valid is True

def test_invalid_tulajdoni_hanyad():
    assert validate("tulajdoni_hanyad", "fele").is_valid is False


# --- Dátum ---

def test_valid_datum_pont():
    assert validate("keltezesi_datum", "2024.03.15").is_valid is True

def test_valid_datum_iso():
    assert validate("keltezesi_datum", "2024-03-15").is_valid is True

def test_invalid_datum():
    assert validate("keltezesi_datum", "nem dátum").is_valid is False


# --- Ügyszám ---

def test_valid_ugyszam():
    assert validate("ugyszam", "P.21.101/2024").is_valid is True

def test_invalid_ugyszam():
    assert validate("ugyszam", "12345").is_valid is False


# --- Nincs validációs szabály ---

def test_no_rule_field():
    assert validate("felperes_neve", "Kovács János").is_valid is None


# --- Null érték ---

def test_null_value_returns_none():
    assert validate("cegjegyzekszam", None).is_valid is None

def test_null_value_no_rule():
    assert validate("felperes_neve", None).is_valid is None
