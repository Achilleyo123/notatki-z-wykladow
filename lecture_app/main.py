import asyncio
import atexit
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anthropic
import openai
import websockets
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import assistant, claude_cli, codex_cli
from .core import SessionStore
from .launch_helper import source_build
from .materials import MaterialsError, check_folder, load_materials, signature, summary
from .realtime import LectureBridge
from .settings import (MODEL_OPTIONS, OPENAI_PROVIDERS, SettingsStore, anthropic_workspace, get_anthropic_key,
                       get_api_key, save_anthropic_key, save_api_key)


BASE = Path(__file__).resolve().parent
DATA = Path(os.getenv("LECTURE_DATA_DIR", str(BASE.parent / "data")))
store = SessionStore(DATA)
settings_store = SettingsStore(DATA / "config")
app = FastAPI(title="Transkrypcja wykładów")
SERVER_BUILD = source_build()
CLAUDE_CLI = claude_cli.ClaudeCli(DATA / "claude_cli")
CODEX_CLI = codex_cli.CodexCli(DATA / "codex_cli")
atexit.register(lambda: CLAUDE_CLI.close())  # the started-ahead process ends with the server
for _check in (claude_cli.auth_status, codex_cli.auth_status):  # first Settings view needs no wait
    threading.Thread(target=_check, daemon=True).start()


class NoStoreStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-store"
        return response


app.mount("/static", NoStoreStaticFiles(directory=BASE / "static"), name="static")
ROLLOVER_SECONDS = 55 * 60
# session id -> {"bridge": LectureBridge, "done": asyncio.Event} for every socket still open or finishing
ACTIVE_SESSIONS: dict[str, dict] = {}
PREVIOUS_CLEANUP_SECONDS = 60  # a resumed capture waits this long for the dropped one to save its last fragment
STOP_TEXTS = {"stop": "user_stopped", "stop:capture_ended": "capture_ended", "stop:server_error": "client_received_error"}
# Diagnostics the page may report; only the name and a short technical detail are logged, never lecture text.
CLIENT_EVENTS = {"source", "track_muted", "track_unmuted", "long_silence", "sound_back"}


class NewSession(BaseModel):
    title: str = "Nowy wykład"


class AssistantFolders(BaseModel):
    subject_dir: str = ""
    focus_dir: str = ""


class AssistRequest(BaseModel):
    question: str = ""
    mode: str = "live"
    partial: str = ""
    auto: bool = False   # sent by the page on its own after a pause in speech, not on Alt+Shift
    heard: str = ""      # what was said since the previous hint (the page's buffer)
    image: str = ""      # base64 JPEG of the shared screen; kept in this request only, never saved


MAX_IMAGE_CHARS = 8_000_000  # about 6 MB of JPEG; the page sends at most 1920 px wide
BASE64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")


MATERIALS_CACHE: dict[tuple, tuple] = {}


def make_claude_client(key: str, workspace_id: str = ""):
    return assistant.make_client(key, workspace_id)


def uses_subscription(settings: dict) -> bool:
    """Claude Code with the user's Claude plan (the only option with a process started ahead)."""
    return settings.get("answer_provider") == "claude_subscription"


def answer_ready(settings: dict) -> bool:
    """Whatever the chosen hint provider needs is present (a key, or the provider's program)."""
    return {"openai_api": lambda: bool(get_api_key()),
            "anthropic_api": lambda: bool(get_anthropic_key()),
            "claude_subscription": lambda: bool(claude_cli.find_cli()),
            "chatgpt_subscription": lambda: bool(codex_cli.find_cli())}[settings["answer_provider"]]()


def answer_model(settings: dict) -> str:
    return settings["openai_model"] if settings["answer_provider"] in OPENAI_PROVIDERS else settings["answer_model"]


def prewarm(materials: dict) -> None:
    """Starts Claude Code for the next hint while the student is still reading the page."""
    settings = settings_store.load()
    if uses_subscription(settings):
        threading.Thread(target=CLAUDE_CLI.prewarm, daemon=True,
                         args=(assistant.system_text(materials["text"]), settings["answer_model"],
                               settings["live_effort"])).start()



