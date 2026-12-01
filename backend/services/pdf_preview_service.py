"""Interactive LibreOffice 1:1 PDF preview service using Poppler (pdftotext -bbox + pdftoppm).

Allows rendering exact LibreOffice Writer pages as fast, lazy-loaded JPEG images
with an interactive HTML overlay that highlights and auto-scrolls to any active
translation segment in real time via postMessage.
"""

import json
import shutil
import subprocess
from pathlib import Path
from lxml import etree

from backend.services.pdf_converter import _clean_subprocess_env


def poppler_available() -> bool:
    """Return True if both pdftotext and pdftoppm are available on PATH."""
    return bool(shutil.which("pdftotext") and shutil.which("pdftoppm"))


def extract_pdf_pages_bbox(pdf_path: Path) -> list[dict]:
    """Extract per-page dimensions and word bounding boxes from a PDF via pdftotext -bbox."""
    bbox_cache = pdf_path.with_suffix(".bbox.json")
    if bbox_cache.exists() and bbox_cache.stat().st_mtime >= pdf_path.stat().st_mtime:
        try:
            return json.loads(bbox_cache.read_text(encoding="utf-8"))
        except Exception:
            pass

    pdftotext_bin = shutil.which("pdftotext")
    if not pdftotext_bin:
        raise RuntimeError("pdftotext is not installed")

    result = subprocess.run(
        [pdftotext_bin, "-bbox", str(pdf_path), "-"],
        capture_output=True,
        timeout=60,
        env=_clean_subprocess_env(pdftotext_bin),
    )
    if result.returncode != 0:
        raise RuntimeError(f"pdftotext failed: {result.stderr.decode(errors='replace')}")

    root = etree.fromstring(result.stdout)
    pages: list[dict] = []
    for idx, page_el in enumerate(root.iter("{http://www.w3.org/1999/xhtml}page"), start=1):
        w = float(page_el.get("width", "595"))
        h = float(page_el.get("height", "842"))
        words: list[list] = []
        for word_el in page_el.iter("{http://www.w3.org/1999/xhtml}word"):
            txt = word_el.text or ""
            if not txt:
                continue
            words.append([
                txt,
                round(float(word_el.get("xMin", "0")), 2),
                round(float(word_el.get("yMin", "0")), 2),
                round(float(word_el.get("xMax", "0")), 2),
                round(float(word_el.get("yMax", "0")), 2),
            ])
        pages.append({"p": idx, "w": round(w, 2), "h": round(h, 2), "words": words})

    try:
        bbox_cache.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return pages


def render_pdf_page_image(
    pdf_path: Path,
    page_num: int,
    cache_dir: Path,
    version_tag: str = "0",
) -> Path:
    """Render a single PDF page to JPEG on-demand (~60ms) with caching."""
    safe_v = "".join(c for c in str(version_tag) if c.isalnum() or c in "-_") or "0"
    out_jpg = cache_dir / f"{pdf_path.stem}_v{safe_v}_p{page_num}.jpg"
    if out_jpg.exists() and out_jpg.stat().st_mtime >= pdf_path.stat().st_mtime:
        return out_jpg

    pdftoppm_bin = shutil.which("pdftoppm")
    if not pdftoppm_bin:
        raise RuntimeError("pdftoppm is not installed")

    prefix = cache_dir / f"{pdf_path.stem}_v{safe_v}_tmp_{page_num}"
    result = subprocess.run(
        [
            pdftoppm_bin,
            "-jpeg",
            "-r", "135",
            "-f", str(page_num),
            "-l", str(page_num),
            str(pdf_path),
            str(prefix),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env=_clean_subprocess_env(pdftoppm_bin),
    )
    if result.returncode != 0:
        raise RuntimeError(f"pdftoppm failed: {result.stderr}")

    generated = sorted(cache_dir.glob(f"{prefix.name}-*.jpg"))
    if not generated:
        raise RuntimeError(f"Expected rendered page image for page {page_num}")
    generated[0].replace(out_jpg)
    return out_jpg


def render_libreoffice_interactive_html(
    filename: str,
    kind: str,
    pages_bbox: list[dict],
    version_tag: str = "0",
    initial_text: str = "",
    initial_ratio: float = 0.0,
) -> str:
    """Build interactive HTML viewer wrapping 1:1 LibreOffice-rendered PDF pages with bbox highlights."""
    from urllib.parse import quote

    enc_name = quote(filename, safe="")
    enc_kind = quote(kind, safe="")
    enc_v = quote(str(version_tag), safe="")

    page_divs: list[str] = []
    for pg in pages_bbox:
        pnum = pg["p"]
        w = pg["w"]
        h = pg["h"]
        img_url = f"/api/files/{enc_name}/preview-page?kind={enc_kind}&page={pnum}&v={enc_v}"
        page_divs.append(
            f'<div class="lo-page" data-page="{pnum}" style="aspect-ratio: {w} / {h};">'
            f'<img loading="lazy" src="{img_url}" alt="Page {pnum}" />'
            f'<div class="lo-overlay" data-page-overlay="{pnum}"></div>'
            f'<span class="lo-pnum">Hal {pnum}/{len(pages_bbox)}</span>'
            f'</div>'
        )

    pages_json = json.dumps(pages_bbox, ensure_ascii=False)
    init_text_json = json.dumps(initial_text or "", ensure_ascii=False)
    kind_json = json.dumps(kind)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 0.9rem;
    background: #334155;
    font-family: system-ui, -apple-system, sans-serif;
  }}
  .lo-pages {{
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
  }}
  .lo-page {{
    position: relative;
    width: 100%;
    max-width: 820px;
    background: #ffffff;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.35);
    border-radius: 2px;
    overflow: hidden;
    cursor: pointer;
  }}
  .lo-page img {{
    width: 100%;
    height: 100%;
    display: block;
    user-select: none;
  }}
  .lo-overlay {{
    position: absolute;
    inset: 0;
    pointer-events: none;
  }}
  .lo-hl {{
    position: absolute;
    background: rgba(219, 234, 254, 0.55);
    mix-blend-mode: multiply;
    border: 1.5px solid rgba(37, 99, 235, 0.45);
    border-left: 4px solid #2563eb;
    border-radius: 3px;
    scroll-margin-top: 35vh;
  }}
  .lo-pnum {{
    position: absolute;
    bottom: 6px;
    right: 8px;
    font-size: 10px;
    color: #64748b;
    background: rgba(255, 255, 255, 0.85);
    padding: 1px 5px;
    border-radius: 3px;
    pointer-events: none;
  }}
