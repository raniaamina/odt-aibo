import shutil
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import FileResponse
import backend.config as config
from backend.services.pdf_converter import convert_odt_to_pdf, LibreOfficeNotFoundError

router = APIRouter(prefix="/files", tags=["files"])


def _uploads_dir() -> Path:
    d = config.DATA_DIR / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_path(filename: str) -> Path:
    safe_name = Path(filename).name
    dest = (_uploads_dir() / safe_name).resolve()
    if not dest.is_relative_to(_uploads_dir().resolve()):
        raise HTTPException(400, "Invalid filename")
    return dest


@router.post("/upload")
async def upload_odt(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".odt"):
        raise HTTPException(400, "Only .odt files are accepted")
    safe_name = Path(file.filename).name
    dest = (_uploads_dir() / safe_name).resolve()
    if not dest.is_relative_to(_uploads_dir().resolve()):
        raise HTTPException(400, "Invalid filename")
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"filename": safe_name}


@router.get("/")
def list_files():
    return [
        f.name for f in _uploads_dir().glob("*.odt")
        if not f.stem.endswith("-translated")
    ]


@router.delete("/{filename}")
def delete_file(filename: str):
    path = _safe_path(filename)
    if not path.exists():
        raise HTTPException(404, "File not found")
    path.unlink()
    translated = _uploads_dir() / (Path(filename).stem + "-translated.odt")
    if translated.exists():
        translated.unlink()
    return {"deleted": filename}


@router.get("/{filename}/download")
def download_file(filename: str, format: str = Query("odt")):
    if format not in {"odt", "pdf"}:
        raise HTTPException(400, "format must be 'odt' or 'pdf'")
    base = Path(filename).stem
    translated_odt = (_uploads_dir() / f"{base}-translated.odt").resolve()
    if not translated_odt.is_relative_to(_uploads_dir().resolve()):
        raise HTTPException(400, "Invalid filename")
    if not translated_odt.exists():
        raise HTTPException(404, "Translated file not found")

    if format == "odt":
        return FileResponse(translated_odt, filename=translated_odt.name)

    try:
        pdf_path = convert_odt_to_pdf(translated_odt, _uploads_dir())
    except LibreOfficeNotFoundError as e:
        raise HTTPException(503, str(e))
    return FileResponse(pdf_path, filename=pdf_path.name, media_type="application/pdf")
