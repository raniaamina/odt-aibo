from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import backend.config as config
from backend.routers import files as files_router
from backend.routers import providers as providers_router
from backend.routers import glossary as glossary_router
from backend.routers import rules as rules_router
from backend.routers import translation as translation_router

app = FastAPI(title="odt-aibo", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(files_router.router)
app.include_router(providers_router.router)
app.include_router(glossary_router.router)
app.include_router(rules_router.router)
app.include_router(translation_router.router)


class SettingsUpdate(BaseModel):
    source_lang: str = "en"
    target_lang: str = "id"
    tone: str = "formal"
    include_headers_footers: bool = False
    include_footnotes: bool = False
    include_captions: bool = False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/settings")
def get_settings():
    return config.load_settings()


@app.post("/settings")
def update_settings(body: SettingsUpdate):
    settings = config.load_settings()
    settings.update(body.model_dump())
    config.save_settings(settings)
    return settings
