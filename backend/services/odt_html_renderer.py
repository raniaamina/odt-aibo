"""Native Python ODT-to-HTML renderer using lxml.

Renders an ODT file (content.xml, styles.xml, and embedded Pictures/)
directly to clean, styled HTML without requiring LibreOffice subprocesses.
"""

import base64
import html
import json
import mimetypes
import zipfile
from pathlib import Path
from lxml import etree

from backend.services.odt_parser import (
    NS,
    _FIELD_TAGS,
    _collect_text,
    _has_ancestor,
    _iter_paragraphs,
)

_NS_XLINK = "http://www.w3.org/1999/xlink"

_TEXT_P = f"{{{NS['text']}}}p"
_TEXT_H = f"{{{NS['text']}}}h"
_TEXT_SPAN = f"{{{NS['text']}}}span"
_TEXT_A = f"{{{NS['text']}}}a"
_TEXT_LINE_BREAK = f"{{{NS['text']}}}line-break"
_TEXT_TAB = f"{{{NS['text']}}}tab"
_TEXT_S = f"{{{NS['text']}}}s"
_TEXT_LIST = f"{{{NS['text']}}}list"
_TEXT_LIST_ITEM = f"{{{NS['text']}}}list-item"
_TEXT_NOTE = f"{{{NS['text']}}}note"
_TEXT_NOTEBODY = f"{{{NS['text']}}}note-body"

_TABLE_TABLE = f"{{{NS['table']}}}table"
_TABLE_ROW = f"{{{NS['table']}}}table-row"
_TABLE_CELL = f"{{{NS['table']}}}table-cell"

_DRAW_FRAME = f"{{{NS['draw']}}}frame"
_DRAW_IMAGE = f"{{{NS['draw']}}}image"
_DRAW_TEXT_BOX = f"{{{NS['draw']}}}text-box"

_STYLE_STYLE = f"{{{NS['style']}}}style"
_STYLE_TEXT_PROPS = f"{{{NS['style']}}}text-properties"
_STYLE_PARA_PROPS = f"{{{NS['style']}}}paragraph-properties"


def _extract_style_defs(xml_bytes: bytes | None) -> dict[str, dict]:
    """Extract style definitions {name: {parent, props}} from content.xml or styles.xml."""
    if not xml_bytes:
        return {}
    root = etree.fromstring(xml_bytes)
    defs: dict[str, dict] = {}

    for st in root.iter(_STYLE_STYLE):
        name = st.get(f"{{{NS['style']}}}name")
        if not name:
            continue
        parent = st.get(f"{{{NS['style']}}}parent-style-name")
        props: dict[str, str] = {}

        tp = st.find(_STYLE_TEXT_PROPS)
        if tp is not None:
            fw = tp.get(f"{{{NS['fo']}}}font-weight")
            if fw:
                props["font-weight"] = fw
            fs = tp.get(f"{{{NS['fo']}}}font-style")
            if fs:
                props["font-style"] = fs
            col = tp.get(f"{{{NS['fo']}}}color")
            if col:
                props["color"] = col
            bg = tp.get(f"{{{NS['fo']}}}background-color")
            if bg and bg != "transparent":
                props["background-color"] = bg
            ul = tp.get(f"{{{NS['style']}}}text-underline-style")
            if ul and ul != "none":
                props["text-decoration"] = "underline"
            lt = tp.get(f"{{{NS['style']}}}text-line-through-style")
            if lt and lt != "none":
                props["text-decoration"] = (
                    props.get("text-decoration", "") + " line-through"
                ).strip()
            fsize = tp.get(f"{{{NS['fo']}}}font-size")
            if fsize and not fsize.endswith("%"):
                props["font-size"] = fsize

        pp = st.find(_STYLE_PARA_PROPS)
        if pp is not None:
            align = pp.get(f"{{{NS['fo']}}}text-align")
            if align:
                align_map = {"start": "left", "end": "right"}
                props["text-align"] = align_map.get(align, align)
            pbg = pp.get(f"{{{NS['fo']}}}background-color")
            if pbg and pbg != "transparent":
                props["background-color"] = pbg

        defs[name] = {"parent": parent, "props": props}
    return defs


