from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    google_api_key: str = ""
    google_api_keys: str = ""  # Vesszővel elválasztott kulcsok, ha több van: "key1,key2,key3"
    gemini_model: str = "gemini-2.5-flash"
    gemini_fast_model: str = "gemini-2.0-flash"  # Prelim questions, validation – magasabb free-tier limit

    documents_path: str = "./documents"
    database_path: str = "./data/onlab.db"
    data_path: str = "./data"

    ocr_confidence_threshold: float = 0.5
    pdf_text_min_chars: int = 50
    cache_min_fields: int = 5
    skip_ocr: bool = False

    log_level: str = "INFO"
    debug: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
