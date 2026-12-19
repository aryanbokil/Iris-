from contextlib import asynccontextmanager
from pathlib import Path
import json

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, ValidationError
from typing import Literal

from .config import AI_API_KEY, AI_BASE_URL, AI_MODEL, GLOBE_WS_HOST, GLOBE_WS_PORT
from .database import connect, init_db
from .globe import broadcast_globe_action, start_globe_server

GLOBE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "fly_to",
            "description": "Fly the Earth-616 globe to a geographic location.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lat": {"type": "number", "minimum": -90, "maximum": 90},
                    "lon": {"type": "number", "minimum": -180, "maximum": 180},
                    "label": {"type": "string", "minLength": 1, "maxLength": 100},
                },
                "required": ["lat", "lon", "label"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_theme",
            "description": "Change the Earth-616 dashboard theme.",
            "parameters": {
                "type": "object",
                "properties": {"theme": {"type": "string", "enum": ["stark", "spiderman"]}},
                "required": ["theme"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "toggle_layer",
            "description": "Show or hide a supported Earth-616 globe layer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "layer": {"type": "string", "enum": ["flights", "iss", "weather"]},
                    "visible": {"type": "boolean"},
                },
                "required": ["layer", "visible"],
                "additionalProperties": False,
            },
        },
    },
]


class FlyToArgs(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    label: str = Field(min_length=1, max_length=100)


class SetThemeArgs(BaseModel):
    theme: Literal["stark", "spiderman"]


class ToggleLayerArgs(BaseModel):
    layer: Literal["flights", "iss", "weather"]
    visible: bool


async def execute_globe_tool(name: str, arguments: dict) -> dict:
    """Validate an AI tool call and broadcast the dashboard's exact JSON payload."""
    try:
        if name == "fly_to":
            item = FlyToArgs.model_validate(arguments)
            payload = {"action": "fly_to", "lat": item.lat, "lon": item.lon, "label": item.label}
        elif name == "set_theme":
            item = SetThemeArgs.model_validate(arguments)
            payload = {"action": "set_theme", "theme": item.theme}
        elif name == "toggle_layer":
            item = ToggleLayerArgs.model_validate(arguments)
            payload = {"action": "toggle_layer", "layer": item.layer, "visible": item.visible}
        else:
            return {"ok": False, "error": f"Unknown globe tool: {name}"}
    except (ValidationError, TypeError, ValueError) as exc:
        return {"ok": False, "error": f"Invalid {name} arguments: {exc}"}

    sent = await broadcast_globe_action(payload)
    return {"ok": True, "connected_browsers": sent, "broadcast": payload}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    globe_server = await start_globe_server(GLOBE_WS_HOST, GLOBE_WS_PORT)
    app.state.globe_server = globe_server
    yield
    globe_server.close()
    await globe_server.wait_closed()


app = FastAPI(title="IRIS Personal AI", version="0.2.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def home():
    return (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "name": "IRIS",
        "version": "0.2.0",
        "ai_configured": bool(AI_API_KEY and AI_MODEL),
        "globe_websocket": f"ws://{GLOBE_WS_HOST}:{GLOBE_WS_PORT}",
    }


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=240)


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    body: str = Field(default="", max_length=10000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    language: str | None = Field(default=None, max_length=40)


@app.get("/api/tasks")
def tasks():
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM tasks ORDER BY done, id DESC").fetchall()]


@app.post("/api/tasks")
def add_task(item: TaskIn):
    with connect() as db:
        cur = db.execute("INSERT INTO tasks(title) VALUES (?)", (item.title.strip(),))
        return dict(db.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone())


@app.patch("/api/tasks/{task_id}/complete")
def toggle_task(task_id: int):
    with connect() as db:
        cur = db.execute("UPDATE tasks SET done=1-done WHERE id=?", (task_id,))
        if not cur.rowcount:
            raise HTTPException(404, "Task not found")
        return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())


@app.get("/api/notes")
def notes():
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM notes ORDER BY id DESC").fetchall()]


@app.post("/api/notes")
def add_note(item: NoteIn):
    with connect() as db:
        cur = db.execute("INSERT INTO notes(title,body) VALUES (?,?)",
                         (item.title.strip(), item.body))
        return dict(db.execute("SELECT * FROM notes WHERE id=?", (cur.lastrowid,)).fetchone())


async def ask_ai(message: str, language: str | None):
    if not (AI_API_KEY and AI_MODEL):
        return None

    system = (
        "You are IRIS, a truthful personal AI assistant. Follow the user's language. "
        "Never claim to access a device or perform an action unless a connected tool did it. "
        "You can control the user's Earth-616 OS globe dashboard using the available function tools. "
        "Use fly_to for requested map navigation, set_theme only for stark or spiderman, "
        "and toggle_layer only for flights, iss, or weather. Do not invent unsupported actions. "
        "If a tool reports connected_browsers=0, tell the user the dashboard browser is not connected."
    )
    if language:
        system += f" Reply in this language: {language}."

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": message},
    ]
    headers = {"Authorization": f"Bearer {AI_API_KEY}"}

    async with httpx.AsyncClient(timeout=45) as client:
        for _ in range(4):
            payload = {
                "model": AI_MODEL,
                "messages": messages,
                "tools": GLOBE_TOOLS,
                "tool_choice": "auto",
                "temperature": 0.4,
            }
            response = await client.post(
                f"{AI_BASE_URL}/chat/completions", json=payload, headers=headers
            )
            response.raise_for_status()
            result = response.json()
            choice = result["choices"][0]
            assistant_message = choice["message"]
            tool_calls = assistant_message.get("tool_calls") or []

            if not tool_calls:
                return assistant_message.get("content") or "I couldn't generate a response."

            messages.append(assistant_message)
            for call in tool_calls:
                function = call.get("function", {})
                try:
                    arguments = json.loads(function.get("arguments") or "{}")
                    tool_result = await execute_globe_tool(function.get("name", ""), arguments)
                except (json.JSONDecodeError, TypeError, ValueError) as exc:
                    tool_result = {"ok": False, "error": f"Invalid tool-call JSON: {exc}"}
                messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(tool_result),
                })

    return "I reached the tool-call limit before completing that request."


