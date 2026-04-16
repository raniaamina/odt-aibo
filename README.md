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

## Run

```bash
./start.sh
```

Open http://localhost:5173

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
