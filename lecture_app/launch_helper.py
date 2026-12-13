"""Open the local UI after the server becomes available."""

import json
import hashlib
import sys
import time
from pathlib import Path
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8765"


def source_build() -> str:
    root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for name in ("main.py", "realtime.py", "core.py", "settings.py"):
        digest.update((root / name).read_bytes())
    return digest.hexdigest()[:16]


def ui_url(settings=False) -> str:
    static = Path(__file__).resolve().parent / "static"
    version = max((static / name).stat().st_mtime_ns for name in ("index.html", "app.js"))
    return f"{URL}/?v={version}" + ("#settings" if settings else "")


def server_status() -> str:
    try:
        with urllib.request.urlopen(URL + "/api/config", timeout=1) as response:
            data = json.load(response)
            if data.get("app") != "lecture-notes-mvp":
                return "offline"
            return "current" if data.get("server_build") == source_build() else "stale"
    except (OSError, urllib.error.URLError, ValueError):
        return "offline"


def ready() -> bool:
    return server_status() == "current"


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "open"
    if mode == "check":
        status = server_status()
        sys.exit(0 if status == "current" else 2 if status == "stale" else 1)
    from lecture_app import browsers

    found = browsers.installed()
    choice = browsers.ask(found, browsers.load_choice())
    if choice is None:
        sys.exit(0)  # Window closed: the server keeps running, the app opens later from the hub or start.bat.
    for _ in range(120):
        if ready():
            browsers.open_url(ui_url(mode == "settings"), choice, found)
            break
        time.sleep(0.5)