</style>
</head>
<body>
  <div class="lo-pages">
    {"".join(page_divs)}
  </div>
  <script>
    var KIND = {kind_json};
    var ENC_NAME = {json.dumps(enc_name)};
    var ENC_KIND = {json.dumps(enc_kind)};
    var PAGES = {pages_json};
    var ALL_TOKS = [];
    var TOKEN_RE = /[\\p{{L}}\\p{{N}}]+/gu;
    var CURRENT_TXT = {init_text_json};
    var CURRENT_RATIO = {initial_ratio};
    var SYNC_ABORT = null;

    function buildTokenIndex() {{
      ALL_TOKS = [];
      PAGES.forEach(function(pg) {{
        var w = pg.w || 595;
        var h = pg.h || 842;
        pg.words.forEach(function(wd) {{
          var parts = (wd[0] || '').toLowerCase().match(TOKEN_RE);
          if (!parts) return;
          parts.forEach(function(tok) {{
            ALL_TOKS.push({{
              p: pg.p,
              x0: (wd[1] / w) * 100,
              y0: (wd[2] / h) * 100,
              x1: (wd[3] / w) * 100,
              y1: (wd[4] / h) * 100,
              tok: tok
            }});
          }});
        }});
      }});
    }}
    buildTokenIndex();

    function findBestMatch(targetToks, ratio) {{
      if (!targetToks.length || !ALL_TOKS.length) return null;
      var n = ALL_TOKS.length;
      var expectedIdx = Math.round((ratio || 0) * n);

      function scanSeq(seq) {{
        var m = seq.length;
        if (!m || m > n) return [];
        var hits = [];
        for (var i = 0; i <= n - m; i++) {{
          if (ALL_TOKS[i].tok !== seq[0]) continue;
          var ok = true;
          for (var j = 1; j < m; j++) {{
            if (ALL_TOKS[i + j].tok !== seq[j]) {{ ok = false; break; }}
          }}
          if (ok) hits.push(i);
        }}
        return hits;
      }}

      var hits = scanSeq(targetToks);
      var matchLen = targetToks.length;

      // Fallback: match leading prefix if PDF wrapped/hyphenated a word mid-paragraph
      if (!hits.length && targetToks.length > 4) {{
        var prefixLen = Math.min(5, targetToks.length);
        hits = scanSeq(targetToks.slice(0, prefixLen));
        matchLen = targetToks.length;
      }}
      if (!hits.length && targetToks.length > 2) {{
        hits = scanSeq(targetToks.slice(0, 2));
        matchLen = targetToks.length;
      }}
      if (!hits.length) return null;

      var bestStart = hits[0];
      var bestDist = Math.abs(bestStart - expectedIdx);
      for (var k = 1; k < hits.length; k++) {{
        var d = Math.abs(hits[k] - expectedIdx);
        if (d < bestDist) {{
          bestDist = d;
          bestStart = hits[k];
        }}
      }}
      var endIdx = Math.min(n, bestStart + matchLen);
      return ALL_TOKS.slice(bestStart, endIdx);
    }}

    function clearHighlights() {{
      document.querySelectorAll('.lo-overlay').forEach(function(ov) {{
        ov.innerHTML = '';
      }});
    }}

    function highlightText(text, ratio, smooth) {{
      clearHighlights();
      if (!text) return;
      var toks = text.toLowerCase().match(TOKEN_RE);
      if (!toks || !toks.length) return;

      var matched = findBestMatch(toks, ratio);
      if (!matched || !matched.length) return;

      // Merge matched tokens into one clean outer bounding box per page
      var pageBoxes = [];
      matched.forEach(function(item) {{
        var last = pageBoxes[pageBoxes.length - 1];
        if (last && last.p === item.p) {{
          last.x0 = Math.min(last.x0, item.x0);
          last.y0 = Math.min(last.y0, item.y0);
          last.x1 = Math.max(last.x1, item.x1);
          last.y1 = Math.max(last.y1, item.y1);
        }} else {{
          pageBoxes.push({{ p: item.p, x0: item.x0, y0: item.y0, x1: item.x1, y1: item.y1 }});
        }}
      }});

      var firstHl = null;
      var targetPageNum = pageBoxes[0] ? pageBoxes[0].p : null;
      if (targetPageNum) {{
        var pageEl = document.querySelector('.lo-page[data-page="' + targetPageNum + '"]');
        var imgEl = pageEl ? pageEl.querySelector('img') : null;
        if (imgEl && imgEl.getAttribute('loading') === 'lazy') {{
          imgEl.setAttribute('loading', 'eager');
        }}
      }}

      pageBoxes.forEach(function(b) {{
        var ov = document.querySelector('.lo-overlay[data-page-overlay="' + b.p + '"]');
        if (!ov) return;
        var hl = document.createElement('div');
        hl.className = 'lo-hl';
        var padX = 0.7;
        var padY = 0.35;
        hl.style.left = Math.max(0, b.x0 - padX) + '%';
        hl.style.top = Math.max(0, b.y0 - padY) + '%';
        hl.style.width = Math.min(100, (b.x1 - b.x0) + padX * 2) + '%';
        hl.style.height = Math.min(100, (b.y1 - b.y0) + padY * 2) + '%';
        ov.appendChild(hl);
        if (!firstHl) firstHl = hl;
      }});

      if (firstHl) {{
        firstHl.scrollIntoView({{ behavior: smooth ? 'smooth' : 'auto', block: 'center' }});
      }}
    }}

    function refreshLibreOfficePages(version) {{
      if (SYNC_ABORT) {{
        try {{ SYNC_ABORT.abort(); }} catch (e) {{}}
      }}
      SYNC_ABORT = new AbortController();
      var v = encodeURIComponent(version || Date.now());
      var dataUrl = '/api/files/' + ENC_NAME + '/preview-data?kind=' + ENC_KIND + '&v=' + v;
      fetch(dataUrl, {{ signal: SYNC_ABORT.signal }})
        .then(function(r) {{
          if (!r.ok) throw new Error('preview-data ' + r.status);
          return r.json();
        }})
        .then(function(data) {{
          if (!data || !data.pages) return;
          PAGES = data.pages;
          buildTokenIndex();

          var container = document.querySelector('.lo-pages');
          var existing = container ? Array.prototype.slice.call(container.querySelectorAll('.lo-page')) : [];
          if (existing.length === PAGES.length) {{
            PAGES.forEach(function(pg, idx) {{
              var pageDiv = existing[idx];
              var img = pageDiv.querySelector('img');
              if (!img) return;
              var newUrl = '/api/files/' + ENC_NAME + '/preview-page?kind=' + ENC_KIND + '&page=' + pg.p + '&v=' + v;
              var rect = pageDiv.getBoundingClientRect();
              var isNearViewport = rect.top < window.innerHeight * 2 && rect.bottom > -window.innerHeight;
              if ((img.complete && img.naturalWidth > 0) || isNearViewport) {{
                var pre = new Image();
                pre.onload = function() {{ img.src = newUrl; }};
                pre.src = newUrl;
              }} else {{
                img.src = newUrl;
              }}
            }});
          }} else if (container) {{
            var prevY = window.scrollY;
            var html = PAGES.map(function(pg) {{
              var newUrl = '/api/files/' + ENC_NAME + '/preview-page?kind=' + ENC_KIND + '&page=' + pg.p + '&v=' + v;
              return '<div class="lo-page" data-page="' + pg.p + '" style="aspect-ratio: ' + pg.w + ' / ' + pg.h + ';">'
                + '<img loading="lazy" src="' + newUrl + '" alt="Page ' + pg.p + '" />'
                + '<div class="lo-overlay" data-page-overlay="' + pg.p + '"></div>'
                + '<span class="lo-pnum">Hal ' + pg.p + '/' + PAGES.length + '</span>'
                + '</div>';
            }}).join('');
            container.innerHTML = html;
            window.scrollTo(0, prevY);
          }}

          if (CURRENT_TXT) {{
            highlightText(CURRENT_TXT, CURRENT_RATIO, false);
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
        var txt = KIND === 'source'
          ? event.data.source
          : (event.data.translation || event.data.source);
        CURRENT_TXT = txt;
        CURRENT_RATIO = event.data.ratio || 0;
        highlightText(CURRENT_TXT, CURRENT_RATIO, true);
      }} else if (event.data.type === 'refreshContent') {{
        refreshLibreOfficePages(event.data.version);
      }}
    }});

    document.addEventListener('click', function(e) {{
      var pageEl = e.target.closest('.lo-page');
      if (!pageEl) return;
      var pageNum = parseInt(pageEl.getAttribute('data-page') || '0', 10);
      if (!pageNum) return;
      var rect = pageEl.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var xPct = ((e.clientX - rect.left) / rect.width) * 100;
      var yPct = ((e.clientY - rect.top) / rect.height) * 100;

      // Find tokens on clicked page
      var pageToks = [];
      for (var i = 0; i < ALL_TOKS.length; i++) {{
        if (ALL_TOKS[i].p === pageNum) pageToks.push({{ idx: i, t: ALL_TOKS[i] }});
      }}
      if (!pageToks.length) return;

      // Pick token containing click point, or closest on same line, or overall closest
      var best = null;
      var bestScore = Infinity;
      pageToks.forEach(function(item) {{
        var t = item.t;
        var yMid = (t.y0 + t.y1) / 2;
        var xMid = (t.x0 + t.x1) / 2;
        var inBox = xPct >= t.x0 - 0.5 && xPct <= t.x1 + 0.5 && yPct >= t.y0 - 0.5 && yPct <= t.y1 + 0.5;
        if (inBox) {{
          best = item;
          bestScore = 0;
          return;
        }}
        var dy = Math.abs(yMid - yPct);
        var dx = Math.abs(xMid - xPct);
        var score = dy * 10 + dx * 0.3;
        if (score < bestScore) {{
          bestScore = score;
          best = item;
        }}
      }});
      if (!best) return;

      var anchorY = (best.t.y0 + best.t.y1) / 2;
      var sameLine = pageToks.filter(function(item) {{
        return Math.abs(((item.t.y0 + item.t.y1) / 2) - anchorY) < 1.1;
      }});
      var posInLine = sameLine.findIndex(function(item) {{ return item.idx === best.idx; }});
      if (posInLine < 0) posInLine = 0;

      // Walk left and right on the same visual line, stopping at column/leader gaps (> 3.5% width)
      var left = posInLine;
      while (left > 0) {{
        var gapL = sameLine[left].t.x0 - sameLine[left - 1].t.x1;
        if (gapL > 3.5) break;
        left--;
      }}
      var right = posInLine;
      while (right < sameLine.length - 1) {{
        var gapR = sameLine[right + 1].t.x0 - sameLine[right].t.x1;
        if (gapR > 3.5) break;
        right++;
      }}

      var phraseWords = sameLine.slice(left, right + 1).map(function(item) {{ return item.t.tok; }});
      var lineWords = sameLine.map(function(item) {{ return item.t.tok; }});

      window.parent.postMessage({{
        type: 'selectSegmentByText',
        kind: KIND,
        phraseText: phraseWords.join(' '),
        lineText: lineWords.join(' '),
        clickedWord: best.t.tok,
        ratio: best.idx / Math.max(1, ALL_TOKS.length)
      }}, '*');
    }});

    window.addEventListener('DOMContentLoaded', function() {{
      var initTxt = {init_text_json};
      if (initTxt) highlightText(initTxt, {initial_ratio}, false);
    }});
  </script>
</body>
</html>"""
