import tempfile
import pytest


@pytest.fixture(autouse=True)
def tmp_data_dir(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("ODT_AIBO_DATA_DIR", d)
        import importlib, backend.config
        importlib.reload(backend.config)
        import backend.services.glossary_service as gs
        importlib.reload(gs)
        yield d


def test_load_empty_returns_empty_list():
    from backend.services.glossary_service import load_glossary
    assert load_glossary("global") == []


def test_save_and_load_roundtrip():
    from backend.services.glossary_service import save_glossary, load_glossary
    entries = [{"source": "Hello", "target": "Halo"}]
    save_glossary("global", entries)
    assert load_glossary("global") == entries


def test_merge_project_wins_on_conflict():
    from backend.services.glossary_service import merge_glossaries
    g = [{"source": "A", "target": "X"}]
    p = [{"source": "A", "target": "Y"}, {"source": "B", "target": "Z"}]
    merged = merge_glossaries(g, p)
    entries_by_source = {e["source"]: e["target"] for e in merged}
    assert entries_by_source == {"A": "Y", "B": "Z"}


def test_csv_roundtrip():
    from backend.services.glossary_service import to_csv, from_csv
    entries = [{"source": "Hello", "target": "Halo"}]
    csv_text = to_csv(entries)
    assert from_csv(csv_text) == entries


def test_from_csv_invalid_headers_raises():
    from backend.services.glossary_service import from_csv
    with pytest.raises(ValueError):
        from_csv("foo,bar\n1,2\n")
