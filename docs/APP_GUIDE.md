# ConfConnect local demo

ConfConnect is a small Python web app inspired by the attached recording. It includes a conference dashboard, an event list, a Paper Sentinel upload/check flow, a marketing-credit screen, notifications, and a local help panel.

This is an independent local recreation of the visible screens. It does not connect to `app.confconnects.com`, use its remote code/assets, or represent an official service.

## What works in the demo

- Add conferences and search the saved list.
- Upload a PDF, DOCX, or ZIP file for local file/package checks.
- View recent paper checks and the remaining Paper Sentinel credits.
- Simulate a marketing-credit top-up; no payment is processed.
- Ask the built-in helper for local tips; questions are not sent to an AI service.
- Store workspace data in `backend/data/store.json`.
- Store login name and email profiles in PostgreSQL.

Paper Sentinel validates basic file structure and the selected publisher. It does **not** check plagiarism, evaluate research quality, or connect to publisher systems.

## Run locally

Use Python 3.10 or later. No third-party Python packages are required.

- Windows PowerShell: `.\run_local.ps1`
- macOS/Linux: `sh run_local.sh`
- Directly: `python backend/app.py`

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Press `Ctrl+C` in the server terminal to stop it.

The development server binds to `127.0.0.1` by default. It is intended for local demos, not internet-facing or production use.

## Run backend tests

```text
python -m unittest discover -s backend -v
```

## Docker

If Docker Compose is installed, run `docker compose up --build` and open [http://127.0.0.1:8000](http://127.0.0.1:8000). The app data directory is mounted so saved records remain available between runs.
