from pathlib import Path
import backend.config as config


def _rules_path(scope: str) -> Path:
    d = config.DATA_DIR / "rules"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{scope}.md"


def load_rules(scope: str) -> str:
    path = _rules_path(scope)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def save_rules(scope: str, content: str) -> None:
    _rules_path(scope).write_text(content, encoding="utf-8")


def merge_rules(global_rules: str, project_rules: str) -> str:
    parts = []
    if global_rules.strip():
        parts.append(f"## Global Rules\n{global_rules.strip()}")
    if project_rules.strip():
        parts.append(f"## Project Rules\n{project_rules.strip()}")
    return "\n\n".join(parts)
