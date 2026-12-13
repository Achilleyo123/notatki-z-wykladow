"""GPT through the Codex program on this computer, signed in with the user's own ChatGPT plan.

Personal use only: the app starts the unmodified `codex` program that the user signed in to themselves
(`codex login`, OpenAI's own sign-in) and never reads, copies or stores its credentials. Hints then count
toward the ChatGPT plan's Codex usage instead of being billed per token through an API key.

`codex exec` gives the finished answer at once (no word-by-word streaming) and runs read-only, without
tools, user config, rules or saved sessions.
"""

import asyncio
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .claude_cli import HISTORY_NOTE, CliError, flatten


# Variables that would make `codex` bill an API key instead of the ChatGPT plan.
DROP_ENV = ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL")
ANSWER_TIMEOUT_SECONDS = 300
STATUS_CACHE_SECONDS = 60
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
NEW_CONSOLE = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0

LOGIN_HINT = ("Codex nie jest zalogowany do Twojego konta ChatGPT. Kliknij „Zaloguj Codex” w Ustawieniach "
              "albo uruchom w terminalu: codex login")
INSTALL_HINT = ("Nie znaleziono programu Codex. Zainstaluj go poleceniem: npm install -g @openai/codex "
                "(instrukcja w README), a potem uruchom aplikację ponownie.")


def find_cli() -> str:
    """The native codex.exe when possible: the npm .cmd wrapper would pass arguments through cmd.exe."""
    found = shutil.which("codex.exe")
    if found:
        return found
    wrapper = shutil.which("codex")
    if wrapper and sys.platform == "win32":
        root = Path(wrapper).parent / "node_modules" / "@openai" / "codex"
        for exe in sorted(root.glob("node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe")):
            return str(exe)
        for exe in sorted(root.glob("vendor/*/codex/codex.exe")) + sorted(root.glob("vendor/*/bin/codex.exe")):
            return str(exe)
    return wrapper or ""


def child_env() -> dict:
    return {k: v for k, v in os.environ.items() if k not in DROP_ENV}


_status = {"at": 0.0, "value": None}
_status_lock = threading.Lock()


def auth_status(refresh: bool = False) -> dict:
    """Whether `codex` exists and is signed in with ChatGPT; cached for a minute because it starts the program."""
    with _status_lock:
        if not refresh and _status["value"] and time.monotonic() - _status["at"] < STATUS_CACHE_SECONDS:
            return _status["value"]
        exe = find_cli()
        value = {"found": bool(exe), "logged_in": False, "method": "", "subscription": False}
        if exe:
            try:
                done = subprocess.run([exe, "login", "status"], capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=30, env=child_env(), creationflags=NO_WINDOW)
                text = f"{done.stdout}\n{done.stderr}"
                logged_in = done.returncode == 0 and "logged in" in text.lower() and "not logged in" not in text.lower()
                method = "chatgpt" if "chatgpt" in text.lower() else ("api_key" if logged_in else "")
                value.update(logged_in=logged_in, method=method, subscription=logged_in and method == "chatgpt")
            except (OSError, subprocess.SubprocessError):
                pass
        _status.update(at=time.monotonic(), value=value)
        return value


def open_login() -> None:
    """Opens a console window with OpenAI's own sign-in (`codex login`); the user finishes it in the browser."""
    exe = find_cli()
    if not exe:
        raise CliError(INSTALL_HINT)
    subprocess.Popen([exe, "login"], env=child_env(), creationflags=NEW_CONSOLE)
    with _status_lock:
        _status["value"] = None


def describe_error(text: str) -> str:
    low = text.lower()
    if "not logged in" in low or "codex login" in low or "unauthorized" in low or "401" in low:
        return LOGIN_HINT
    if "usage limit" in low or "rate limit" in low or "429" in low:
        return f"Wykorzystany limit Codex w planie ChatGPT: {text[:300]}"
    if "not supported when using codex with a chatgpt account" in low:
        return f"Ten model nie jest dostępny w Twoim planie ChatGPT. Wybierz inny w Ustawieniach. ({text[:200]})"
    return f"Codex: {text[:400] or 'nieznany błąd'}"


