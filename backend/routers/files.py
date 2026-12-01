import os
import shutil
import threading
import zipfile
import tempfile
from pathlib import Path
from pydantic import BaseModel
from fastapi import APIRouter, UploadFile, File, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse, HTMLResponse
import backend.config as config
from backend.services.pdf_converter import convert_odt_to_pdf, LibreOfficeNotFoundError
from backend.services.session_service import load_session
from backend.services.odt_parser import extract_segments, inject_translations
from backend.services.odt_html_renderer import render_odt_to_html
from backend.services.pdf_preview_service import (
    poppler_available,
    extract_pdf_pages_bbox,
    render_pdf_page_image,
    render_libreoffice_interactive_html,
)

router = APIRouter(prefix="/files", tags=["files"])

_segment_count_cache: dict[str, tuple[float, int]] = {}
_preview_gen_lock = threading.Lock()


def _get_segment_count(path: Path) -> int:
    try:
        mtime = path.stat().st_mtime
        cached = _segment_count_cache.get(path.name)
        if cached and cached[0] == mtime:
            return cached[1]
        count = len(extract_segments(path, {}))
        _segment_count_cache[path.name] = (mtime, count)
        return count
    except Exception:
        return 0


def _file_progress(path: Path) -> dict:
    safe_name = path.name
    session = load_session(safe_name)
    if session and "segments" in session:
        segs = session["segments"]
        total = len(segs)
        translated = sum(1 for s in segs if s.get("approved") or (s.get("translation") or "").strip())
    else:
        total = _get_segment_count(path)
        translated = 0
    remaining = max(0, total - translated)
    percent = round((translated / total * 100), 1) if total > 0 else 0
    return {
        "filename": safe_name,
        "total": total,
        "translated": translated,
        "remaining": remaining,
        "percent": percent,
    }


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


