from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import backend.config as config
from backend.services.providers import build_provider

router = APIRouter(prefix="/providers", tags=["providers"])


class ProviderConfig(BaseModel):
    id: str
    type: str
    label: str
    base_url: str = ""
    api_key: str = ""
    model: str = ""


@router.get("/")
def list_providers():
    return config.load_settings().get("providers", [])


@router.post("/")
def save_provider(provider: ProviderConfig):
    settings = config.load_settings()
    providers = settings.get("providers", [])
    idx = next((i for i, p in enumerate(providers) if p["id"] == provider.id), None)
    if idx is not None:
        providers[idx] = provider.model_dump()
    else:
        providers.append(provider.model_dump())
    settings["providers"] = providers
    config.save_settings(settings)
    return provider


@router.delete("/{provider_id}")
def delete_provider(provider_id: str):
    settings = config.load_settings()
    settings["providers"] = [p for p in settings.get("providers", []) if p["id"] != provider_id]
    config.save_settings(settings)
    return {"deleted": provider_id}


@router.get("/{provider_id}/models")
async def get_models(provider_id: str):
    settings = config.load_settings()
    cfg = next((p for p in settings.get("providers", []) if p["id"] == provider_id), None)
    if not cfg:
        raise HTTPException(404, "Provider not found")
    try:
        provider = build_provider(cfg)
        models = await provider.list_models()
        return {"models": models}
    except Exception as e:
        raise HTTPException(503, f"Could not reach provider: {e}")


@router.patch("/{provider_id}/model")
def set_provider_model(provider_id: str, body: dict):
    model = body.get("model", "")
    settings = config.load_settings()
    for p in settings.get("providers", []):
        if p["id"] == provider_id:
            p["model"] = model
            break
    else:
        raise HTTPException(404, "Provider not found")
    config.save_settings(settings)
    return {"model": model}


@router.post("/active/{provider_id}")
def set_active_provider(provider_id: str):
    settings = config.load_settings()
    settings["active_provider"] = provider_id
    config.save_settings(settings)
    return {"active_provider": provider_id}
