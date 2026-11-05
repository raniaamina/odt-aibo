import pytest
from pathlib import Path


@pytest.fixture
def simple_odt(tmp_path):
    """Create a minimal ODT file with two paragraphs."""
    from odf.opendocument import OpenDocumentText
    from odf.text import P

    doc = OpenDocumentText()
    doc.text.addElement(P(text="Hello world"))
    doc.text.addElement(P(text="Second paragraph"))
    path = tmp_path / "simple.odt"
    doc.save(str(path))
    return path


def test_extract_paragraphs_returns_list(simple_odt):
    from backend.services.odt_parser import extract_segments
    segments = extract_segments(simple_odt, {})
    texts = [s["source"] for s in segments if s["type"] == "paragraph"]
    assert "Hello world" in texts
    assert "Second paragraph" in texts


def test_extract_segments_have_required_fields(simple_odt):
    from backend.services.odt_parser import extract_segments
    segments = extract_segments(simple_odt, {})
    for s in segments:
        assert "id" in s
        assert "type" in s
        assert "source" in s
        assert "translation" in s
        assert "approved" in s
        assert "fuzzy" in s
        assert s["translation"] is None
        assert s["approved"] is False
        assert s["fuzzy"] is False


def test_extract_skips_empty_paragraphs(tmp_path):
    from odf.opendocument import OpenDocumentText
    from odf.text import P
    from backend.services.odt_parser import extract_segments

    doc = OpenDocumentText()
    doc.text.addElement(P(text="Hello"))
    doc.text.addElement(P(text=""))
    doc.text.addElement(P(text="   "))
    doc.text.addElement(P(text="World"))
    path = tmp_path / "e.odt"
    doc.save(str(path))

    segments = extract_segments(path, {})
    texts = [s["source"] for s in segments]
    assert "Hello" in texts
    assert "World" in texts
    assert "" not in texts
    assert "   " not in texts


def test_inject_translation_roundtrip(simple_odt, tmp_path):
    from backend.services.odt_parser import extract_segments, inject_translations

    segments = extract_segments(simple_odt, {})
    for s in segments:
        s["translation"] = s["source"].upper()
        s["approved"] = True

    out = tmp_path / "out.odt"
    inject_translations(simple_odt, segments, out)

    new_segments = extract_segments(out, {})
    new_texts = [s["source"] for s in new_segments]
    assert "HELLO WORLD" in new_texts
    assert "SECOND PARAGRAPH" in new_texts
