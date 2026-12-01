"""ODT parser using direct content.xml manipulation via lxml.

Strategy:
- Extract: traverse content.xml, collect full text of each paragraph/heading.
- Inject: for each approved segment, replace leaf text nodes in the matching
  paragraph proportionally, preserving all XML structure (spans, links, images,
  formatting attributes) exactly.

We never touch element structure, attributes, or non-text nodes.
"""

from pathlib import Path
import shutil
import zipfile
from lxml import etree
from backend.services.text_cleaner import clean_translation_text


# ODT XML namespaces
NS = {
    "text":   "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "draw":   "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "table":  "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style":  "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo":     "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
}

_TEXT_P        = f"{{{NS['text']}}}p"
_TEXT_H        = f"{{{NS['text']}}}h"
_TEXT_SPAN     = f"{{{NS['text']}}}span"
_TEXT_A        = f"{{{NS['text']}}}a"
_LINE_BREAK    = f"{{{NS['text']}}}line-break"
_TAB           = f"{{{NS['text']}}}tab"
_SPACE         = f"{{{NS['text']}}}s"
_DRAW_FRAME    = f"{{{NS['draw']}}}frame"
_TABLE_CELL    = f"{{{NS['table']}}}table-cell"
_TEXT_NOTE     = f"{{{NS['text']}}}note"
_TEXT_NOTEBODY = f"{{{NS['text']}}}note-body"

# Void elements that never hold .text content
_VOID_TAGS = {
    _LINE_BREAK,
    _TAB,
    _SPACE,
    f"{{{NS['text']}}}soft-page-break",
    f"{{{NS['text']}}}bookmark",
    f"{{{NS['text']}}}bookmark-start",
    f"{{{NS['text']}}}bookmark-end",
    f"{{{NS['text']}}}reference-mark",
    f"{{{NS['text']}}}reference-mark-start",
    f"{{{NS['text']}}}reference-mark-end",
    f"{{{NS['text']}}}toc-mark-start",
    f"{{{NS['text']}}}toc-mark-end",
    f"{{{NS['text']}}}alphabetical-index-mark-start",
    f"{{{NS['text']}}}alphabetical-index-mark-end",
}

# Atomic ODT fields managed by LibreOffice (must not have .text overwritten)
_FIELD_TAGS = {
    f"{{{NS['text']}}}sequence-ref",
    f"{{{NS['text']}}}reference-ref",
    f"{{{NS['text']}}}bookmark-ref",
    f"{{{NS['text']}}}note-ref",
    f"{{{NS['text']}}}page-number",
    f"{{{NS['text']}}}page-count",
    f"{{{NS['text']}}}date",
    f"{{{NS['text']}}}time",
    f"{{{NS['text']}}}chapter",
    f"{{{NS['text']}}}title",
    f"{{{NS['text']}}}subject",
    f"{{{NS['text']}}}author-name",
    f"{{{NS['text']}}}file-name",
    f"{{{NS['text']}}}sequence",
    f"{{{NS['text']}}}user-defined",
    f"{{{NS['text']}}}database-display",
    f"{{{NS['text']}}}expression",
    f"{{{NS['text']}}}text-input",
}

# Tags whose text we skip entirely (don't include in segment text)
_SKIP_SUBTREE = {
    f"{{{NS['text']}}}note",
    f"{{{NS['text']}}}note-body",
    f"{{{NS['draw']}}}frame",
}


def _collect_text(elem) -> str:
    """Collect all visible text content from an element, preserving line-breaks, tabs, and spaces."""
    parts = []

    def _walk(e):
        if e.tag in _SKIP_SUBTREE:
            return
        if e.tag == _LINE_BREAK:
            parts.append("\n")
            return
        if e.tag == _TAB:
            parts.append("\t")
            return
        if e.tag == _SPACE:
            count = int(e.get(f"{{{NS['text']}}}c", 1))
            parts.append(" " * count)
            return
        if e.text:
            parts.append(e.text)
        for child in e:
            _walk(child)
            if child.tail:
                parts.append(child.tail)

    if elem.text:
        parts.append(elem.text)
    for child in elem:
        _walk(child)
        if child.tail:
            parts.append(child.tail)

    return "".join(parts)


def _has_ancestor(elem, root, tags: set) -> bool:
    """Check if elem has any ancestor with tag in tags, within root."""
    # Build parent map lazily
    parent = elem.getparent()
    while parent is not None and parent is not root:
        if parent.tag in tags:
            return True
        parent = parent.getparent()
    return False