def parse_events(stdout: str) -> tuple[str, str]:
    """(answer, error) from `codex exec --json` output; the last final agent message wins."""
    answers, final, error = [], "", ""
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        item = event.get("item") or {}
        if kind == "item.completed" and item.get("type") == "agent_message":
            answers.append(item.get("text") or "")
            if item.get("phase") == "final_answer":
                final = item.get("text") or ""
        elif kind == "error":
            error = str(event.get("message") or error)
        elif kind == "turn.failed":
            error = str((event.get("error") or {}).get("message") or error or "turn failed")
    return (final or "\n\n".join(a for a in answers if a.strip())), error


class CodexCli:
    def __init__(self, workdir: Path, command: list[str] | None = None):
        self.workdir = Path(workdir)
        self.command = command
        self.empty = self.workdir / "empty"   # working root with nothing in it: codex sees no project files

    def _command(self) -> list[str]:
        if self.command:
            return list(self.command)
        exe = find_cli()
        if not exe:
            raise CliError(INSTALL_HINT)
        return [exe]

    def _prompt_file(self, system: str) -> Path:
        text = system + HISTORY_NOTE
        folder = self.workdir / "prompts"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"system-{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}.md"
        if not path.exists():
            path.write_text(text, encoding="utf-8")
        cutoff = time.time() - 6 * 3600
        for old in folder.glob("system-*.md"):
            if old != path and old.stat().st_mtime < cutoff:
                old.unlink(missing_ok=True)
        return path

    def _args(self, prompt_file: Path, model: str, effort: str, images: list[Path]) -> list[str]:
        args = [*self._command(), "exec", "--json", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                "--ignore-rules", "--sandbox", "read-only", "--color", "never", "-C", str(self.empty),
                "-c", f"model_instructions_file={json.dumps(str(prompt_file))}",
                "-c", f"model_reasoning_effort={json.dumps(effort)}",
                "-c", 'web_search="disabled"', "-c", 'approval_policy="never"']
        if model:
            args += ["-m", model]
        for image in images:
            args += ["-i", str(image)]
        return [*args, "-"]  # the question comes on stdin

    async def stream(self, *, system: str, model: str, effort: str, messages: list[dict], on_text, on_notice) -> str:
        self.empty.mkdir(parents=True, exist_ok=True)
        blocks = flatten(messages)
        text = "\n\n".join(b["text"] for b in blocks if b.get("type") == "text")
        images = []
        shots = self.workdir / "shots"
        try:
            for block in (b for b in blocks if b.get("type") == "image"):
                shots.mkdir(parents=True, exist_ok=True)
                path = shots / f"{uuid.uuid4().hex}.jpg"   # deleted right after the answer
                path.write_bytes(base64.b64decode(block["source"]["data"]))
                images.append(path)
            args = self._args(self._prompt_file(system), model, effort, images)
            proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    cwd=str(self.empty), env=child_env(), creationflags=NO_WINDOW)
            try:
                stdout, stderr = await asyncio.wait_for(
                    asyncio.to_thread(proc.communicate, text.encode("utf-8")), ANSWER_TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                raise CliError("Codex nie odpowiedział w ciągu 5 minut") from None
            finally:
                if proc.poll() is None:
                    proc.kill()   # cancelled or timed out: nothing keeps running
        finally:
            for path in images:
                path.unlink(missing_ok=True)
        answer, error = parse_events(stdout.decode("utf-8", errors="replace"))
        if error and not answer:
            raise CliError(describe_error(error))
        if not answer.strip():
            tail = stderr.decode("utf-8", errors="replace").strip().splitlines()[-3:]
            raise CliError(describe_error(" ".join(tail)))
        await on_text(answer)
        return answer
