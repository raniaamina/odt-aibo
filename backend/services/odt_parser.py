from pathlib import Path
from odf.opendocument import load
from odf.text import P, H


def _node_text(node) -> str:
    """Recursively collect text content from a node."""
    parts = []
    for child in node.childNodes:
        if child.nodeType == 3:
            parts.append(child.data)
        elif hasattr(child, "childNodes"):
            parts.append(_node_text(child))
    return "".join(parts)


def _set_node_text(node, new_text: str) -> None:
    """Replace all text content of a node with new_text, keeping styling attrs intact.

    Strategy: wipe all child nodes (text nodes and styled spans), then add a single
    text node with the new content. This preserves the paragraph/heading node itself
    and its style-name attribute, but flattens inline runs.

    Note: odfpy's removeChild asserts child is an Element (not Text/Childless), so
    we directly manipulate the childNodes list to avoid that assertion.
    """
    import odf.element as _e
    children = list(node.childNodes)
    for child in children:
        if isinstance(child, _e.Element):
            node.removeChild(child)
        else:
            # Raw text node — bypass removeChild (which fails for non-Element nodes)
            node.childNodes.remove(child)
    if new_text:
        node.addText(new_text)


def _is_in_ancestor(node, ancestor_tag_names: set[str]) -> bool:
    parent = node.parentNode
    while parent is not None and hasattr(parent, "tagName"):
        if parent.tagName in ancestor_tag_names:
            return True
        parent = parent.parentNode
    return False


def extract_segments(odt_path: Path, options: dict) -> list[dict]:
    """Extract translation segments from an ODT file.

    options keys (all default False):
      include_headers_footers, include_footnotes, include_captions

    Tables (paragraphs inside table cells) are always included.
    """
    doc = load(str(odt_path))
    segments: list[dict] = []
    idx = 0

    include_hf = options.get("include_headers_footers", False)
    include_fn = options.get("include_footnotes", False)
    include_caption = options.get("include_captions", False)

    footnote_tags = {"text:note", "text:note-body"}
    caption_ancestor_tags = {"draw:frame"}

    all_paragraphs = doc.getElementsByType(P) + doc.getElementsByType(H)

    for node in all_paragraphs:
        text = _node_text(node).strip()
        if not text:
            continue

        in_footnote = _is_in_ancestor(node, footnote_tags)
        if in_footnote and not include_fn:
            continue

        in_caption = _is_in_ancestor(node, caption_ancestor_tags)
        if in_caption and not include_caption:
            continue

        in_cell = _is_in_ancestor(node, {"table:table-cell"})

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
        })
        idx += 1

    if include_hf:
        from odf.style import Header, Footer
        for hf_type, tag in (("header", Header), ("footer", Footer)):
            for node in doc.getElementsByType(tag):
                for p in node.getElementsByType(P):
                    text = _node_text(p).strip()
                    if not text:
                        continue
                    segments.append({
                        "id": f"p_{idx}",
                        "type": hf_type,
                        "source": text,
                        "translation": None,
                        "approved": False,
                    })
                    idx += 1

    return segments


def inject_translations(odt_path: Path, segments: list[dict], out_path: Path) -> None:
    """Inject translations back into ODT and save to out_path.

    Matches segments by order (same traversal as extract_segments).
    Only segments with approved=True and non-empty translation are applied.
    """
    doc = load(str(odt_path))
    all_paragraphs = doc.getElementsByType(P) + doc.getElementsByType(H)

    id_to_translation: dict[str, str] = {}
    for s in segments:
        if s.get("approved") and s.get("translation"):
            id_to_translation[s["id"]] = s["translation"]

    idx = 0
    for node in all_paragraphs:
        text = _node_text(node).strip()
        if not text:
            continue
        seg_id = f"p_{idx}"
        idx += 1
        if seg_id in id_to_translation:
            _set_node_text(node, id_to_translation[seg_id])

    doc.save(str(out_path))