def _iter_paragraphs(body_elem):
    """Yield all text:p and text:h elements in document order."""
    for elem in body_elem.iter(_TEXT_P, _TEXT_H):
        yield elem


def _load_content_xml(odt_path: Path):
    """Return (content_xml_bytes, lxml_root)."""
    with zipfile.ZipFile(odt_path) as z:
        raw = z.read("content.xml")
    root = etree.fromstring(raw)
    return raw, root


def _find_body(root):
    office_body = root.find(f"{{{NS['office']}}}body")
    if office_body is None:
        raise ValueError("No office:body in content.xml")
    office_text = office_body.find(f"{{{NS['office']}}}text")
    return office_text if office_text is not None else office_body


def extract_segments(odt_path: Path, options: dict) -> list[dict]:
    """Extract translation segments from an ODT file.

    options keys (all default False):
      include_headers_footers, include_footnotes, include_captions
    """
    _, root = _load_content_xml(odt_path)
    body = _find_body(root)

    include_fn      = options.get("include_footnotes", False)
    include_caption = options.get("include_captions", False)
    include_hf      = options.get("include_headers_footers", False)

    _FOOTNOTE_TAGS = {_TEXT_NOTE, _TEXT_NOTEBODY}
    _CAPTION_TAGS  = {_DRAW_FRAME}
    _CELL_TAGS     = {_TABLE_CELL}

    segments: list[dict] = []
    idx = 0

    for elem in _iter_paragraphs(body):
        text = _collect_text(elem).strip()
        if not text:
            continue

        in_footnote = _has_ancestor(elem, root, _FOOTNOTE_TAGS)
        if in_footnote and not include_fn:
            continue

        in_caption = _has_ancestor(elem, root, _CAPTION_TAGS)
        if in_caption and not include_caption:
            continue

        in_cell = _has_ancestor(elem, root, _CELL_TAGS)

        if in_footnote:
            seg_type = "footnote"
        elif in_caption:
            seg_type = "caption"
        elif in_cell:
            seg_type = "table_cell"
        else:
            seg_type = "paragraph"

        segments.append({
            "id": f"p_{idx}",
            "type": seg_type,
            "source": text,
            "translation": None,
            "approved": False,
            "fuzzy": False,
        })
        idx += 1

    # Header / footer paragraphs (from master styles)
    if include_hf:
        _MASTER = f"{{{NS['office']}}}master-styles"
        _HF_TAGS = {
            f"{{{NS['text']}}}header",
            f"{{{NS['text']}}}footer",
        }
        styles_root = root
        for hf_elem in styles_root.iter(*_HF_TAGS):
            hf_type = "header" if "header" in hf_elem.tag else "footer"
            for p in hf_elem.iter(_TEXT_P):
                text = _collect_text(p).strip()
                if not text:
                    continue
                segments.append({
                    "id": f"p_{idx}",
                    "type": hf_type,
                    "source": text,
                    "translation": None,
                    "approved": False,
                    "fuzzy": False,
                })
                idx += 1

    return segments


def inject_translations(odt_path: Path, segments: list[dict], out_path: Path) -> None:
    """Inject translations into ODT, preserving all XML structure and formatting.

    For each approved segment, we replace the text content of the matching
    paragraph's leaf text nodes proportionally — keeping all element structure,
    attributes, inline spans, links, images, etc. intact.
    If a segment is marked fuzzy, it is highlighted with a yellow stabilo background.
    """
    id_to_segment: dict[str, dict] = {
        s["id"]: s
        for s in segments
        if s.get("approved") and s.get("translation")
    }

    if not id_to_segment:
        shutil.copy2(odt_path, out_path)
        return

    # Infer filter options from segment types present
    has_footnote = any(s.get("type") == "footnote" for s in segments)
    has_caption  = any(s.get("type") == "caption"  for s in segments)
    has_fuzzy    = any(s.get("fuzzy") for s in id_to_segment.values())

    _FOOTNOTE_TAGS = {_TEXT_NOTE, _TEXT_NOTEBODY}
    _CAPTION_TAGS  = {_DRAW_FRAME}

    _, root = _load_content_xml(odt_path)
    body = _find_body(root)

    if has_fuzzy:
        _ensure_fuzzy_style(root)

    idx = 0
    for elem in _iter_paragraphs(body):
        text = _collect_text(elem).strip()
        if not text:
            continue

        in_footnote = _has_ancestor(elem, root, _FOOTNOTE_TAGS)
        if in_footnote and not has_footnote:
            continue

        in_caption = _has_ancestor(elem, root, _CAPTION_TAGS)
        if in_caption and not has_caption:
            continue

        seg_id = f"p_{idx}"
        idx += 1

        if seg_id not in id_to_segment:
            continue

        seg = id_to_segment[seg_id]
        new_text = clean_translation_text(seg["translation"])
        _inject_text(elem, new_text)

        if seg.get("fuzzy"):
            _apply_fuzzy_highlight(elem)

    # Write modified content.xml back into a copy of the ODT zip
    new_xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    _repack_odt(odt_path, out_path, {"content.xml": new_xml})


