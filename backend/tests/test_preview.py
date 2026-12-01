import pytest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from odf.opendocument import OpenDocumentText
from odf.text import P, Span, LineBreak, SequenceRef

from backend.main import app
import backend.config as config
from backend.services.session_service import save_session


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    (tmp_path / "uploads").mkdir(parents=True, exist_ok=True)
    return TestClient(app)


def _create_rich_odt(path: Path):
    doc = OpenDocumentText()
    p1 = P(text="Part 2,")
    p1.addElement(LineBreak())
    p1.addText("Working with ")
    p1.addElement(Span(stylename="Bold", text="Selection"))
    doc.text.addElement(p1)

    p2 = P(text="See Figure ")
    p2.addElement(SequenceRef(refname="refFigure0", referenceformat="value", text="2"))
    doc.text.addElement(p2)
    doc.save(str(path))


def test_preview_invalid_kind_returns_400(client):
    res = client.get("/api/files/sample.odt/preview?kind=invalid")
    assert res.status_code == 400


def test_preview_missing_file_returns_404(client):
    res = client.get("/api/files/nonexistent.odt/preview?kind=translated")
    assert res.status_code == 404


def test_preview_source_and_translated_native_html(client, tmp_path):
    odt_path = tmp_path / "uploads" / "sample.odt"
    _create_rich_odt(odt_path)

    save_session("sample.odt", {
        "filename": "sample.odt",
        "segments": [
            {
                "id": "p_0",
                "type": "paragraph",
                "source": "Part 2,\nWorking with Selection",
                "translation": "Bagian 2,\nBekerja dengan Selection",
                "approved": True,
                "fuzzy": False,
            },
            {
                "id": "p_1",
                "type": "paragraph",
                "source": "See Figure 2",
                "translation": "Lihat Gambar 2",
                "approved": True,
                "fuzzy": True,
            },
        ],
    })

    res_src = client.get("/api/files/sample.odt/preview?kind=source&active=p_0")
    assert res_src.status_code == 200
    assert "text/html" in res_src.headers["content-type"]
    assert "Part 2," in res_src.text
    assert "<br/>" in res_src.text
    assert "odt-field" in res_src.text
    assert 'data-seg-id="p_0"' in res_src.text
    assert "odt-active-seg" in res_src.text
    assert "selectSegment" in res_src.text

    res_trans = client.get("/api/files/sample.odt/preview?kind=translated")
    assert res_trans.status_code == 200
    assert "text/html" in res_trans.headers["content-type"]
    assert "Bagian 2," in res_trans.text
    assert "Bekerja dengan" in res_trans.text
    assert "Lihat Gambar" in res_trans.text
    assert "odt-field" in res_trans.text


def test_preview_invalid_engine_returns_400(client):
    res = client.get("/api/files/sample.odt/preview?kind=source&engine=unknown")
    assert res.status_code == 400


def test_preview_libreoffice_engine_inline_pdf(client, tmp_path):
    odt_path = tmp_path / "uploads" / "sample.odt"
    _create_rich_odt(odt_path)

    def fake_convert(in_odt: Path, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        pdf = out_dir / f"{in_odt.stem}.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%fake\n")
        return pdf

    with patch("backend.routers.files.convert_odt_to_pdf", side_effect=fake_convert):
        res = client.get("/api/files/sample.odt/preview?kind=source&engine=libreoffice")
        assert res.status_code == 200
        assert res.headers["content-type"] == "application/pdf"
        assert res.headers["content-disposition"].startswith("inline;")


def test_preview_libreoffice_interactive_html_and_page_image(client, tmp_path):
    odt_path = tmp_path / "uploads" / "sample.odt"
    _create_rich_odt(odt_path)

    fake_pages = [
        {"p": 1, "w": 595.0, "h": 842.0, "words": [["Part", 50.0, 60.0, 80.0, 72.0], ["2", 85.0, 60.0, 95.0, 72.0]]}
    ]

    def fake_convert(in_odt: Path, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        pdf = out_dir / f"{in_odt.stem}.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%fake\n")
        return pdf

    def fake_page_img(pdf_path: Path, page_num: int, cache_dir: Path, version_tag: str = "0") -> Path:
        jpg = cache_dir / f"page_{page_num}.jpg"
        jpg.write_bytes(b"\xff\xd8\xff\xe0fakejpg")
        return jpg

    with patch("backend.routers.files.convert_odt_to_pdf", side_effect=fake_convert), \
         patch("backend.routers.files.poppler_available", return_value=True), \
         patch("backend.routers.files.extract_pdf_pages_bbox", return_value=fake_pages), \
         patch("backend.routers.files.render_pdf_page_image", side_effect=fake_page_img):
        res = client.get("/api/files/sample.odt/preview?kind=source&engine=libreoffice&active=p_0")
        assert res.status_code == 200
        assert "text/html" in res.headers["content-type"]
        assert "lo-overlay" in res.text
        assert "highlightText" in res.text
        assert "selectSegmentByText" in res.text

        res_img = client.get("/api/files/sample.odt/preview-page?kind=source&page=1&v=0")
        assert res_img.status_code == 200
        assert res_img.headers["content-type"] == "image/jpeg"

        res_data = client.get("/api/files/sample.odt/preview-data?kind=translated&v=2")
        assert res_data.status_code == 200
        assert res_data.json() == {"v": "2", "pages": fake_pages}


def test_settings_preview_engine_persists(client):
    res = client.post("/api/settings", json={"preview_engine": "libreoffice"})
    assert res.status_code == 200
    assert res.json()["preview_engine"] == "libreoffice"

    res_get = client.get("/api/settings")
    assert res_get.status_code == 200
    assert res_get.json()["preview_engine"] == "libreoffice"
