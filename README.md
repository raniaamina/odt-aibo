# odt-aibo

Web application for translating ODT file content via AI while preserving all styling and formatting.

## Prerequisites
- Python 3.11+
- Node.js 20+
- LibreOffice (optional — only needed for PDF export)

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

Open http://localhost:5173

## Build Single Binary

Build a standalone executable containing backend, frontend, and Python runtime:

```bash
./build_binary.sh
```

The resulting executable will be created at `./dist/odt-aibo`.

To run the standalone binary:
```bash
./dist/odt-aibo
```
Options:
- `--host`: Host to bind (default: `127.0.0.1`)
- `--port`: Port to bind (default: `5173`)
- `--no-browser`: Do not automatically open the web browser


## Configuration

Data is stored under `~/.odt-aibo/`:
- `uploads/` — uploaded and translated ODT files
- `sessions/` — per-file translation progress
- `glossary/` — translation glossaries
- `rules/` — custom translation rules
- `settings.json` — provider config and defaults

## Translation Modes

- **Live**: translate and approve segments one at a time
- **Complete Document**: translate the entire document in batches with a split-diff review view