def _ensure_fuzzy_style(root) -> None:
    """Ensure FuzzyHighlight character style exists in automatic-styles with yellow background."""
    auto_styles = root.find(f"{{{NS['office']}}}automatic-styles")
    if auto_styles is None:
        auto_styles = etree.Element(f"{{{NS['office']}}}automatic-styles")
        root.insert(0, auto_styles)
    for s in auto_styles.iter(f"{{{NS['style']}}}style"):
        if s.get(f"{{{NS['style']}}}name") == "FuzzyHighlight":
            return
    style_elem = etree.SubElement(auto_styles, f"{{{NS['style']}}}style", {
        f"{{{NS['style']}}}name": "FuzzyHighlight",
        f"{{{NS['style']}}}family": "text",
    })
    etree.SubElement(style_elem, f"{{{NS['style']}}}text-properties", {
        f"{{{NS['fo']}}}background-color": "#ffff00",
    })


def _apply_fuzzy_highlight(elem) -> None:
    """Wrap paragraph text and inline elements in a text:span with FuzzyHighlight style."""
    if len(elem) == 1 and elem[0].get(f"{{{NS['text']}}}style-name") == "FuzzyHighlight":
        return
    span = etree.Element(f"{{{NS['text']}}}span", {
        f"{{{NS['text']}}}style-name": "FuzzyHighlight",
    })
    span.text = elem.text
    elem.text = None
    for child in list(elem):
        span.append(child)
    elem.append(span)


def _collect_slots(elem) -> list[dict]:
    """Collect structured slots in document order.

    Slot kinds:
    - "text": editable .text or .tail attribute on an element
    - "linebreak": <text:line-break/> (void, represents '\\n')
    - "tab": <text:tab/> (void, represents '\\t')
    - "space": <text:s/> (void, represents spaces)
    - "field": atomic LibreOffice field (<text:sequence-ref>, etc.), .text must not be modified
    """
    slots: list[dict] = []

    def _walk(e, is_root=False, in_span=False):
        if not is_root and e.tag in _SKIP_SUBTREE:
            return
        if not is_root and e.tag == _LINE_BREAK:
            slots.append({"kind": "linebreak", "elem": e, "orig": "\n"})
            return
        if not is_root and e.tag == _TAB:
            slots.append({"kind": "tab", "elem": e, "orig": "\t"})
            return
        if not is_root and e.tag == _SPACE:
            count = int(e.get(f"{{{NS['text']}}}c", 1))
            slots.append({"kind": "space", "elem": e, "orig": " " * count})
            return
        if not is_root and e.tag in _VOID_TAGS:
            return
        if not is_root and e.tag in _FIELD_TAGS:
            slots.append({"kind": "field", "elem": e, "orig": _collect_text(e)})
            return

        child_in_span = in_span or (not is_root and e.tag in (_TEXT_SPAN, _TEXT_A))
        slots.append({
            "kind": "text",
            "elem": e,
            "attr": "text",
            "orig": e.text or "",
            "is_styled": child_in_span,
        })
        for child in e:
            _walk(child, is_root=False, in_span=child_in_span)
            slots.append({
                "kind": "text",
                "elem": child,
                "attr": "tail",
                "orig": child.tail or "",
                "is_styled": child_in_span,
            })

    _walk(elem, is_root=True, in_span=False)
    return slots


def _has_word_boundary(text: str, start: int, end: int) -> bool:
    """Check that alphanumeric edges of text[start:end] don't split a word."""
    if start < end and text[start].isalnum() and start > 0 and text[start - 1].isalnum():
        return False
    if start < end and text[end - 1].isalnum() and end < len(text) and text[end].isalnum():
        return False
    return True


