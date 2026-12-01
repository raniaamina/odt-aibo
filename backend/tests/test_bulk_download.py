import tempfile
import zipfile
import io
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


def _create_sample_odt(dest: Path, text: str = "Hello"):
    doc = OpenDocumentText()
    doc.text.addElement(P(text=text))
    doc.save(str(dest))


def test_bulk_download_zip_odt_format():
    client = TestClient(app)
    uploads = config.DATA_DIR / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)

    _create_sample_odt(uploads / "doc_a.odt", "File A Source")
    _create_sample_odt(uploads / "doc_b.odt", "File B Source")

    save_session("doc_a.odt", {
        "filename": "doc_a.odt",
        "segments": [{"id": "p_0", "source": "File A Source", "translation": "File A Terjemahan", "approved": True}]
    })

    resp = client.post("/files/bulk-download", json={
        "filenames": ["doc_a.odt", "doc_b.odt"],
        "format": "odt"
    })
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"

    # Inspect zip contents
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        namelist = zf.namelist()
        assert "doc_a-translated.odt" in namelist
        assert "doc_b-translated.odt" in namelist


def test_bulk_download_empty_list_returns_400():
    client = TestClient(app)
    resp = client.post("/files/bulk-download", json={
        "filenames": [],
        "format": "odt"
    })
    assert resp.status_code == 400


def test_bulk_download_invalid_format_returns_400():
    client = TestClient(app)
    resp = client.post("/files/bulk-download", json={
        "filenames": ["dummy.odt"],
        "format": "docx"
    })
    assert resp.status_code == 400
