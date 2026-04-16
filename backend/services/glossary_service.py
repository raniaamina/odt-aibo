import csv, io, json
from pathlib import Path
import backend.config as config


def _glossary_path(scope: str) -> Path:
    d = config.DATA_DIR / "glossary"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{scope}.json"


def load_glossary(scope: str) -> list[dict]:
    path = _glossary_path(scope)
    if not path.exists():
        return []
    with path.open() as f:
        return json.load(f)


def save_glossary(scope: str, entries: list[dict]) -> None:
    with _glossary_path(scope).open("w") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)


def merge_glossaries(global_g: list[dict], project_g: list[dict]) -> list[dict]:
    merged = {e["source"]: e for e in global_g}
    for e in project_g:
        merged[e["source"]] = e
    return list(merged.values())


def to_csv(entries: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=["source", "target"])
    writer.writeheader()
    writer.writerows(entries)
    return out.getvalue()


def from_csv(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or set(reader.fieldnames) != {"source", "target"}:
        raise ValueError("CSV must have 'source' and 'target' header columns")
    return [{"source": row["source"], "target": row["target"]} for row in reader]