def _find_anchor_match(
    new_text: str,
    anchor: str,
    search_start: int,
    expected_pos: int,
    require_boundary: bool = True,
    case_insensitive_fallback: bool = True,
) -> tuple[int, int] | None:
    """Find the best occurrence of anchor in new_text[search_start:] closest to expected_pos."""
    if not anchor:
        return None

    def _search(haystack: str, needle: str) -> list[tuple[int, int]]:
        matches = []
        pos = search_start
        while True:
            idx = haystack.find(needle, pos)
            if idx == -1:
                break
            end = idx + len(needle)
            if not require_boundary or _has_word_boundary(new_text, idx, end):
                matches.append((idx, end))
            pos = idx + 1
        return matches

    candidates = _search(new_text, anchor)
    if not candidates and case_insensitive_fallback:
        candidates = _search(new_text.lower(), anchor.lower())

    if not candidates:
        return None

    return min(candidates, key=lambda m: abs(m[0] - expected_pos))


def _distribute_gap(text_slots: list[dict], gap_text: str) -> None:
    """Distribute gap_text across editable text_slots proportionally by original length."""
    if not text_slots:
        return
    if len(text_slots) == 1:
        setattr(text_slots[0]["elem"], text_slots[0]["attr"], gap_text)
        return

    orig_vals = [s["orig"] for s in text_slots]
    orig_total = sum(len(v) for v in orig_vals)

    if orig_total == 0:
        setattr(text_slots[0]["elem"], text_slots[0]["attr"], gap_text)
        for s in text_slots[1:]:
            setattr(s["elem"], s["attr"], "")
        return

    tokens = _tokenize(gap_text)
    total_tokens = len(tokens)

    quotas = []
    for v in orig_vals:
        share = len(v) / orig_total
        quotas.append(max(0, round(share * total_tokens)))

    diff = total_tokens - sum(quotas)
    if diff > 0:
        # Prefer adding leftover tokens to the last originally non-empty slot
        target_idx = len(quotas) - 1
        for i in range(len(orig_vals) - 1, -1, -1):
            if orig_vals[i]:
                target_idx = i
                break
        quotas[target_idx] += diff
    elif diff < 0:
        for i in range(len(quotas) - 1, -1, -1):
            reduce = min(-diff, quotas[i])
            quotas[i] -= reduce
            diff += reduce
            if diff == 0:
                break

    token_pos = 0
    for i, s in enumerate(text_slots):
        chunk = "".join(tokens[token_pos:token_pos + quotas[i]])
        setattr(s["elem"], s["attr"], chunk)
        token_pos += quotas[i]


