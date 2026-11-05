import json
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import backend.config as config
from backend.services.odt_parser import extract_segments, inject_translations
from backend.services.prompt_builder import build_system_prompt, build_user_message, build_batch_user_message
from backend.services.glossary_service import load_glossary, merge_glossaries
from backend.services.rules_service import load_rules
from backend.services.session_service import load_session, save_session, clear_session
from backend.services.providers import build_provider

router = APIRouter(prefix="/translate", tags=["translation"])


def _uploads_dir() -> Path:
    return config.DATA_DIR / "uploads"


def _get_active_provider():
    settings = config.load_settings()
    active_id = settings.get("active_provider")
    if not active_id:
        raise HTTPException(400, "No active provider configured")
    provider_cfg = next((p for p in settings.get("providers", []) if p["id"] == active_id), None)
    if not provider_cfg:
        raise HTTPException(400, f"Active provider '{active_id}' not found")
    return build_provider(provider_cfg), settings, provider_cfg


def _build_prompt(settings: dict, project: str, overrides: dict | None = None) -> str:
    src = (overrides or {}).get("source_lang", settings.get("source_lang", "en"))
    tgt = (overrides or {}).get("target_lang", settings.get("target_lang", "id"))
    glossary = merge_glossaries(load_glossary("global"), load_glossary(project))
    return build_system_prompt(
        source_lang=src,
        target_lang=tgt,
        tone=settings.get("tone", "formal"),
        global_rules=load_rules("global"),
        project_rules=load_rules(project),
        glossary=glossary,
    )


class StartRequest(BaseModel):
    filename: str
    include_headers_footers: bool | None = None
    include_footnotes: bool | None = None
    include_captions: bool | None = None
    source_lang: str | None = None
    target_lang: str | None = None


class ApproveRequest(BaseModel):
    filename: str
    segment_id: str
    translation: str
    fuzzy: bool = False


class LiveRequest(BaseModel):
    filename: str
    segment_id: str
    source: str
    model: str = ""
    source_lang: str | None = None
    target_lang: str | None = None


class CompleteRequest(BaseModel):
    filename: str
    batch_size: int = 10
    model: str = ""
    source_lang: str | None = None
    target_lang: str | None = None


class ExportRequest(BaseModel):
    filename: str


_stop_flags: dict[str, bool] = {}
_pause_flags: dict[str, bool] = {}


def _session_opts(settings: dict, req: StartRequest) -> dict:
    def pick(override, key):
        return override if override is not None else settings.get(key, False)
    return {
        "include_headers_footers": pick(req.include_headers_footers, "include_headers_footers"),
        "include_footnotes": pick(req.include_footnotes, "include_footnotes"),
        "include_captions": pick(req.include_captions, "include_captions"),
    }


@router.post("/start")
def start_session(req: StartRequest):
    """Create or reload a translation session for a file."""
    safe_name = Path(req.filename).name
    source_path = (_uploads_dir() / safe_name).resolve()
    if not source_path.is_relative_to(_uploads_dir().resolve()):
        raise HTTPException(400, "Invalid filename")
    if not source_path.exists():
        raise HTTPException(404, "File not found")

    existing = load_session(safe_name)
    if existing:
        return existing

    settings = config.load_settings()
    options = _session_opts(settings, req)
    segments = extract_segments(source_path, options)
    session = {
        "filename": safe_name,
        "segments": segments,
        "options": options,
        "source_lang": req.source_lang or settings.get("source_lang", "en"),
        "target_lang": req.target_lang or settings.get("target_lang", "id"),
    }
    save_session(safe_name, session)
    return session


@router.get("/session/{filename}")
def get_session(filename: str):
    safe_name = Path(filename).name
    session = load_session(safe_name)
    if not session:
        raise HTTPException(404, "No session for this file")
    return session


@router.delete("/session/{filename}")
def reset_session(filename: str):
    safe_name = Path(filename).name
    clear_session(safe_name)
    return {"cleared": safe_name}


@router.post("/live/stream")
async def live_stream(req: LiveRequest):
    provider, settings, provider_cfg = _get_active_provider()
    overrides = {}
    if req.source_lang:
        overrides["source_lang"] = req.source_lang
    if req.target_lang:
        overrides["target_lang"] = req.target_lang
    system_prompt = _build_prompt(settings, req.filename, overrides)
    model = req.model or provider_cfg.get("model", "")

    async def event_stream():
        try:
            async for token in provider.stream_translate(system_prompt, build_user_message(req.source), model):
                yield f"data: {json.dumps({'token': token})}\n\n"
            yield 'data: {"done": true}\n\n'
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.patch("/approve")
def approve(req: ApproveRequest):
    safe_name = Path(req.filename).name
    session = load_session(safe_name)
    if not session:
        raise HTTPException(404, "No session")
    found = False
    for s in session["segments"]:
        if s["id"] == req.segment_id:
            s["translation"] = req.translation
            s["approved"] = True
            s["fuzzy"] = req.fuzzy
            found = True
            break
    if not found:
        raise HTTPException(404, "Segment not found")
    save_session(safe_name, session)
    return {"approved": req.segment_id, "fuzzy": req.fuzzy}


