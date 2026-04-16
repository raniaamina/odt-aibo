import json
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from backend.services.glossary_service import (
    load_glossary, save_glossary, to_csv, from_csv,
)

router = APIRouter(prefix="/glossary", tags=["glossary"])


class GlossaryEntry(BaseModel):
    source: str
    target: str


@router.get("/{scope}")
def get_glossary(scope: str):
    return load_glossary(scope)


@router.post("/{scope}")
def update_glossary(scope: str, entries: list[GlossaryEntry]):
    save_glossary(scope, [e.model_dump() for e in entries])
    return {"saved": len(entries)}


@router.get("/{scope}/export/csv")
def export_csv(scope: str):
    return PlainTextResponse(to_csv(load_glossary(scope)), media_type="text/csv")


@router.post("/{scope}/import/csv")
async def import_csv(scope: str, file: UploadFile = File(...)):
    content = (await file.read()).decode("utf-8")
    try:
        entries = from_csv(content)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_glossary(scope, entries)
    return {"imported": len(entries)}
