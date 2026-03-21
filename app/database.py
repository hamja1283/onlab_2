import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings


def get_engine():
    settings = get_settings()
    db_dir = os.path.dirname(settings.database_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    return create_engine(
        f"sqlite:///{settings.database_path}",
        connect_args={"check_same_thread": False},
    )


engine = get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from app.models import case, conversation, document, extracted_field, document_template, generated_document  # noqa: F401
    Base.metadata.create_all(bind=engine)

    from sqlalchemy import text, inspect as sa_inspect
    with engine.connect() as conn:
        cols = [c["name"] for c in sa_inspect(engine).get_columns("cases")]
        if "case_summary" not in cols:
            conn.execute(text("ALTER TABLE cases ADD COLUMN case_summary TEXT"))
        if "case_summary_updated_at" not in cols:
            conn.execute(text("ALTER TABLE cases ADD COLUMN case_summary_updated_at DATETIME"))
        conn.commit()
