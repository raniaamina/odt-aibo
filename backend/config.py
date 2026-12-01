import json
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("ODT_AIBO_DATA_DIR", Path.home() / ".odt-aibo"))

_DEFAULTS = {
    "source_lang": "en",
    "target_lang": "id",
    "tone": "formal",
    "providers": [],
    "active_provider": None,
    "include_headers_footers": False,
    "include_footnotes": False,
    "include_captions": False,
    "preview_engine": "html",
}


def _settings_path() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / "settings.json"


def load_settings() -> dict:
    path = _settings_path()
    if not path.exists():
        return dict(_DEFAULTS)
    try:
        with path.open() as f:
            data = json.load(f)
    except json.JSONDecodeError:
        return dict(_DEFAULTS)
    return {**_DEFAULTS, **data}


def save_settings(data: dict) -> None:
    path = _settings_path()
    with path.open("w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
