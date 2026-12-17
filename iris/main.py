from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from .config import AI_API_KEY, AI_BASE_URL, AI_MODEL
from .database import connect, init_db

app = FastAPI(title="IRIS Personal AI", version="0.1.0")

@app.on_event("startup")
def startup():
    init_db()

@app.get("/", response_class=HTMLResponse)
def home():
    return (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"ok": True, "name": "IRIS", "version": "0.1.0",
            "ai_configured": bool(AI_API_KEY and AI_MODEL)}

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
    system = ("You are IRIS, a truthful personal AI assistant. Follow the user's language. "
              "Never claim to access a device or perform an action unless a connected tool did it. "
              "You currently have no device-control tools.")
    if language:
        system += f" Reply in this language: {language}."
    payload = {"model": AI_MODEL, "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": message}], "temperature": 0.4}
    headers = {"Authorization": f"Bearer {AI_API_KEY}"}
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(f"{AI_BASE_URL}/chat/completions",
                                     json=payload, headers=headers)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

def local_reply(message: str):
    text = message.strip()
    low = text.lower()
    if low in {"help", "what can you do", "what can you do?"}:
        return ("I can save and list tasks and notes. Try 'add task: prepare project plan', "
                "'show tasks', 'add note: Ideas | Build IRIS in stages', or 'show notes'. "
                "Configure an AI provider in the server .env for open-ended conversation.")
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
    return ("I am in local demo mode. Configure an AI provider in the server-side .env "
            "for open-ended answers. Type 'help' for local commands.")

@app.post("/api/chat")
async def chat(item: ChatIn):
    try:
        answer = await ask_ai(item.message, item.language)
        return {"reply": answer if answer is not None else local_reply(item.message),
                "mode": "ai" if answer is not None else "demo"}
    except httpx.HTTPError:
        raise HTTPException(502, "AI provider request failed. Check server settings and logs.")