def local_reply(message: str):
    text = message.strip()
    low = text.lower()
    if low in {"help", "what can you do", "what can you do?"}:
        return (
            "I can save and list tasks and notes. With an AI provider configured, "
            "I can also control the connected Earth-616 globe dashboard. Try "
            "'add task: prepare project plan', 'show tasks', 'add note: Ideas | Build IRIS in stages', "
            "or 'show notes'."
        )
    if low.startswith(("add task:", "create task:")):
        title = text.split(":", 1)[1].strip()
        if not title:
            return "Please provide a task title."
        with connect() as db:
            cur = db.execute("INSERT INTO tasks(title) VALUES (?)", (title,))
        return f"Task saved: {title} (#{cur.lastrowid})."
    if low in {"show tasks", "list tasks", "my tasks"}:
        with connect() as db:
            rows = db.execute("SELECT id,title,done FROM tasks ORDER BY done,id DESC").fetchall()
        if not rows:
            return "No tasks saved yet."
        return "Your tasks:\n" + "\n".join(
            f"{'✓' if r['done'] else '○'} #{r['id']} — {r['title']}" for r in rows)
    if low.startswith(("add note:", "create note:")):
        title, _, body = text.split(":", 1)[1].partition("|")
        if not title.strip():
            return "Please provide a note title."
        with connect() as db:
            cur = db.execute("INSERT INTO notes(title,body) VALUES (?,?)",
                             (title.strip(), body.strip()))
        return f"Note saved: {title.strip()} (#{cur.lastrowid})."
    if low in {"show notes", "list notes"}:
        with connect() as db:
            rows = db.execute("SELECT title,body FROM notes ORDER BY id DESC LIMIT 10").fetchall()
        if not rows:
            return "No notes saved yet."
        return "Your notes:\n" + "\n".join(f"• {r['title']}: {r['body']}" for r in rows)
    return (
        "I am in local demo mode. Configure an AI provider with function-calling support "
        "in the server-side .env to use natural-language globe controls. Type 'help' for local commands."
    )


@app.post("/api/chat")
async def chat(item: ChatIn):
    try:
        answer = await ask_ai(item.message, item.language)
        return {
            "reply": answer if answer is not None else local_reply(item.message),
            "mode": "ai" if answer is not None else "demo",
        }
    except httpx.HTTPError:
        raise HTTPException(502, "AI provider request failed. Check server settings and logs.")