@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/config")
def config():
    settings = settings_store.load()
    return {"app": "lecture-notes-mvp", "server_build": SERVER_BUILD, **settings,
            "key_ready": bool(get_api_key()), "answer_ready": answer_ready(settings),
            "anthropic_key_ready": bool(get_anthropic_key()), "claude_cli": claude_cli.auth_status(),
            "codex_cli": codex_cli.auth_status(),
            "anthropic_workspace_effective": anthropic_workspace(settings), "model_options": MODEL_OPTIONS}


@app.get("/api/claude/status")
def claude_status():
    return claude_cli.auth_status(refresh=True)


@app.post("/api/claude/login")
def claude_login():
    try:
        claude_cli.open_login()
    except (claude_cli.CliError, OSError) as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True}


@app.get("/api/codex/status")
def codex_status():
    return codex_cli.auth_status(refresh=True)


@app.post("/api/codex/login")
def codex_login():
    try:
        codex_cli.open_login()
    except (claude_cli.CliError, OSError) as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True}


@app.put("/api/config")
def update_config(body: dict):
    changes = body.copy()
    key = changes.pop("api_key", None)
    claude_key = changes.pop("anthropic_key", None)
    try:
        if key is not None and key.strip():
            save_api_key(key)
        if isinstance(claude_key, str) and claude_key.strip():
            save_anthropic_key(claude_key)
        settings_store.update(changes)
    except (ValueError, RuntimeError, AttributeError) as exc:
        raise HTTPException(400, str(exc))
    return config()


@app.get("/api/sessions")
def sessions():
    return store.list()


@app.post("/api/sessions")
def create_session(body: NewSession):
    return store.create(body.title)


def require_session(session_id: str):
    try:
        return store.load(session_id)
    except (ValueError, FileNotFoundError):
        raise HTTPException(404, "Nie znaleziono sesji")


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    return require_session(session_id)


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    require_session(session_id)
    store.delete(session_id)
    return {"ok": True}


@app.get("/api/sessions/{session_id}/text")
def download_text(session_id: str):
    item = require_session(session_id)
    path = store._export_path(item)
    if not path.exists():
        raise HTTPException(404, "Nie znaleziono transkrypcji")
    return FileResponse(path, media_type="text/plain; charset=utf-8", filename=path.name)


def session_folders(item: dict) -> tuple[str, str]:
    """Folders saved with the session, else the ones used last time."""
    settings = settings_store.load()
    if "subject_dir" in item or "focus_dir" in item:
        return item.get("subject_dir", ""), item.get("focus_dir", "")
    return settings["subject_dir"], settings["focus_dir"]


def materials_for(subject_dir: str, focus_dir: str) -> dict:
    key = (subject_dir, focus_dir)
    fingerprint = signature(subject_dir, focus_dir)
    cached = MATERIALS_CACHE.get(key)
    if cached and cached[0] == fingerprint:
        return cached[1]
    materials = load_materials(subject_dir, focus_dir)
    MATERIALS_CACHE.clear()  # one subject at a time is enough; keeps memory small
    MATERIALS_CACHE[key] = (fingerprint, materials)
    return materials


@app.get("/api/sessions/{session_id}/assistant")
def assistant_state(session_id: str):
    item = require_session(session_id)
    subject_dir, focus_dir = session_folders(item)
    materials = materials_for(subject_dir, focus_dir)
    prewarm(materials)
    return {**summary(materials), "turns": item.get("assistant", [])}


@app.put("/api/sessions/{session_id}/assistant")
def update_assistant(session_id: str, body: AssistantFolders):
    require_session(session_id)
    try:
        subject_dir = check_folder(body.subject_dir, "Folder przedmiotu")
        focus_dir = check_folder(body.focus_dir, "Folder bieżących zajęć")
    except MaterialsError as exc:
        raise HTTPException(400, str(exc))
    item = store.update(session_id, subject_dir=subject_dir, focus_dir=focus_dir)
    settings_store.update({"subject_dir": subject_dir, "focus_dir": focus_dir})
    materials = materials_for(subject_dir, focus_dir)
    prewarm(materials)
    return {**summary(materials), "turns": item.get("assistant", [])}


