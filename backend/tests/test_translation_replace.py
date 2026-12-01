import tempfile
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.services.session_service import save_session, load_session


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


def test_replace_not_found_session():
    client = TestClient(app)
    resp = client.post("/translate/replace", json={
        "filename": "nonexistent.odt",
        "find": "test",
        "replace": "demo"
    })
    assert resp.status_code == 404


def test_replace_empty_find_raises_400():
    client = TestClient(app)
    resp = client.post("/translate/replace", json={
        "filename": "test.odt",
        "find": "",
        "replace": "demo"
    })
    assert resp.status_code == 400


def test_replace_case_insensitive_and_sensitive():
    client = TestClient(app)
    filename = "doc1.odt"
    session_data = {
        "filename": filename,
        "segments": [
            {"id": "p0", "source": "LibreOffice Writer", "translation": "Writer adalah pengolah kata", "approved": False},
            {"id": "p1", "source": "Use Writer", "translation": "Gunakan writer setiap hari", "approved": True},
            {"id": "p2", "source": "Spreadsheet", "translation": "Calc adalah lembar kerja", "approved": False},
        ]
    }
    save_session(filename, session_data)

    # 1. Case-insensitive replace: "writer" -> "LibreOffice Writer"
    resp = client.post("/translate/replace", json={
        "filename": filename,
        "find": "writer",
        "replace": "LibreOffice Writer",
        "match_case": False
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["replaced_count"] == 2
    assert data["updated_segments"] == 2

    # Check updated session in backend
    updated = load_session(filename)
    assert updated["segments"][0]["translation"] == "LibreOffice Writer adalah pengolah kata"
    assert updated["segments"][0]["approved"] is True
    assert updated["segments"][1]["translation"] == "Gunakan LibreOffice Writer setiap hari"
    assert updated["segments"][1]["approved"] is True

    # 2. Case-sensitive replace: "adalah" -> "merupakan"
    resp2 = client.post("/translate/replace", json={
        "filename": filename,
        "find": "adalah",
        "replace": "merupakan",
        "match_case": True
    })
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["replaced_count"] == 2
    assert data2["updated_segments"] == 2

    # 3. Special regex characters safety test: e.g. "(v1.0)"
    updated["segments"][0]["translation"] = "Versi (v1.0) selesai"
    save_session(filename, updated)
    resp3 = client.post("/translate/replace", json={
        "filename": filename,
        "find": "(v1.0)",
        "replace": "(v2.0)",
        "match_case": False
    })
    assert resp3.status_code == 200
    assert resp3.json()["replaced_count"] == 1
    assert load_session(filename)["segments"][0]["translation"] == "Versi (v2.0) selesai"
