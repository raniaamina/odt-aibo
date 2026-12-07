# odt-aibo

**ODT-AIBO: Your ODT Translation Partner** — a local web GUI tool for translating OpenDocument Text (`.odt`) files with AI while preserving all styling, inline formatting, cross-reference fields, tables, Table of Contents tabs, and page numbers.

## Features

- **Live Translation & Live Review** — stream translations segment by segment, inspect/edit without triggering LLM calls in **Review mode** (`?review=true`), mark uncertain segments with **FuzzyHighlight** (`#ffff00` native ODT span styling), and sync via clickable side-by-side **ODT Preview** (`Native HTML` or `LibreOffice 1:1`) with seamless in-place updates
- **Complete Document** — translate the entire document in parallel worker batches (`1–16` concurrent requests) with automatic retry pass, Pause/Resume/Stop controls, checkpoint persistence, inline editing, Find & Replace (`Ctrl+F` / `Ctrl+H`, Match Case), and ODT export
- **Marathon Mode** — queue multiple `.odt` files from Home and translate them sequentially end-to-end
- **File Management** — multi-file drag-and-drop upload, natural alphanumeric sorting (`A → Z` / `Z → A`), per-file progress bars, direct `.odt` / `.pdf` download, and **Bulk Download** as a `.zip`
- **Layout-Preserving ODT Engine** — two-phase anchor alignment keeps `<text:line-break/>`, `<text:tab/>` (including TOC page-number alignment), `<text:sequence-ref>`, inline `<text:span>` styling, links, optional headers/footers, footnotes, and image captions intact
- **Glossary & Rules** — global and per-project term pairs and Markdown instruction rules injected into every prompt
- **Multi-Provider Support** — LM Studio and Ollama with auto model detection; OpenAI, Anthropic, OpenRouter, Google AI, and custom OpenAI-compatible endpoints with live health checks, latency response tests, persisted metrics, and a searchable model picker
- **Language, Tone & Preview Preferences** — configurable source/target languages (with presets and per-view overrides), formal/casual tone, and selectable preview engine (`html` or `libreoffice`)

## Prerequisites

- Python 3.11+
- Node.js 20+
- LibreOffice + Poppler (`pdftotext`, `pdftoppm`) *(optional — needed for PDF export and LibreOffice 1:1 interactive preview)*

## Setup

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cd frontend && npm install && cd ..
```

## Run (Development)

```bash
./start.sh
```

Open **http://localhost:5173** in your browser.

Or start backend and frontend separately:

```bash
# Backend
venv/bin/uvicorn backend.main:app --reload --port 8000

# Frontend (in another terminal)
cd frontend && npm run dev
```

## Run Standalone / Build Single Binary

You can run the unified app server directly (serving both API and built frontend):

```bash
cd frontend && npm run build && cd ..
venv/bin/python entrypoint.py
```

Or package everything (backend, frontend, and Python runtime) into a single standalone executable using PyInstaller:

```bash
cd frontend && npm run build && cd ..
venv/bin/pyinstaller --clean --noconfirm --onefile --name odt-aibo \
  --add-data "frontend/dist:frontend/dist" \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols \
  --hidden-import uvicorn.protocols.http \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  --hidden-import uvicorn.lifespan.off \
  entrypoint.py
```

The resulting executable is created at `./dist/odt-aibo`. To run it:

```bash
./dist/odt-aibo
```

Options & environment variables:
- `--host` / `ODT_AIBO_HOST`: Host to bind (default: `127.0.0.1`; use `0.0.0.0` for LAN)
- `--port` / `ODT_AIBO_PORT`: Port to bind (default: `5173`, falls back to a random free port if busy)
- `--strict-port`: Fail instead of picking another port when `--port` is busy
- `--no-browser`: Do not automatically open the web browser
- `ODT_AIBO_DATA_DIR`: Override the default data directory (`~/.odt-aibo/`)

## Data Storage

Data is stored locally under `~/.odt-aibo/`:

```
~/.odt-aibo/
├── settings.json      # Provider configs, test latency, active provider, defaults
├── glossary/          # Global & per-project translation glossaries
├── rules/             # Custom Markdown translation rules
├── sessions/          # Resumable per-file translation progress
└── uploads/           # Uploaded ODT files and *-translated.odt outputs
```

## Providers

| Provider | Type | Model Selection |
|----------|------|----------------|
| LM Studio | Local | Auto-detected |
| Ollama | Local | Auto-detected |
| OpenAI | Cloud | Live / Searchable |
| Anthropic | Cloud | Live / Searchable |
| OpenRouter | Cloud | Live / Searchable |
| Google AI | Cloud | Live / Searchable |
| Custom | OpenAI-compatible | Live / Custom |


## Disclaimer 
We don't guarantee anything about this tool/extension, so please use it at your own risk. We can't provide 24/7 support if you encounter issues when using this project.

If you find this tool helpful, feel free to support development: [Support Dev on Saweria](https://saweria.co/raniaamina) :")

## License

This project is licensed under the GNU General Public License v3.0 — see the [LICENSE](LICENSE) file for details.

