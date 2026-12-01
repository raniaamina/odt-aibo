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


def test_extract_and_inject_preserves_line_break(tmp_path):
    import zipfile
    from lxml import etree
    from odf.opendocument import OpenDocumentText
    from odf.text import P, LineBreak
    from backend.services.odt_parser import extract_segments, inject_translations, NS

    doc = OpenDocumentText()
    p = P(text="Part 2,")
    p.addElement(LineBreak())
    p.addText("Working with Text")
    doc.text.addElement(p)
    src = tmp_path / "lb.odt"
    doc.save(str(src))

    segments = extract_segments(src, {})
    assert len(segments) == 1
    assert segments[0]["source"] == "Part 2,\nWorking with Text"

    segments[0]["translation"] = "Bagian 2,\nBekerja dengan Teks"
    segments[0]["approved"] = True
    out = tmp_path / "lb_out.odt"
    inject_translations(src, segments, out)

    with zipfile.ZipFile(out) as z:
        root = etree.fromstring(z.read("content.xml"))
    p_out = next(root.iter(f"{{{NS['text']}}}p"))
    lb_out = p_out.find(f"{{{NS['text']}}}line-break")
    assert lb_out is not None
    assert lb_out.text is None
    assert p_out.text == "Bagian 2,"
    assert lb_out.tail == "Bekerja dengan Teks"


def test_inject_preserves_sequence_ref_without_duplication(tmp_path):
    import zipfile
    from lxml import etree
    from odf.opendocument import OpenDocumentText
    from odf.text import P, SequenceRef
    from backend.services.odt_parser import extract_segments, inject_translations, NS

    doc = OpenDocumentText()
    p = P(text="See (Figure ")
    ref = SequenceRef(refname="refFigure0", referenceformat="value", text="2")
    p.addElement(ref)
    p.addText(") below.")
    doc.text.addElement(p)
    src = tmp_path / "ref.odt"
    doc.save(str(src))

    segments = extract_segments(src, {})
    assert segments[0]["source"] == "See (Figure 2) below."

    segments[0]["translation"] = "Lihat (Gambar 2) di bawah."
    segments[0]["approved"] = True
    out = tmp_path / "ref_out.odt"
    inject_translations(src, segments, out)

    with zipfile.ZipFile(out) as z:
        root = etree.fromstring(z.read("content.xml"))
    p_out = next(root.iter(f"{{{NS['text']}}}p"))
    ref_out = p_out.find(f"{{{NS['text']}}}sequence-ref")
    assert ref_out is not None
    assert p_out.text == "Lihat (Gambar "
    assert ref_out.text == "2"
    assert ref_out.tail == ") di bawah."


def test_inject_preserves_bold_and_italic_spans_accurately(tmp_path):
    import zipfile
    from lxml import etree
    from odf.opendocument import OpenDocumentText
    from odf.text import P, Span
    from backend.services.odt_parser import extract_segments, inject_translations, NS, _collect_text

    doc = OpenDocumentText()
    p = P(text="2) Press ")
    p.addElement(Span(stylename="Italic", text="Shift+F8"))
    p.addText(", or click the ")
    p.addElement(Span(stylename="Bold", text="Selection"))
    p.addText(" mode icon on the Status bar and select ")
    p.addElement(Span(stylename="Bold", text="Adding Selection"))
    p.addText(" in the list, to activate ")
    p.addElement(Span(stylename="Italic", text="Adding"))
    p.addText(" selection mode.")
    doc.text.addElement(p)
    src = tmp_path / "spans.odt"
    doc.save(str(src))

    segments = extract_segments(src, {})
    translated = (
        "2) Tekan Shift+F8, atau klik ikon Selection mode di Status bar "
        "dan pilih Adding Selection dalam daftar, untuk mengaktifkan mode Adding selection."
    )
    segments[0]["translation"] = translated
    segments[0]["approved"] = True
    out = tmp_path / "spans_out.odt"
    inject_translations(src, segments, out)

    with zipfile.ZipFile(out) as z:
        root = etree.fromstring(z.read("content.xml"))
    p_out = next(root.iter(f"{{{NS['text']}}}p"))
    spans = p_out.findall(f"{{{NS['text']}}}span")
    assert [sp.text for sp in spans] == ["Shift+F8", "Selection", "Adding Selection", "Adding"]
    assert _collect_text(p_out) == translated


def test_inject_preserves_toc_tab_and_page_number(tmp_path):
    import zipfile
    from lxml import etree
    from odf.opendocument import OpenDocumentText
    from odf.text import P, A, Tab
    from backend.services.odt_parser import extract_segments, inject_translations, NS

    entries = [
        ("Copyright", "2", "Copyright2", "Copyright", "2"),
        ("Chapter 2, Working with Text: Basics", "41", "Bab 2, Bekerja dengan Teks: Dasar-dasar41", "Bab 2, Bekerja dengan Teks: Dasar-dasar", "41"),
        ("Who is this book for?", "10", "Untuk siapa buku ini?", "Untuk siapa buku ini?", "10"),
        ("What is Writer?", "18", "Apa itu Writer?\t18", "Apa itu Writer?", "18"),
        ("What is Writer?", "18", "What is Writer?18", "What is Writer?", "18"),
    ]

    doc = OpenDocumentText()
    for title, page, _, _, _ in entries:
        p = P()
        a = A(href="#ref", text=title)
        p.addElement(a)
        p.addElement(Tab())
        p.addText(page)
        doc.text.addElement(p)

    src = tmp_path / "toc.odt"
    doc.save(str(src))

    segments = extract_segments(src, {})
    assert len(segments) == len(entries)
    assert segments[0]["source"] == "Copyright\t2"

    for seg, (_, _, trans, _, _) in zip(segments, entries):
        seg["translation"] = trans
        seg["approved"] = True

    out = tmp_path / "toc_out.odt"
    inject_translations(src, segments, out)

    with zipfile.ZipFile(out) as z:
        root = etree.fromstring(z.read("content.xml"))
    p_elems = list(root.iter(f"{{{NS['text']}}}p"))
    for p_el, (_, _, _, exp_title, exp_page) in zip(p_elems, entries):
        a_el = p_el.find(f"{{{NS['text']}}}a")
        tab_el = p_el.find(f"{{{NS['text']}}}tab")
        assert a_el is not None and tab_el is not None
        assert tab_el.text is None
        assert a_el.text == exp_title
        assert tab_el.tail == exp_page


