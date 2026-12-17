# IRIS — Personal AI Assistant

IRIS is a Python-first, mobile-friendly personal AI assistant prototype.

## Initial goals
- One responsive web interface for laptop and Android phone.
- Python/FastAPI backend.
- SQLite tasks and notes.
- Optional server-side AI provider configuration.
- Browser speech input/output where supported.
- Later: secure accounts, cloud sync, reminders, GitHub integrations, and permission-controlled device companions.

## Current security boundary
This is an early prototype. It does not have authentication and must not be exposed to the public internet. It does not have unrestricted access to your laptop or phone. Device automation will be added later with explicit permissions and a local companion.

## Run locally (Windows)
1. Install Python 3.11+.
2. Create and activate a virtual environment:
   `py -m venv .venv`
   `.venv\\Scripts\\Activate.ps1`
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and configure an AI provider if desired.
5. Run: `uvicorn iris.main:app --host 127.0.0.1 --port 8000`
6. Open http://127.0.0.1:8000

See the project files for implementation details.