@router.post("/complete/pause/{filename}")
def pause_complete(filename: str):
    _pause_flags[Path(filename).name] = True
    return {"paused": True}


@router.post("/complete/resume/{filename}")
def resume_complete(filename: str):
    _pause_flags[Path(filename).name] = False
    return {"paused": False}


@router.post("/complete/stop/{filename}")
def stop_complete(filename: str):
    _stop_flags[Path(filename).name] = True
    return {"stopped": True}


@router.post("/complete/start")
async def complete_start(req: CompleteRequest):
    """Stream progress events as the full document is translated in batches."""
    provider, settings, provider_cfg = _get_active_provider()
    safe_name = Path(req.filename).name

    session = load_session(safe_name)
    if not session:
        raise HTTPException(404, "No session — call /translate/start first")

    overrides = {}
    if req.source_lang:
        overrides["source_lang"] = req.source_lang
    if req.target_lang:
        overrides["target_lang"] = req.target_lang
    system_prompt = _build_prompt(settings, safe_name, overrides)
    model = req.model or provider_cfg.get("model", "")

    _stop_flags[safe_name] = False
    _pause_flags[safe_name] = False

    async def event_stream():
        import asyncio
        segments = session["segments"]
        total = len(segments)
        yield f"data: {json.dumps({'total': total})}\n\n"

        def _needs_translation(s):
            return not s.get("approved") or not s.get("translation", "").strip()

        pending_idx = [i for i, s in enumerate(segments) if _needs_translation(s)]
        batch_size = max(1, req.batch_size)

        i = 0
        while i < len(pending_idx):
            if _stop_flags.get(safe_name):
                save_session(safe_name, session)
                yield f"data: {json.dumps({'stopped': True, 'done': True})}\n\n"
                return
            while _pause_flags.get(safe_name):
                await asyncio.sleep(0.5)
                if _stop_flags.get(safe_name):
                    save_session(safe_name, session)
                    yield f"data: {json.dumps({'stopped': True, 'done': True})}\n\n"
                    return

            batch_slice = pending_idx[i:i + batch_size]
            batch_texts = [segments[k]["source"] for k in batch_slice]
            try:
                raw = await provider.translate(system_prompt, build_batch_user_message(batch_texts), model)
                translations = _parse_json_array(raw, expected=len(batch_texts))
                for k, t in zip(batch_slice, translations):
                    segments[k]["translation"] = t
                    segments[k]["approved"] = True
                    segments[k].pop("error", None)
                save_session(safe_name, session)
                for k in batch_slice:
                    yield f"data: {json.dumps({'index': k, 'segment': segments[k]})}\n\n"
            except Exception as e:
                for k in batch_slice:
                    segments[k]["error"] = str(e)
                save_session(safe_name, session)
                yield f"data: {json.dumps({'batch_error': str(e), 'indexes': batch_slice})}\n\n"

            i += batch_size

        # Retry pass: translate any segments that ended up with empty translation
        # (can happen when AI returns fewer items than expected and we padded with "")
        empty_idx = [i for i, s in enumerate(segments) if not s.get("translation", "").strip()]
        for k in empty_idx:
            if _stop_flags.get(safe_name):
                break
            try:
                raw = await provider.translate(system_prompt, build_user_message(segments[k]["source"]), model)
                segments[k]["translation"] = raw.strip()
                segments[k]["approved"] = True
                segments[k].pop("error", None)
                save_session(safe_name, session)
                yield f"data: {json.dumps({'index': k, 'segment': segments[k]})}\n\n"
            except Exception as e:
                segments[k]["error"] = str(e)
                save_session(safe_name, session)

        yield f"data: {json.dumps({'done': True, 'total': total})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def _parse_json_array(raw: str, expected: int) -> list[str]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        arr = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("[")
        end = text.rfind("]")
        if start == -1 or end == -1:
            raise ValueError(f"Could not parse JSON array from response: {raw[:200]}")
        arr = json.loads(text[start:end + 1])
    if not isinstance(arr, list):
        raise ValueError("Expected JSON array")
    # Pad or trim to match expected count rather than hard-failing
    result = [str(x) for x in arr]
    if len(result) < expected:
        result.extend([""] * (expected - len(result)))
    elif len(result) > expected:
        result = result[:expected]
    return result


@router.post("/export")
def export_session(req: ExportRequest):
    safe_name = Path(req.filename).name
    source_path = (_uploads_dir() / safe_name).resolve()
    if not source_path.exists():
        raise HTTPException(404, "Source file not found")
    session = load_session(safe_name)
    if not session:
        raise HTTPException(404, "No session")
    out_name = Path(safe_name).stem + "-translated.odt"
    out_path = _uploads_dir() / out_name
    inject_translations(source_path, session["segments"], out_path)
    return {"filename": out_name}
