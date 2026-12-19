# IRIS — Personal AI Assistant

IRIS is a Python-first, mobile-friendly personal AI assistant prototype.

## Initial goals
- One responsive web interface for laptop and Android phone.
- Python/FastAPI backend.
- SQLite tasks and notes.
- Optional server-side AI provider configuration.
- Browser speech input/output where supported.
- Permission-controlled local integrations, including the Earth-616 OS globe dashboard.

## Earth-616 OS globe bridge

IRIS starts a local WebSocket server alongside the FastAPI app:

- WebSocket URL: `ws://localhost:8765`
- Bind address: loopback only (not exposed to your LAN or the public internet).
- The dashboard should connect using `new WebSocket("ws://localhost:8765")`.
- IRIS sends plain JSON messages (no envelope) for the supported commands:
  - `{"action":"fly_to","lat":19.076,"lon":72.8777,"label":"Mumbai"}`
  - `{"action":"set_theme","theme":"spiderman"}`
  - `{"action":"toggle_layer","layer":"flights","visible":true}`

The AI provider configured in `.env` must support OpenAI-compatible chat completions with function/tool calling. IRIS validates each tool's arguments before broadcasting. If no dashboard browser is connected, the tool reports zero connected browsers instead of claiming that the globe moved.

The dashboard itself must implement the corresponding message listener and apply the requested map/HUD changes. This repository only provides the IRIS-side bridge; it does not modify the separate Earth-616 dashboard.

## Security boundary

This is an early local prototype. It does not have authentication and must not be exposed to the public internet. The globe WebSocket binds to `localhost` (loopback) by default. Do not change this to `0.0.0.0` without adding authentication and an explicit network security design. Device automation remains permission-controlled and is not unrestricted.

## Run locally (Windows)

1. Install Python 3.11+.
2. Create and activate a virtual environment:
   `py -m venv .venv`
   `.venv\\Scripts\\Activate.ps1`
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and configure an AI provider if desired.
5. Run: `uvicorn iris.main:app --host 127.0.0.1 --port 8000`
6. Open http://127.0.0.1:8000

The WebSocket server starts automatically with the FastAPI application. See the project files for implementation details.
