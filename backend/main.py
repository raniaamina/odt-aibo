import sys
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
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
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers both with /api and without prefix for backwards compatibility
for router in [
    files_router.router,
    providers_router.router,
    glossary_router.router,
    rules_router.router,
    translation_router.router,
]:
    app.include_router(router)
    app.include_router(router, prefix="/api")


class SettingsUpdate(BaseModel):
    source_lang: str = "en"
    target_lang: str = "id"
    tone: str = "formal"
    include_headers_footers: bool = False
    include_footnotes: bool = False
    include_captions: bool = False
    preview_engine: str = "html"


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/settings")
@app.get("/api/settings")
def get_settings():
    return config.load_settings()


@app.post("/settings")
@app.post("/api/settings")
def update_settings(body: SettingsUpdate):
    settings = config.load_settings()
    settings.update(body.model_dump())
    config.save_settings(settings)
    return settings


def _get_frontend_dist() -> Path | None:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        dist = Path(sys._MEIPASS) / "frontend" / "dist"
        if dist.exists():
            return dist
    dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if dist.exists():
        return dist
    return None


frontend_dist = _get_frontend_dist()
if frontend_dist and frontend_dist.exists():
    assets_dir = frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path:
            target = (frontend_dist / full_path).resolve()
            if target.is_relative_to(frontend_dist.resolve()) and target.is_file():
                return FileResponse(target)
        return FileResponse(frontend_dist / "index.html")