def _natural_key(text: str):
    import re
    return [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', text)]


@router.post("/upload")
async def upload_odt(
    file: UploadFile | None = File(None),
    files: list[UploadFile] | None = File(None),
):
    target_files = []
    if file:
        target_files.append(file)
    if files:
        target_files.extend(files)
    if not target_files:
        raise HTTPException(400, "No file provided")

    uploaded = []
    for f in target_files:
        if not f.filename or not f.filename.lower().endswith(".odt"):
            continue
        safe_name = Path(f.filename).name
        dest = (_uploads_dir() / safe_name).resolve()
        if not dest.is_relative_to(_uploads_dir().resolve()):
            continue
        with dest.open("wb") as out:
            shutil.copyfileobj(f.file, out)
        uploaded.append(safe_name)

    if not uploaded:
        raise HTTPException(400, "Only .odt files are accepted")
    return {"filename": uploaded[0], "filenames": uploaded}


@router.get("/")
def list_files():
    file_paths = [
        f for f in _uploads_dir().glob("*.odt")
        if not f.stem.endswith("-translated")
    ]
    sorted_paths = sorted(file_paths, key=lambda f: _natural_key(f.name))
    return [_file_progress(p) for p in sorted_paths]


@router.delete("/{filename}")
def delete_file(filename: str):
    path = _safe_path(filename)
    if not path.exists():
        raise HTTPException(404, "File not found")
    path.unlink()
    translated = _uploads_dir() / (Path(filename).stem + "-translated.odt")
    if translated.exists():
        translated.unlink()
    translated_pdf = _uploads_dir() / (Path(filename).stem + "-translated.pdf")
    if translated_pdf.exists():
        translated_pdf.unlink()
    return {"deleted": filename}


@router.get("/{filename}/download")
def download_file(filename: str, format: str = Query("odt")):
    if format not in {"odt", "pdf"}:
        raise HTTPException(400, "format must be 'odt' or 'pdf'")
    path = _safe_path(filename)
    if not path.exists():
        raise HTTPException(404, "Source file not found")

    base = Path(filename).stem
    translated_odt = (_uploads_dir() / f"{base}-translated.odt").resolve()
    if not translated_odt.is_relative_to(_uploads_dir().resolve()):
        raise HTTPException(400, "Invalid filename")

    # Auto-generate latest export if session exists
    session = load_session(path.name)
    if session and "segments" in session:
        try:
            inject_translations(path, session["segments"], translated_odt)
        except Exception as e:
            if not translated_odt.exists():
                raise HTTPException(500, f"Failed to export translated document: {e}")
    elif not translated_odt.exists():
        try:
            shutil.copy2(path, translated_odt)
        except Exception as e:
            raise HTTPException(500, f"Failed to prepare file: {e}")

    if format == "odt":
        return FileResponse(translated_odt, filename=translated_odt.name)

    try:
        pdf_path = convert_odt_to_pdf(translated_odt, _uploads_dir())
    except LibreOfficeNotFoundError as e:
        raise HTTPException(503, str(e))
    return FileResponse(pdf_path, filename=pdf_path.name, media_type="application/pdf")


def _get_preview_pdf(
    path: Path,
    kind: str,
    session: dict | None,
    cache_dir: Path,
    base: str,
    regen_translated: bool = True,
) -> Path:
    if kind == "source":
        cached_pdf = cache_dir / f"{base}.pdf"
        if cached_pdf.exists() and cached_pdf.stat().st_mtime >= path.stat().st_mtime:
            return cached_pdf
        try:
            return convert_odt_to_pdf(path, cache_dir)
        except LibreOfficeNotFoundError as e:
            raise HTTPException(503, str(e))
        except Exception as e:
            raise HTTPException(500, f"Preview conversion failed: {e}")

    cached_trans_pdf = cache_dir / f"{base}-translated.pdf"
    if not regen_translated and cached_trans_pdf.exists():
        return cached_trans_pdf

    preview_odt = (cache_dir / f"{base}-translated.odt").resolve()
    if not preview_odt.is_relative_to(cache_dir):
        raise HTTPException(400, "Invalid filename")
    with _preview_gen_lock:
        if not regen_translated and cached_trans_pdf.exists():
            return cached_trans_pdf
        try:
            if session and "segments" in session:
                inject_translations(path, session["segments"], preview_odt)
            else:
                shutil.copy2(path, preview_odt)
            return convert_odt_to_pdf(preview_odt, cache_dir)
        except LibreOfficeNotFoundError as e:
            raise HTTPException(503, str(e))
        except Exception as e:
            raise HTTPException(500, f"Preview conversion failed: {e}")


@router.get("/{filename}/preview")
def preview_file(
    filename: str,
    kind: str = Query("translated"),
    active: str | None = Query(None),
    engine: str | None = Query(None),
    v: str = Query("0"),
):
    """Render source or latest translated ODT using native HTML or LibreOffice 1:1 interactive viewer."""
    if kind not in {"translated", "source"}:
        raise HTTPException(400, "kind must be 'translated' or 'source'")
    chosen_engine = engine or config.load_settings().get("preview_engine", "html")
    if chosen_engine not in {"html", "libreoffice"}:
        raise HTTPException(400, "engine must be 'html' or 'libreoffice'")

    path = _safe_path(filename)
    if not path.exists():
        raise HTTPException(404, "Source file not found")

    session = load_session(path.name)
    segs = (session or {}).get("segments", [])
    has_fn = any(s.get("type") == "footnote" for s in segs)
    has_cap = any(s.get("type") == "caption" for s in segs)

    cache_dir = (_uploads_dir() / ".preview_cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    base = Path(filename).stem

    if chosen_engine == "libreoffice":
        pdf_path = _get_preview_pdf(path, kind, session, cache_dir, base, regen_translated=True)
        if poppler_available():
            try:
                pages_bbox = extract_pdf_pages_bbox(pdf_path)
                if pages_bbox:
                    init_text = ""
                    init_ratio = 0.0
                    if active and segs:
                        for idx_s, s in enumerate(segs):
                            if s.get("id") == active:
                                init_text = s.get("source", "") if kind == "source" else (s.get("translation") or s.get("source", ""))
                                init_ratio = idx_s / max(1, len(segs))
                                break
                    html_doc = render_libreoffice_interactive_html(
                        path.name,
                        kind,
                        pages_bbox,
                        version_tag=v,
                        initial_text=init_text,
                        initial_ratio=init_ratio,
                    )
                    return HTMLResponse(content=html_doc)
            except Exception:
                # Fall back to direct PDF response if bbox parsing fails (e.g. non-standard PDF)
                pass

        return FileResponse(
            pdf_path,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{pdf_path.name}"'},
        )

    if kind == "source":
        try:
            html_content = render_odt_to_html(
                path,
                active_seg_id=active,
                include_footnotes=has_fn,
                include_captions=has_cap,
            )
        except Exception as e:
            raise HTTPException(500, f"Preview render failed: {e}")
        return HTMLResponse(content=html_content)

    preview_odt = (cache_dir / f"{base}-translated.odt").resolve()
    if not preview_odt.is_relative_to(cache_dir):
        raise HTTPException(400, "Invalid filename")

    try:
        if session and "segments" in session:
            inject_translations(path, session["segments"], preview_odt)
            html_content = render_odt_to_html(
                preview_odt,
                active_seg_id=active,
                include_footnotes=has_fn,
                include_captions=has_cap,
            )
        else:
            html_content = render_odt_to_html(
                path,
                active_seg_id=active,
                include_footnotes=has_fn,
                include_captions=has_cap,
            )
    except Exception as e:
        raise HTTPException(500, f"Preview render failed: {e}")

    return HTMLResponse(content=html_content)


@router.get("/{filename}/preview-data")
def preview_libreoffice_data(
    filename: str,
    kind: str = Query("translated"),
    v: str = Query("0"),
):
    """Regenerate LibreOffice PDF and return updated page bbox metadata as JSON."""
    if kind not in {"translated", "source"}:
        raise HTTPException(400, "kind must be 'translated' or 'source'")
    path = _safe_path(filename)
    if not path.exists():
        raise HTTPException(404, "Source file not found")

    cache_dir = (_uploads_dir() / ".preview_cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    base = Path(filename).stem
    session = load_session(path.name)
    pdf_path = _get_preview_pdf(path, kind, session, cache_dir, base, regen_translated=True)
    pages_bbox = extract_pdf_pages_bbox(pdf_path)
    return {"v": v, "pages": pages_bbox}


@router.get("/{filename}/preview-page")
def preview_page_image(
    filename: str,
    kind: str = Query("translated"),
    page: int = Query(1, ge=1),
    v: str = Query("0"),
):
    """Serve a single LibreOffice-rendered PDF page as JPEG on-demand."""
    if kind not in {"translated", "source"}:
        raise HTTPException(400, "kind must be 'translated' or 'source'")
    path = _safe_path(filename)
    if not path.exists():
        raise HTTPException(404, "Source file not found")

    cache_dir = (_uploads_dir() / ".preview_cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    base = Path(filename).stem
    session = load_session(path.name)
    pdf_path = _get_preview_pdf(path, kind, session, cache_dir, base, regen_translated=False)

    try:
        jpg_path = render_pdf_page_image(pdf_path, page, cache_dir, version_tag=v)
    except Exception as e:
        raise HTTPException(500, f"Failed to render page {page}: {e}")
    return FileResponse(jpg_path, media_type="image/jpeg")


class BulkDownloadRequest(BaseModel):
    filenames: list[str]
    format: str = "odt"  # "odt" | "pdf" | "both"


def _cleanup_temp_file(path_str: str):
    try:
        os.unlink(path_str)
    except Exception:
        pass


@router.post("/bulk-download")
def bulk_download_files(req: BulkDownloadRequest, background_tasks: BackgroundTasks):
    if not req.filenames:
        raise HTTPException(400, "No files selected")
    if req.format not in {"odt", "pdf", "both"}:
        raise HTTPException(400, "format must be 'odt', 'pdf', or 'both'")

    temp_zip = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    temp_zip_path = Path(temp_zip.name)
    temp_zip.close()

    added_files = 0
    with zipfile.ZipFile(temp_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fn in req.filenames:
            safe = Path(fn).name
            path = _safe_path(safe)
            if not path.exists():
                continue

            base = path.stem
            translated_odt = (_uploads_dir() / f"{base}-translated.odt").resolve()

            # Ensure latest export is generated from session
            session = load_session(path.name)
            if session and "segments" in session:
                try:
                    inject_translations(path, session["segments"], translated_odt)
                except Exception:
                    pass
            elif not translated_odt.exists():
                try:
                    shutil.copy2(path, translated_odt)
                except Exception:
                    pass

            if not translated_odt.exists():
                continue

            # Add ODT
            if req.format in {"odt", "both"}:
                zf.write(translated_odt, arcname=translated_odt.name)
                added_files += 1

            # Add PDF
            if req.format in {"pdf", "both"}:
                try:
                    pdf_path = convert_odt_to_pdf(translated_odt, _uploads_dir())
                    if pdf_path.exists():
                        zf.write(pdf_path, arcname=pdf_path.name)
                        added_files += 1
                except Exception:
                    pass

    if added_files == 0:
        _cleanup_temp_file(str(temp_zip_path))
        raise HTTPException(400, "No files could be exported for download")

    background_tasks.add_task(_cleanup_temp_file, str(temp_zip_path))
    return FileResponse(
        temp_zip_path,
        filename=f"translations-{req.format}.zip",
        media_type="application/zip",
    )
