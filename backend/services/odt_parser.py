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


# ODT XML namespaces
NS = {
    "text":   "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "draw":   "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "table":  "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style":  "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo":     "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
}

_TEXT_P  = f"{{{NS['text']}}}p"
_TEXT_H  = f"{{{NS['text']}}}h"
_DRAW_FRAME   = f"{{{NS['draw']}}}frame"
_TABLE_CELL   = f"{{{NS['table']}}}table-cell"
_TEXT_NOTE    = f"{{{NS['text']}}}note"
_TEXT_NOTEBODY = f"{{{NS['text']}}}note-body"

# Tags whose text content we collect (leaf text containers)
_TRANSPARENT  = {
    f"{{{NS['text']}}}span",
    f"{{{NS['text']}}}a",
    f"{{{NS['text']}}}p",
    f"{{{NS['text']}}}h",
}
# Tags whose text we skip entirely (don't include in segment text)
_SKIP_SUBTREE = {
    f"{{{NS['text']}}}note",
    f"{{{NS['text']}}}note-body",
    f"{{{NS['draw']}}}frame",
}


def _collect_text(elem) -> str:
    """Collect all text content from an element, skipping certain subtrees."""
    parts = []

    def _walk(e):
        if e.tag in _SKIP_SUBTREE:
            return
        if e.text:
            parts.append(e.text)
        for child in e:
            _walk(child)
            if child.tail:
                parts.append(child.tail)

    # Don't add elem.text twice — _walk handles it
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
        new_text = seg["translation"]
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


def _collect_leaf_runs(elem) -> list:
    """Collect all text slot positions in document order.

    Each slot is {"elem": lxml_element, "attr": "text"|"tail"}.
    We include ALL slots (even empty/whitespace-only) so the structure
    is fully represented and we can zero out leftover slots.

    Stops descending into _SKIP_SUBTREE tags.
    The root elem's own .text is slot 0.
    """
    runs = []

    def _walk(e, is_root=False):
        if not is_root and e.tag in _SKIP_SUBTREE:
            # Still record the tail (it belongs to parent context)
            return
        if is_root or e.tag not in _SKIP_SUBTREE:
            runs.append({"elem": e, "attr": "text"})
        for child in e:
            _walk(child)
            runs.append({"elem": child, "attr": "tail"})

    _walk(elem, is_root=True)
    return runs


def _inject_text(elem, new_text: str) -> None:
    """Replace the visible text of a paragraph with new_text.

    Strategy: collect all leaf text slots in order, concatenate their
    current values to get the original text, then re-distribute the new
    text word-by-word into the same slots proportionally.

    This preserves all element structure (spans, links, soft-page-break, etc.)
    while replacing only text content.
    """
    runs = _collect_leaf_runs(elem)
    if not runs:
        elem.text = new_text
        return

    # Get current values (None → "")
    orig_vals = [getattr(r["elem"], r["attr"]) or "" for r in runs]
    orig_total = sum(len(v) for v in orig_vals)

    if orig_total == 0:
        # No existing text — put everything in the root's .text slot
        elem.text = new_text
        return

    if len(runs) == 1:
        setattr(runs[0]["elem"], runs[0]["attr"], new_text)
        return

    # Split new_text into tokens (words + spaces) to distribute cleanly
    tokens = _tokenize(new_text)
    total_tokens = len(tokens)

    # Assign each run a token quota proportional to its original char share
    quotas = []
    for v in orig_vals:
        share = len(v) / orig_total
        quotas.append(max(0, round(share * total_tokens)))

    # Fix rounding so sum(quotas) == total_tokens
    diff = total_tokens - sum(quotas)
    if diff > 0:
        quotas[-1] += diff
    elif diff < 0:
        for i in range(len(quotas) - 1, -1, -1):
            reduce = min(-diff, quotas[i])
            quotas[i] -= reduce
            diff += reduce
            if diff == 0:
                break

    # Assign tokens to slots
    token_pos = 0
    for i, r in enumerate(runs):
        chunk_tokens = tokens[token_pos:token_pos + quotas[i]]
        setattr(r["elem"], r["attr"], "".join(chunk_tokens))
        token_pos += quotas[i]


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
