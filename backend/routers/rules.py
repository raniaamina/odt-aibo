from fastapi import APIRouter
from pydantic import BaseModel
from backend.services.rules_service import load_rules, save_rules

router = APIRouter(prefix="/rules", tags=["rules"])


class RulesUpdate(BaseModel):
    content: str


@router.get("/{scope}")
def get_rules(scope: str):
    return {"content": load_rules(scope)}


@router.post("/{scope}")
def update_rules(scope: str, body: RulesUpdate):
    save_rules(scope, body.content)
    return {"saved": True}
