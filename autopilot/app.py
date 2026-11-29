import asyncio
from contextlib import asynccontextmanager
from hashlib import sha256
import hmac
import os
from pathlib import Path
import re
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .actions import READ_SUFFIXES, ActionError, clean_name, system_metrics, undo_inbox
from .engine import Engine
from .models import (
    LABELS, SCOPES, READ_ONLY, Approve, Bootstrap, ChangeState, CreateTask, Note,
    ProviderConfig, WorkflowInput, WorkflowRun, WorkflowUpdate, redact,
)
from .providers import CATALOG
from .storage import Store, uid, utc


BASE = Path(__file__).resolve().parents[1]
TIMEOUT = 12 * 3600
COOKIE = "autopilot_owner"
FORM = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>AutoPilot AI – Practice form</title>
<style>
body{margin:0;background:#101121;color:#ebeaff;font:16px system-ui}
main{width:min(580px,85vw);margin:7vh auto;background:#1a1b30;padding:34px;border:1px solid #353653;border-radius:20px;box-sizing:border-box}
small{color:#b8a1ff;text-transform:uppercase;letter-spacing:.12em}
h1{font-size:29px;margin-bottom:8px}p{color:#b4b7d2;line-height:1.5;margin-bottom:20px}
label{display:block;margin:14px 0;font-size:14px}
input,textarea{display:block;box-sizing:border-box;width:100%;background:#121322;color:#fff;border:1px solid #454766;border-radius:7px;padding:9px;margin-top:6px;font:inherit}
textarea{min-height:90px}
</style><main><small>AutoPilot AI · Isolated browser exercise</small><h1>Practice form</h1>
<p>AutoPilot fills the fields and checks each value locally.</p>
<label>Full name<input name="name"></label><label>Subject<input name="subject"></label>
<label>Message<textarea name="message"></textarea></label></main></html>"""


def state_root():
    configured = os.getenv("AUTOPILOT_DATA_DIR")
    return Path(configured).expanduser().resolve() if configured else BASE / ".autopilot"


def private_ticket(root):
    root.mkdir(parents=True, exist_ok=True)
    path = root / "bootstrap.key"
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="ascii") as raw:
            raw.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    ticket = path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{64}", ticket):
        raise RuntimeError("Invalid local owner key. Inspect the companion data folder.")
    return ticket


def session_token(key):
    label = f"{int(time.time())}.{secrets.token_hex(16)}"
    return label + "." + hmac.new(key.encode(), label.encode(), sha256).hexdigest()


def valid_session(key, value):
    if not value or not re.fullmatch(r"\d{1,12}\.[0-9a-f]{32}\.[0-9a-f]{64}", value):
        return False
    label, signature = value.rsplit(".", 1)
    age = int(time.time()) - int(label.split(".", 1)[0])
    return 0 <= age <= TIMEOUT and hmac.compare_digest(signature, hmac.new(key.encode(), label.encode(), sha256).hexdigest())


def create_app(root=None, port=8788, site=None):
    root = Path(root) if root is not None else state_root()
    site = Path(site) if site is not None else BASE / "web" / "out"
    origin = f"http://127.0.0.1:{port}"
    store = Store(root)
    key = private_ticket(root)
    engine = Engine(store, origin)

    @asynccontextmanager
    async def lifespan(_application):
        yield
        if engine.running and not engine.running.done():
            if engine.active_id:
                engine.control(engine.active_id, "stop")
            await engine.running

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    app.state.store = store
    app.state.engine = engine

    @app.middleware("http")
    async def security(request, call_next):
        mutable = request.method not in {"GET", "HEAD", "OPTIONS"}
        if request.headers.get("host") != f"127.0.0.1:{port}" or (mutable and request.headers.get("origin") != origin):
            return JSONResponse({"error": "Use the companion's local address."}, status_code=403)
        length = request.headers.get("content-length")
        if length and length.isdecimal() and int(length) > (5 * 1024**2 + 4096):
            return JSONResponse({"error": "The attachment limit is 5 MiB."}, status_code=413)
        response = await call_next(request)
        response.headers.update({
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), geolocation=(), usb=()",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": (
                f"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                f"connect-src 'self' ws://127.0.0.1:{port}; img-src 'self' data: blob:; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            ),
        })
        if request.url.path.startswith(("/api", "/practice-form", "/artifacts")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_request, _error):
        return JSONResponse({"error": "Some fields are invalid. Check the required inputs and try again."}, status_code=422)

    @app.exception_handler(HTTPException)
    async def rejected(_request, error):
        return JSONResponse({"error": error.detail}, status_code=error.status_code)

    @app.exception_handler(ValueError)
    @app.exception_handler(ActionError)
    async def bad_value(_request, error):
        return JSONResponse({"error": redact(str(error), 650)}, status_code=422)

    @app.exception_handler(LookupError)
    async def missing(_request, error):
        return JSONResponse({"error": redact(str(error), 200)}, status_code=404)

    def authenticated(request: Request):
        if not valid_session(key, request.cookies.get(COOKIE)):
            raise HTTPException(401, "Open AutoPilot AI with the Windows launcher to establish a local session.")

    owner = [Depends(authenticated)]

    @app.get("/health")
    async def health():
        return {"application": "AutoPilot AI", "ready": True}

    @app.post("/api/session")
    async def bootstrap(request: Bootstrap):
        if not hmac.compare_digest(request.ticket, key):
            raise HTTPException(401, "The local launcher session is invalid.")
        response = JSONResponse({"connected": True})
        response.set_cookie(COOKIE, session_token(key), max_age=TIMEOUT, httponly=True, samesite="strict")
        return response

    @app.get("/api/overview", dependencies=owner)
    async def overview():
        return {"tasks": store.tasks(), "workspace": str(store.workspace), "active": engine.active_id,
                "tools": [{"id": name, "name": LABELS[name], "scope": SCOPES[name], "read_only": name in READ_ONLY} for name in LABELS]}

    @app.get("/api/metrics", dependencies=owner)
    async def metrics():
        return await asyncio.to_thread(system_metrics)

    @app.post("/api/tasks", dependencies=owner)
    async def plan(request: CreateTask):
        return await engine.plan(request)

    @app.get("/api/tasks/{identifier}", dependencies=owner)
    async def task(identifier: str):
        return engine.task(identifier)

    @app.post("/api/tasks/{identifier}/approve", dependencies=owner)
    async def approve(identifier: str, request: Approve):
        return engine.start(identifier, request.digest)

    @app.post("/api/tasks/{identifier}/control", dependencies=owner)
    async def control(identifier: str, request: ChangeState):
        return engine.control(identifier, request.action)

    @app.post("/api/tasks/{identifier}/undo", dependencies=owner)
    async def revert(identifier: str):
        entry = engine.task(identifier)
        if entry["state"] not in {"completed", "failed", "stopped"} or not any(event["type"] == "moved" for event in entry["events"]):
            raise ValueError("There are no completed file moves to undo.")
        if engine.active_id:
            raise ValueError("Wait for the current run before undoing moves.")
        count, kept = undo_inbox(store, entry["events"], lambda kind, msg, details: engine.log(identifier, kind, msg, details))
        engine.log(identifier, "observed", f"Restored {count} files. Left {kept} at their current location.")
        return engine.task(identifier)

    @app.post("/api/attachment", dependencies=owner)
    async def upload(request: Request):
        original = request.headers.get("x-filename", "")
        filename = clean_name(original)
        if Path(filename).suffix.lower() not in READ_SUFFIXES:
            raise ValueError("Select a TXT, Markdown, CSV, JSON, LOG, PDF or DOCX file.")
        identifier = uid()
        path = store.imports / identifier
        total = 0
        try:
            with path.open("xb") as out:
                async for chunk in request.stream():
                    total += len(chunk)
                    if total > 5 * 1024**2:
                        raise HTTPException(413, "Select a file smaller than 5 MiB.")
                    out.write(chunk)
            if total == 0:
                raise ValueError("The selected file is empty.")
            store.write("INSERT INTO attachments VALUES(?,?,?,?)", (identifier, redact(filename, 100), total, utc()))
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return {"id": identifier, "name": filename, "size": total}

    @app.get("/api/providers", dependencies=owner)
    async def providers():
        return [engine.gateway.info(identifier) for identifier in CATALOG]

    @app.put("/api/providers/{identifier}", dependencies=owner)
    async def configure(identifier: str, request: ProviderConfig):
        return engine.gateway.configure(identifier, request)

    @app.post("/api/providers/{identifier}/check", dependencies=owner)
    async def check(identifier: str):
        return await engine.gateway.check(identifier)

    @app.get("/api/workflows", dependencies=owner)
    async def workflows():
        return store.workflows()

    @app.post("/api/workflows", dependencies=owner)
    async def save_workflow(request: WorkflowInput):
        return engine.save_workflow(engine.task(request.task_id), request.name)

    @app.put("/api/workflows/{identifier}", dependencies=owner)
    async def edit_workflow(identifier: str, request: WorkflowUpdate):
        return engine.edit_workflow(identifier, request)

    @app.post("/api/workflows/{identifier}/run", dependencies=owner)
    async def run_workflow(identifier: str, request: WorkflowRun):
        return engine.replay(identifier, request.trusted)

    @app.delete("/api/workflows/{identifier}", dependencies=owner)
    async def delete_workflow(identifier: str):
        return {"deleted": bool(store.write("DELETE FROM workflows WHERE id=?", (identifier,)))}

    @app.get("/api/notes", dependencies=owner)
    async def list_notes(q: str = ""):
        q = q[:200].lower()
        return store.query(
            "SELECT * FROM memory WHERE instr(lower(title || ' ' || text),?)>0 ORDER BY created DESC LIMIT 100", (q,)
        )

    @app.post("/api/notes", dependencies=owner)
    async def add_note(request: Note):
        identifier = uid()
        store.write("INSERT INTO memory VALUES(?,?,?,?)", (identifier, redact(request.title, 80), redact(request.text, 1800), utc()))
        return {"id": identifier}

    @app.delete("/api/notes/{identifier}", dependencies=owner)
    async def delete_note(identifier: str):
        return {"deleted": bool(store.write("DELETE FROM memory WHERE id=?", (identifier,)))}

    @app.put("/api/notes/{identifier}", dependencies=owner)
    async def edit_note(identifier: str, request: Note):
        changed = store.write("UPDATE memory SET title=?,text=? WHERE id=?",
                              (redact(request.title, 80), redact(request.text, 1800), identifier))
        if not changed:
            raise LookupError("Note not found.")
        return {"id": identifier}

    @app.websocket("/stream/{identifier}")
    async def events(websocket: WebSocket, identifier: str, after: int = 0):
        session = websocket.cookies.get(COOKIE)
        if (websocket.headers.get("origin") != origin or websocket.headers.get("host") != f"127.0.0.1:{port}" or
                not valid_session(key, session) or not store.task(identifier)):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            after = max(after, 0)
            previous = ""
            while valid_session(key, session):
                task = store.task(identifier)
                recent = store.events(identifier, after, limit=2500)
                if recent:
                    after = recent[-1]["id"]
                if recent or previous != task["state"]:
                    await websocket.send_json({"state": task["state"], "task": task, "events": recent})
                    previous = task["state"]
                if previous in {"completed", "failed", "stopped"} and len(recent) < 2500:
                    await websocket.close()
                    return
                try:
                    if (await asyncio.wait_for(websocket.receive(), timeout=0.25))["type"] == "websocket.disconnect":
                        return
                except TimeoutError:
                    pass
            await websocket.close(code=1008)
        except (WebSocketDisconnect, RuntimeError, OSError):
            return

    @app.get("/artifacts/{filename}", dependencies=owner)
    async def artifact(filename: str):
        if not re.fullmatch(r"[0-9a-f]{32}-[0-9a-f]{8}\.png", filename):
            raise LookupError("Screenshot not found.")
        path = store.artifacts / filename
        if not path.is_file() or path.is_symlink():
            raise LookupError("Screenshot not found.")
        return FileResponse(path, media_type="image/png")

    @app.get("/practice-form/", response_class=HTMLResponse)
    async def form():
        return FORM

    @app.get("/{name:path}")
    async def frontend(name: str):
        if name.startswith(("api/", "artifacts/", "stream/")):
            raise LookupError("This resource does not exist.")
        target = (site / (name or "index.html")).resolve()
        if target.is_relative_to(site.resolve()):
            if target.is_dir():
                target = target / "index.html"
            if target.is_file():
                return FileResponse(target)
        if not name:
            return HTMLResponse("<h1>AutoPilot AI</h1><p>Build the dashboard with start.cmd.</p>", status_code=503)
        raise LookupError("This page does not exist.")

    return app
