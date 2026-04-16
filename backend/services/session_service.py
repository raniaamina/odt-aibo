import json
from pathlib import Path
import backend.config as config


def _session_path(project: str) -> Path:
    d = config.DATA_DIR / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    safe = project.replace("/", "_")
    return d / f"{safe}.json"


def load_session(project: str) -> dict | None:
    path = _session_path(project)
    if not path.exists():
        return None
    with path.open() as f:
        return json.load(f)


def save_session(project: str, data: dict) -> None:
    with _session_path(project).open("w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def clear_session(project: str) -> None:
    path = _session_path(project)
    if path.exists():
        path.unlink()