def ndjson(message: dict) -> bytes:
    return (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")


@app.post("/api/sessions/{session_id}/assist")
async def assist(session_id: str, body: AssistRequest):
    item = require_session(session_id)
    body.mode = assistant.normalize_mode(body.mode)
    if body.mode not in assistant.MODES:
        raise HTTPException(400, "Nieznany tryb asystenta")
    image = body.image.strip()
    if image and (len(image) > MAX_IMAGE_CHARS or not BASE64.fullmatch(image)):
        raise HTTPException(400, "Nieprawidłowy albo zbyt duży zrzut ekranu")
    settings = settings_store.load()
    provider = settings["answer_provider"]
    if provider == "openai_api" and not get_api_key():
        raise HTTPException(400, "Wklej klucz OpenAI w Ustawieniach")
    if provider == "anthropic_api" and not get_anthropic_key():
        raise HTTPException(400, "Wklej klucz Anthropic w Ustawieniach albo wybierz innego dostawcę podpowiedzi")
    subject_dir, focus_dir = session_folders(item)
    materials = await asyncio.to_thread(materials_for, subject_dir, focus_dir)
    turns = item.get("assistant", [])
    since = turns[-1].get("transcript_end") if turns else None
    transcript, transcript_end = assistant.transcript_window(item.get("segments", []), since, body.partial)
    question = body.question.strip()[:3000]
    model = answer_model(settings)
    effort = settings["live_effort"]  # both modes are used during class, so one effort setting
    turn = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), "mode": body.mode,
            "model": model, "effort": effort, "question": question, "transcript": transcript,
            "transcript_end": transcript_end, "answer": "", "status": "streaming",
            "auto": body.auto, "heard": body.heard.strip()[:6000], "screenshot": bool(image)}
    messages = assistant.build_messages(turns, body.mode, transcript, question, heard=turn["heard"], image=image)
    client = {"openai_api": lambda: assistant.make_openai_client(get_api_key()),
              "anthropic_api": lambda: make_claude_client(get_anthropic_key(), anthropic_workspace(settings)),
              "claude_subscription": lambda: CLAUDE_CLI,
              "chatgpt_subscription": lambda: CODEX_CLI}[provider]()

    async def generate():
        queue: asyncio.Queue = asyncio.Queue()

        async def on_text(text):
            await queue.put({"type": "delta", "text": text})

        async def on_notice(message):
            await queue.put({"type": "notice", "message": message})

        async def run():
            try:
                turn["answer"] = await assistant.stream_answer(
                    client, model=model, effort=effort, mode=body.mode, materials_text=materials["text"],
                    messages=messages, on_text=on_text, on_notice=on_notice)
                turn["status"] = "done"
            except (assistant.AssistantError, anthropic.APIError, openai.APIError, claude_cli.CliError) as exc:
                turn["status"] = "error"
                await queue.put({"type": "error", "message": str(exc)[:500]})
            finally:
                await queue.put(None)

        yield ndjson({"type": "start", "turn": {k: v for k, v in turn.items() if k != "transcript"},
                      "files": len(materials["files"])})
        task = asyncio.create_task(run())
        try:
            while (message := await queue.get()) is not None:
                yield ndjson(message)
            await task
            if turn["status"] == "done":
                await asyncio.to_thread(store.add_assistant_turn, session_id, turn)
            yield ndjson({"type": "done", "status": turn["status"], "turn_id": turn["id"]})
        finally:
            if not task.done():
                task.cancel()  # the page stopped reading: no answer is saved

    return StreamingResponse(generate(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def resume_offset(item: dict) -> float:
    """Continue timestamps after earlier audio so a resumed capture never overlaps old segments."""
    last_segment = max((segment["time"] for segment in item.get("segments", [])), default=0.0)
    offset = max(float(item.get("audio_seconds") or 0.0), last_segment)
    return offset + 1.0 if offset else 0.0


@app.websocket("/ws/{session_id}")
async def transcription_socket(browser: WebSocket, session_id: str):
    await browser.accept()
    try:
        require_session(session_id)
        key = get_api_key()
        if not key:
            raise ValueError("Wklej klucz API w Ustawieniach aplikacji")
        previous = ACTIVE_SESSIONS.get(session_id)
        if previous and not previous["bridge"].browser_gone:
            raise ValueError("Ta sesja jest już transkrybowana w innej karcie. Zakończ tamtą transkrypcję.")
        if previous:
            # The earlier connection of this session dropped and is still sending its last fragment
            # to OpenAI; wait for it, so the resumed timestamps continue after what it saved.
            await browser.send_json({"type": "waiting", "message": "Zapisuję końcówkę poprzedniego połączenia…"})
            try:
                await asyncio.wait_for(previous["done"].wait(), PREVIOUS_CLEANUP_SECONDS)
            except TimeoutError:
                raise ValueError("Poprzednie połączenie tej sesji wciąż się zamyka. Spróbuj za chwilę.")
        item = require_session(session_id)
    except (HTTPException, ValueError) as exc:
        await browser.send_json({"type": "error", "message": str(exc)})
        await browser.close()
        return
    config = settings_store.load()
    bridge = LectureBridge(browser, session_id, key, config["transcription_model"],
                           config["silence_pause_seconds"], store, websockets.connect, ROLLOVER_SECONDS)
    bridge.elapsed = resume_offset(item)
    bridge.ready_info = {"other_active": len(ACTIVE_SESSIONS), "resumed_at": bridge.elapsed}
    entry = {"bridge": bridge, "done": asyncio.Event()}
    ACTIVE_SESSIONS[session_id] = entry
    inbox: asyncio.Queue = asyncio.Queue()

    async def read_browser():
        """Keep reading the page even while OpenAI is slow.

        If frames from the page pile up unread, the server stops answering the browser's keepalive
        and uvicorn drops the connection (logged as browser_disconnected 1005) in the middle of a lecture.
        """
        try:
            while True:
                event = await browser.receive()
                if event["type"] == "websocket.disconnect":
                    bridge.browser_gone = True
                await inbox.put(event)
                if event["type"] == "websocket.disconnect" or event.get("text") in STOP_TEXTS:
                    return
        except Exception as exc:  # WebSocketDisconnect or a socket closed while reading
            bridge.browser_gone = True
            await inbox.put({"type": "websocket.disconnect", "code": type(exc).__name__})

    reader = asyncio.create_task(read_browser())
    try:
        await bridge.start()
        store.update(session_id, status="recording")
        store.log_event(session_id, "resumed" if bridge.elapsed else "started",
                        f"inne aktywne sesje: {bridge.ready_info['other_active']}")
        while True:
            event = await inbox.get()
            if event["type"] == "websocket.disconnect":
                store.log_event(session_id, "browser_disconnected", str(event.get("code", "")))
                bridge.browser_gone = True
                await bridge.stop()
                break
            if event.get("bytes"):
                await bridge.on_audio(event["bytes"])
            elif (event.get("text") or "").startswith("event:"):
                name, _, detail = event["text"][6:].partition(":")
                if name in CLIENT_EVENTS:
                    store.log_event(session_id, "client_" + name, detail[:300])
            elif event.get("text") in STOP_TEXTS:
                store.log_event(session_id, STOP_TEXTS[event["text"]])
                await bridge.stop()
                break
    except WebSocketDisconnect:
        store.log_event(session_id, "browser_disconnected")
        bridge.browser_gone = True
        await bridge.stop()
    except Exception as exc:
        store.log_event(session_id, "session_error", type(exc).__name__)
        await bridge.abort()
        try:
            await browser.send_json({"type": "error", "message": str(exc)[:500]})
        except RuntimeError:
            pass
    finally:
        reader.cancel()
        if ACTIVE_SESSIONS.get(session_id) is entry:
            del ACTIVE_SESSIONS[session_id]
        entry["done"].set()
        try:
            await browser.close()
        except RuntimeError:
            pass