def _resolve_style_css(style_name: str | None, defs: dict[str, dict]) -> str:
    """Resolve inherited CSS inline string for an ODT style name."""
    if not style_name or style_name not in defs:
        return ""
    chain: list[dict[str, str]] = []
    cur: str | None = style_name
    seen: set[str] = set()
    while cur and cur in defs and cur not in seen and len(seen) < 10:
        seen.add(cur)
        chain.append(defs[cur]["props"])
        cur = defs[cur]["parent"]

    merged: dict[str, str] = {}
    for props in reversed(chain):
        merged.update(props)
    return "; ".join(f"{k}: {v}" for k, v in merged.items())


def _load_embedded_images(z: zipfile.ZipFile) -> dict[str, str]:
    """Load embedded images from the ODT zip as data URIs."""
    images: dict[str, str] = {}
    for info in z.infolist():
        if info.filename.startswith("Pictures/") and not info.is_dir():
            mime, _ = mimetypes.guess_type(info.filename)
            if not mime:
                mime = "image/png"
            data = z.read(info.filename)
            b64 = base64.b64encode(data).decode("ascii")
            images[info.filename] = f"data:{mime};base64,{b64}"
    return images


def render_odt_to_html(
    odt_path: Path,
    active_seg_id: str | None = None,
    include_footnotes: bool = False,
    include_captions: bool = False,
) -> str:
    """Render an ODT file directly to a standalone HTML document string."""
    with zipfile.ZipFile(odt_path, "r") as z:
        content_bytes = z.read("content.xml")
        styles_bytes = z.read("styles.xml") if "styles.xml" in z.namelist() else None
        images = _load_embedded_images(z)

    defs = _extract_style_defs(styles_bytes)
    defs.update(_extract_style_defs(content_bytes))

    root = etree.fromstring(content_bytes)
    office_body = root.find(f"{{{NS['office']}}}body")
    body = office_body.find(f"{{{NS['office']}}}text") if office_body is not None else None
    if body is None:
        body = office_body if office_body is not None else root

    # Map paragraph/heading elements to the exact segment IDs (p_0, p_1, ...) used by extract_segments
    elem_to_seg_id: dict = {}
    _FOOTNOTE_TAGS = {_TEXT_NOTE, _TEXT_NOTEBODY}
    _CAPTION_TAGS = {_DRAW_FRAME}
    seg_idx = 0
    for p_elem in _iter_paragraphs(body):
        if not _collect_text(p_elem).strip():
            continue
        if _has_ancestor(p_elem, root, _FOOTNOTE_TAGS) and not include_footnotes:
            continue
        if _has_ancestor(p_elem, root, _CAPTION_TAGS) and not include_captions:
            continue
        elem_to_seg_id[p_elem] = f"p_{seg_idx}"
        seg_idx += 1

    def _seg_attrs(elem) -> str:
        sid = elem_to_seg_id.get(elem)
        if not sid:
            return ""
        cls = ' class="odt-active-seg"' if sid == active_seg_id else ""
        return f' id="seg-{sid}" data-seg-id="{sid}"{cls}'

    def _style_attr(elem) -> str:
        sname = elem.get(f"{{{NS['text']}}}style-name") or elem.get(f"{{{NS['table']}}}style-name")
        css = _resolve_style_css(sname, defs)
        return f' style="{html.escape(css, quote=True)}"' if css else ""

    def _render_inline(elem) -> str:
        out: list[str] = []
        if elem.text:
            out.append(html.escape(elem.text))
        for child in elem:
            tag = child.tag
            if tag == _TEXT_LINE_BREAK:
                out.append("<br/>")
            elif tag == _TEXT_TAB:
                out.append('<span class="odt-tab">&emsp;</span>')
            elif tag == _TEXT_S:
                count = int(child.get(f"{{{NS['text']}}}c", 1))
                out.append("&nbsp;" * count)
            elif tag == _TEXT_SPAN:
                st = _style_attr(child)
                inner = _render_inline(child)
                out.append(f"<span{st}>{inner}</span>")
            elif tag == _TEXT_A:
                href = html.escape(child.get(f"{{{_NS_XLINK}}}href", "#"), quote=True)
                inner = _render_inline(child)
                out.append(f'<a href="{href}" target="_blank" rel="noopener">{inner}</a>')
            elif tag in _FIELD_TAGS:
                inner = _render_inline(child)
                out.append(f'<span class="odt-field" title="Field: {html.escape(tag.split("}")[-1])}">{inner}</span>')
            elif tag == _DRAW_FRAME:
                out.append(_render_frame(child))
            elif tag == _TEXT_NOTE:
                nb = child.find(_TEXT_NOTEBODY)
                note_html = "".join(_render_block(c) for c in nb) if nb is not None else ""
                out.append(f'<sup class="odt-note-ref" title="Footnote">[*]</sup>')
                if note_html:
                    out.append(f'<span class="odt-footnote-inline">{note_html}</span>')
            else:
                out.append(_render_inline(child))

            if child.tail:
                out.append(html.escape(child.tail))
        return "".join(out)

    def _render_frame(frame) -> str:
        parts: list[str] = []
        for img in frame.findall(_DRAW_IMAGE):
            href = img.get(f"{{{_NS_XLINK}}}href", "")
            src = images.get(href)
            if src:
                parts.append(f'<img src="{src}" alt="{html.escape(href, quote=True)}" />')
        for tb in frame.findall(_DRAW_TEXT_BOX):
            inner = "".join(_render_block(c) for c in tb)
            if inner:
                parts.append(f'<div class="odt-textbox">{inner}</div>')
        return "".join(parts)

    def _render_block(elem) -> str:
        tag = elem.tag
        if tag == _TEXT_H:
            try:
                level = max(1, min(6, int(elem.get(f"{{{NS['text']}}}outline-level", 1))))
            except ValueError:
                level = 1
            st = _style_attr(elem)
            sa = _seg_attrs(elem)
            inner = _render_inline(elem)
            return f"<h{level}{sa}{st}>{inner or '&nbsp;'}</h{level}>"
        if tag == _TEXT_P:
            st = _style_attr(elem)
            sa = _seg_attrs(elem)
            inner = _render_inline(elem)
            return f"<p{sa}{st}>{inner or '&nbsp;'}</p>"
        if tag == _TEXT_LIST:
            items = []
            for li in elem.findall(_TEXT_LIST_ITEM):
                li_inner = "".join(_render_block(c) for c in li)
                items.append(f"<li>{li_inner}</li>")
            return f"<ul>{''.join(items)}</ul>"
        if tag == _TABLE_TABLE:
            rows_html = []
            for row in elem.findall(_TABLE_ROW):
                cells_html = []
                for cell in row.findall(_TABLE_CELL):
                    cs = cell.get(f"{{{NS['table']}}}number-columns-spanned")
                    rs = cell.get(f"{{{NS['table']}}}number-rows-spanned")
                    attrs = ""
                    if cs and cs != "1":
                        attrs += f' colspan="{html.escape(cs, quote=True)}"'
                    if rs and rs != "1":
                        attrs += f' rowspan="{html.escape(rs, quote=True)}"'
                    cell_inner = "".join(_render_block(c) for c in cell)
                    cells_html.append(f"<td{attrs}>{cell_inner}</td>")
                rows_html.append(f"<tr>{''.join(cells_html)}</tr>")
            return f'<table class="odt-table"><tbody>{"".join(rows_html)}</tbody></table>'
        if tag == _DRAW_FRAME:
            return _render_frame(elem)
        return "".join(_render_block(c) for c in elem)

    body_html = "\n".join(_render_block(child) for child in body)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 1rem;
    background: #e2e8f0;
    font-family: "Liberation Sans", "Noto Sans", system-ui, -apple-system, sans-serif;
    font-size: 14px;
    line-height: 1.55;
    color: #0f172a;
  }}
  .odt-page {{
    max-width: 780px;
    margin: 0 auto;
    background: #ffffff;
    padding: 2.2rem 2.6rem;
    border-radius: 4px;
    box-shadow: 0 1px 6px rgba(15, 23, 42, 0.12);
    overflow-wrap: break-word;
  }}
  h1, h2, h3, h4, h5, h6 {{
    margin: 1.1em 0 0.45em;
    line-height: 1.3;
    color: #0f172a;
  }}
  h1 {{ font-size: 1.65rem; border-bottom: 1px solid #e2e8f0; padding-bottom: .25em; }}
  h2 {{ font-size: 1.35rem; }}
  h3 {{ font-size: 1.15rem; }}
  p {{ margin: 0.45em 0; }}
  ul, ol {{ margin: 0.45em 0; padding-left: 1.5rem; }}
  li > p {{ margin: 0.2em 0; }}
  a {{ color: #2563eb; text-decoration: underline; }}
  img {{ max-width: 100%; height: auto; display: block; margin: 0.6rem 0; border-radius: 2px; }}
  .odt-field {{
    background: #e2e8f0;
    color: #0f172a;
    padding: 0 3px;
    border-radius: 2px;
    border-bottom: 1px dotted #64748b;
  }}
  .odt-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 0.85rem 0;
    font-size: 13px;
  }}
  .odt-table td {{
    border: 1px solid #cbd5e1;
    padding: 0.4rem 0.6rem;
    vertical-align: top;
  }}
  .odt-textbox {{
    border: 1px dashed #cbd5e1;
    padding: 0.4rem 0.6rem;
    margin: 0.4rem 0;
    background: #f8fafc;
    font-size: 0.92em;
  }}
  .odt-footnote-inline {{
    display: inline-block;
    font-size: 0.82em;
    color: #475569;
    background: #f1f5f9;
    padding: 0 4px;
    border-radius: 3px;
    margin: 0 2px;
  }}
  [data-seg-id] {{
    cursor: pointer;
    transition: background 0.12s;
  }}
  [data-seg-id]:hover {{
    background: #f1f5f9;
  }}
  .odt-active-seg {{
    background: #dbeafe !important;
    outline: 2px solid #3b82f6;
    outline-offset: 3px;
    border-radius: 3px;
    scroll-margin-top: 35vh;
  }}
</style>
</head>
<body>
  <div class="odt-page">
    {body_html}
  </div>
  <script>
    var CURRENT_SEG_ID = {json.dumps(active_seg_id)};
    var SYNC_ABORT = null;

    function highlightSegment(segId, smooth) {{
      CURRENT_SEG_ID = segId;
      document.querySelectorAll('.odt-active-seg').forEach(function(el) {{
        el.classList.remove('odt-active-seg');
      }});
      if (!segId) return;
      var target = document.querySelector('[data-seg-id="' + segId + '"]');
      if (target) {{
        target.classList.add('odt-active-seg');
        target.scrollIntoView({{ behavior: smooth ? 'smooth' : 'auto', block: 'center' }});
      }}
    }}

    function refreshHtmlContent(version) {{
      if (SYNC_ABORT) {{
        try {{ SYNC_ABORT.abort(); }} catch (e) {{}}
      }}
      SYNC_ABORT = new AbortController();
      var sep = window.location.search ? '&' : '?';
      var baseSearch = window.location.search.replace(/([?&])v=[^&]*/g, '').replace(/^&/, '?');
      if (!baseSearch) baseSearch = '?kind=translated&engine=html';
      var url = window.location.pathname + baseSearch + '&v=' + encodeURIComponent(version || Date.now());
      fetch(url, {{ signal: SYNC_ABORT.signal }})
        .then(function(r) {{ return r.text(); }})
        .then(function(htmlStr) {{
          var doc = new DOMParser().parseFromString(htmlStr, 'text/html');
          var newPage = doc.querySelector('.odt-page');
          var curPage = document.querySelector('.odt-page');
          if (newPage && curPage) {{
            var prevScroll = window.scrollY;
            curPage.innerHTML = newPage.innerHTML;
            if (CURRENT_SEG_ID) {{
              var target = document.querySelector('[data-seg-id="' + CURRENT_SEG_ID + '"]');
              if (target) target.classList.add('odt-active-seg');
            }}
            window.scrollTo(0, prevScroll);
          }}
          window.parent.postMessage({{ type: 'previewSyncStatus', syncing: false }}, '*');
        }})
        .catch(function(err) {{
          if (err && err.name === 'AbortError') return;
          window.parent.postMessage({{ type: 'previewSyncStatus', syncing: false }}, '*');
        }});
    }}

    window.addEventListener('message', function(event) {{
      if (!event.data) return;
      if (event.data.type === 'highlightSegment') {{
        highlightSegment(event.data.segId, true);
      }} else if (event.data.type === 'refreshContent') {{
        refreshHtmlContent(event.data.version);
      }}
    }});
    document.addEventListener('click', function(e) {{
      var el = e.target.closest('[data-seg-id]');
      if (!el) return;
      var anchor = e.target.closest('a');
      if (anchor) {{
        var href = anchor.getAttribute('href') || '';
        if (href.startsWith('#')) e.preventDefault();
      }}
      window.parent.postMessage({{
        type: 'selectSegment',
        segId: el.getAttribute('data-seg-id')
      }}, '*');
    }});
    window.addEventListener('DOMContentLoaded', function() {{
      if (CURRENT_SEG_ID) highlightSegment(CURRENT_SEG_ID, false);
    }});
  </script>
</body>
</html>"""
