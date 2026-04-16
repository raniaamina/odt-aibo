import tempfile
import pytest


@pytest.fixture(autouse=True)
def tmp_data_dir(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("ODT_AIBO_DATA_DIR", d)
        import importlib, backend.config
        importlib.reload(backend.config)
        import backend.services.rules_service as rs
        importlib.reload(rs)
        yield d


def test_load_empty_returns_empty_string():
    from backend.services.rules_service import load_rules
    assert load_rules("global") == ""


def test_save_and_load_roundtrip():
    from backend.services.rules_service import save_rules, load_rules
    save_rules("global", "# Rule\nDo X")
    assert load_rules("global") == "# Rule\nDo X"


def test_merge_rules_formats_sections():
    from backend.services.rules_service import merge_rules
    out = merge_rules("A rule", "B rule")
    assert "## Global Rules" in out
    assert "## Project Rules" in out
    assert "A rule" in out
    assert "B rule" in out
