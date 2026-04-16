import os
import tempfile
import pytest


@pytest.fixture(autouse=True)
def tmp_data_dir(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("ODT_AIBO_DATA_DIR", d)
        import importlib
        import backend.config
        importlib.reload(backend.config)
        import backend.services.session_service as ss
        importlib.reload(ss)
        yield d


def test_load_nonexistent_returns_none():
    from backend.services.session_service import load_session
    assert load_session("missing") is None


def test_save_and_load_roundtrip():
    from backend.services.session_service import save_session, load_session
    data = {"filename": "x.odt", "segments": [{"id": "p_0", "source": "Hi"}]}
    save_session("x.odt", data)
    loaded = load_session("x.odt")
    assert loaded == data


def test_clear_session_removes_file():
    from backend.services.session_service import save_session, clear_session, load_session
    save_session("y.odt", {"foo": "bar"})
    clear_session("y.odt")
    assert load_session("y.odt") is None
