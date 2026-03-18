import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.database import init_db
from app.routers import cases, conversations, documents, export, generators

settings = get_settings()
logging.basicConfig(level=settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from app.database import SessionLocal
    from app.seeds.template_seeder import seed_templates

    db = SessionLocal()
    try:
        seed_templates(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Jogi Dokumentumfeldolgozó", debug=settings.debug, lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="app/templates")

app.include_router(cases.router)
app.include_router(documents.router)
app.include_router(conversations.router)
app.include_router(export.router)
app.include_router(generators.router)


@app.get("/health")
def health():
    return {"status": "ok"}
