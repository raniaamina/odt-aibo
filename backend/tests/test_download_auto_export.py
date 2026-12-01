import tempfile
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from odf.opendocument import OpenDocumentText
from odf.text import P
from backend.main import app
from backend.services.session_service import save_session
import backend.config as config


@pytest.fixture(autouse=True)
def tmp_env(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("ODT_AIBO_DATA_DIR", d)
        import importlib
        importlib.reload(config)
        import backend.routers.files as files_router
        importlib.reload(files_router)
        yield d


def _create_sample_odt(dest: Path):
    doc = OpenDocumentText()
    doc.text.addElement(P(text="Hello world"))
    doc.save(str(dest))


def test_download_auto_exports_when_session_exists():
    client = TestClient(app)
    uploads = config.DATA_DIR / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    source_file = uploads / "test_doc.odt"
    _create_sample_odt(source_file)

    # Save session with translations, but do NOT export
    session_data = {
        "filename": "test_doc.odt",
        "segments": [
            {"id": "p_0", "source": "Hello world", "translation": "Halo dunia", "approved": True}
        ]
    }
    save_session("test_doc.odt", session_data)

    # Verify translated odt doesn't exist yet before download
    translated_odt = uploads / "test_doc-translated.odt"
    assert not translated_odt.exists()

    # Call download endpoint
    resp = client.get("/files/test_doc.odt/download?format=odt")
    assert resp.status_code == 200
    assert translated_odt.exists()

    # Verify content in translated odt
    from backend.services.odt_parser import extract_segments
    segs = extract_segments(translated_odt, {})
    assert any("Halo dunia" in s.get("source", "") for s in segs)


def test_download_copies_source_if_no_session():
    client = TestClient(app)
    uploads = config.DATA_DIR / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    source_file = uploads / "plain.odt"
    _create_sample_odt(source_file)

    resp = client.get("/files/plain.odt/download?format=odt")
    assert resp.status_code == 200
    translated_odt = uploads / "plain-translated.odt"
    assert translated_odt.exists()


def test_download_nonexistent_returns_404():
    client = TestClient(app)
    resp = client.get("/files/missing.odt/download?format=odt")
    assert resp.status_code == 404