def _inject_text(elem, new_text: str) -> None:
    """Replace the visible text of a paragraph with new_text accurately.

    Uses anchor-based alignment for line-breaks, atomic ODT fields (e.g.
    <text:sequence-ref>), and verbatim inline spans (<text:span>/<text:a>),
    then distributes remaining text proportionally within each bounded gap.
    """
    slots = _collect_slots(elem)
    if not slots:
        elem.text = new_text
        return

    text_slots = [s for s in slots if s["kind"] == "text"]
    orig_total = sum(len(s["orig"]) for s in slots)

    if orig_total == 0:
        if text_slots:
            setattr(text_slots[0]["elem"], text_slots[0]["attr"], new_text)
            for s in text_slots[1:]:
                setattr(s["elem"], s["attr"], "")
        else:
            elem.text = new_text
        return

    if len(slots) == 1 and slots[0]["kind"] == "text":
        setattr(slots[0]["elem"], slots[0]["attr"], new_text)
        return

    # Compute original character offsets for expected-position scoring
    orig_offsets = []
    pos = 0
    for s in slots:
        orig_offsets.append(pos)
        pos += len(s["orig"])

    # Phase 1: Match structural and verbatim anchors left-to-right
    import re
    anchors: list[tuple[int, int, int]] = []  # (slot_idx, match_start, match_end)
    search_start = 0
    forced_tail_text: str | None = None

    for i, s in enumerate(slots):
        kind = s["kind"]
        expected_pos = round((orig_offsets[i] / orig_total) * len(new_text))
        match = None

        if kind == "linebreak":
            match = _find_anchor_match(
                new_text, "\n", search_start, expected_pos,
                require_boundary=False, case_insensitive_fallback=False,
            )
        elif kind == "tab":
            tab_match = _find_anchor_match(
                new_text, "\t", search_start, expected_pos,
                require_boundary=False, case_insensitive_fallback=False,
            )
            if tab_match is not None:
                match = tab_match
            else:
                # Check if this tab separates a TOC/index title from a trailing page number
                after_slots = slots[i + 1:]
                has_later_break = any(x["kind"] in ("tab", "linebreak") for x in after_slots)
                expected_page = "".join(x["orig"] for x in after_slots).strip()
                if (
                    not has_later_break
                    and expected_page
                    and len(expected_page) <= 8
                    and re.fullmatch(r"\d+|[ivxlcdm]+", expected_page, re.IGNORECASE)
                ):
                    rem = new_text[search_start:].rstrip()
                    orig_before = "".join(x["orig"] for x in slots[:i])
                    orig_full = orig_before + expected_page
                    page_pat = re.compile(r"^(.*?)(\s*)" + re.escape(expected_page) + r"$")
                    m_page = page_pat.match(rem)
                    should_split_tail = False
                    if m_page and (m_page.group(1).strip() or anchors):
                        if not orig_before.rstrip().endswith(expected_page):
                            should_split_tail = True
                        elif rem.count(expected_page) >= orig_full.count(expected_page):
                            should_split_tail = True

                    if should_split_tail:
                        title_end = search_start + len(m_page.group(1))
                        page_start = title_end + len(m_page.group(2))
                        anchors.append((i, title_end, page_start))
                        break
                    else:
                        # Page number was dropped from translation; keep full title before tab and restore page number
                        end_pos = len(new_text.rstrip())
                        anchors.append((i, end_pos, end_pos))
                        forced_tail_text = expected_page
                        break
        elif kind == "field":
            anchor = s["orig"].strip()
            if anchor:
                match = _find_anchor_match(
                    new_text, anchor, search_start, expected_pos,
                    require_boundary=True, case_insensitive_fallback=True,
                )
        elif kind == "text" and s["is_styled"]:
            anchor = s["orig"].strip()
            # Match styled spans >= 2 chars (or single alnum char as standalone word)
            if len(anchor) >= 2 or (len(anchor) == 1 and anchor.isalnum()):
                cand = _find_anchor_match(
                    new_text, anchor, search_start, expected_pos,
                    require_boundary=True, case_insensitive_fallback=True,
                )
                if cand is not None:
                    # Guard against matching an unrelated occurrence way too far from expected_pos
                    max_drift = max(50, int(len(new_text) * 0.45))
                    if abs(cand[0] - expected_pos) <= max_drift:
                        match = cand

        if match is not None:
            anchors.append((i, match[0], match[1]))
            search_start = match[1]

    # Phase 2: Fill anchors and distribute each bounded gap
    prev_slot = 0
    prev_text_pos = 0

    for slot_idx, m_start, m_end in anchors:
        gap_slots = [s for s in slots[prev_slot:slot_idx] if s["kind"] == "text"]
        _distribute_gap(gap_slots, new_text[prev_text_pos:m_start])

        anchor_slot = slots[slot_idx]
        if anchor_slot["kind"] == "text":
            setattr(anchor_slot["elem"], anchor_slot["attr"], new_text[m_start:m_end])
        # Note: for "field", "linebreak", and "tab", we leave the XML element untouched
        # and consume new_text[m_start:m_end] so it is never duplicated into surrounding tails.

        prev_slot = slot_idx + 1
        prev_text_pos = m_end

    # Final trailing gap
    tail_slots = [s for s in slots[prev_slot:] if s["kind"] == "text"]
    tail_content = forced_tail_text if forced_tail_text is not None else new_text[prev_text_pos:]
    _distribute_gap(tail_slots, tail_content)


def _tokenize(text: str) -> list[str]:
    """Split text into alternating word/space tokens, preserving spaces."""
    import re
    # Split on whitespace boundaries, keeping the separators
    parts = re.split(r'(\s+)', text)
    return [p for p in parts if p]  # remove empty strings


def _repack_odt(src_path: Path, dst_path: Path, replacements: dict[str, bytes]) -> None:
    """Copy src ODT zip to dst, replacing specified files."""
    shutil.copy2(src_path, dst_path)
    with zipfile.ZipFile(dst_path, "a") as zout:
        for name, data in replacements.items():
            # ZipFile "a" mode will append; we need to replace.
            # Workaround: write to a temp then repack.
            pass

    # Proper repack: read all, write new
    import tempfile, os
    with tempfile.NamedTemporaryFile(delete=False, suffix=".odt") as tmp:
        tmp_path = tmp.name

    try:
        with zipfile.ZipFile(src_path, "r") as zin, \
             zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename in replacements:
                    zout.writestr(item, replacements[item.filename])
                else:
                    zout.writestr(item, zin.read(item.filename))
        shutil.move(tmp_path, dst_path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
