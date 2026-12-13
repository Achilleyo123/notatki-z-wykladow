"""Claude through the Claude Code program on this computer, signed in with the user's own Claude subscription.

Personal use only: the app starts the unmodified `claude` program that the user signed in to themselves
(`claude auth login`, Anthropic's own sign-in) and never reads, copies or stores its credentials. Hints then
count toward the subscription's usage limits instead of being billed per token through an API key.

Starting `claude` takes several seconds, so one process is started ahead of time and waits for its question
("spare"). Each process answers exactly one message and exits. The same file is used by both apps
(Notatki z wykładów and Asystent rekrutacyjny); keep the copies identical.
"""

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


# Variables that would make `claude` bill an API key or talk to another endpoint instead of the subscription.
DROP_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDECODE",
            "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")
# A plain question-and-answer call: no memory files, no CLAUDE.md, no background work.
SET_ENV = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
           "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}
HISTORY_NOTE = ("\n\nTechnical note: the earlier part of this conversation, if any, is given at the start of the "
                "user message inside <conversation_so_far>. Reply only to the newest message that follows it.")
ANSWER_TIMEOUT_SECONDS = 300
STATUS_CACHE_SECONDS = 60
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
NEW_CONSOLE = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0

LOGIN_HINT = ("Claude Code nie jest zalogowane do Twojej subskrypcji. Kliknij „Zaloguj Claude Code” w Ustawieniach "
              "albo uruchom w terminalu: claude auth login")


class CliError(RuntimeError):
    pass


def find_cli() -> str:
    found = shutil.which("claude.exe") or shutil.which("claude")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / ("claude.exe" if sys.platform == "win32" else "claude")
    return str(local) if local.exists() else ""


def child_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
    env.update(SET_ENV)
    return env


_status = {"at": 0.0, "value": None}
_status_lock = threading.Lock()


def auth_status(refresh: bool = False) -> dict:
    """Whether `claude` exists and is signed in; cached for a minute because it starts the program."""
    with _status_lock:
        if not refresh and _status["value"] and time.monotonic() - _status["at"] < STATUS_CACHE_SECONDS:
            return _status["value"]
        exe = find_cli()
        value = {"found": bool(exe), "logged_in": False, "method": "", "subscription": False}
        if exe:
            try:
                done = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=30, env=child_env(), creationflags=NO_WINDOW)
                info = json.loads(done.stdout or "{}")
                method = str(info.get("authMethod") or "")
                value.update(logged_in=bool(info.get("loggedIn")), method=method,
                             subscription=bool(info.get("loggedIn")) and method not in ("api_key", "console", "none"))
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
        _status.update(at=time.monotonic(), value=value)
        return value


def open_login() -> None:
    """Opens a console window with Anthropic's own sign-in (`claude auth login`); the user finishes it there."""
    exe = find_cli()
    if not exe:
        raise CliError("Nie znaleziono programu Claude Code (claude). Zainstaluj go ze strony code.claude.com.")
    subprocess.Popen([exe, "auth", "login"], env=child_env(), creationflags=NEW_CONSOLE)
    with _status_lock:
        _status["value"] = None


def flatten(messages: list[dict]) -> list[dict]:
    """A Messages-API style conversation as one user message: earlier turns as text, the newest one as is."""
    *history, last = messages
    blocks: list[dict] = []
    if history:
        lines = ["<conversation_so_far>"]
        for message in history:
            content = message["content"]
            if isinstance(content, str):
                text = content
            else:
                blocks.extend(b for b in content if b.get("type") == "image")
                text = "\n".join(b["text"] for b in content if b.get("type") == "text")
            lines.append(f'<message role="{message["role"]}">\n{text}\n</message>')
        lines.append("</conversation_so_far>")
        blocks.append({"type": "text", "text": "\n".join(lines)})
    content = last["content"]
    blocks.extend([{"type": "text", "text": content}] if isinstance(content, str) else content)
    return blocks


class _Process:
    def __init__(self, command: list[str], prompt_file: Path, model: str, effort: str, cwd: Path):
        args = [*command, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--include-partial-messages", "--system-prompt-file", str(prompt_file), "--tools", "",
                "--disallowedTools", "mcp__*", "--strict-mcp-config", "--setting-sources", "",
                "--no-session-persistence", "--max-turns", "1", "--disable-slash-commands",
                "--model", model, "--effort", effort]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     cwd=str(cwd), env=child_env(), creationflags=NO_WINDOW)
        self.stderr = []
        threading.Thread(target=self._drain_stderr, daemon=True).start()

    def _drain_stderr(self):
        for raw in self.proc.stderr:
            self.stderr = (self.stderr + [raw.decode("utf-8", "replace")])[-20:]

    def alive(self) -> bool:
        return self.proc.poll() is None

    def kill(self):
        if self.alive():
            try:
                self.proc.kill()
            except OSError:
                pass


class ClaudeCli:
    """Answers through `claude -p`, keeping one process started ahead for the next question."""

    def __init__(self, workdir: Path, command: list[str] | None = None):
        self.workdir = Path(workdir)
        self.command = command  # tests replace the program; normally the installed `claude`
        self.lock = threading.Lock()
        self.spare: tuple[tuple, _Process] | None = None

    def _prompt_file(self, system: str) -> tuple[str, Path]:
        text = system + HISTORY_NOTE
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        self.workdir.mkdir(parents=True, exist_ok=True)
        path = self.workdir / f"system-{digest}.txt"
        if not path.exists():
            temp = path.with_suffix(".tmp")
            temp.write_text(text, encoding="utf-8")
            temp.replace(path)
            self._clean(keep=path)
        return digest, path

    def _clean(self, keep: Path):
        cutoff = time.time() - 6 * 3600
        for old in self.workdir.glob("system-*.txt"):
            try:
                if old != keep and old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass

    def _start(self, system: str, model: str, effort: str) -> tuple[tuple, _Process]:
        exe = find_cli()
        if not self.command and not exe:
            raise CliError("Nie znaleziono programu Claude Code (claude). Zainstaluj go ze strony code.claude.com "
                           "albo przełącz w Ustawieniach dostęp do Claude na klucz API.")
        digest, path = self._prompt_file(system)
        return (digest, model, effort), _Process(self.command or [exe], path, model, effort, self.workdir)

    def _take(self, system: str, model: str, effort: str) -> _Process:
        digest = hashlib.sha256((system + HISTORY_NOTE).encode("utf-8")).hexdigest()[:16]
        with self.lock:
            spare, self.spare = self.spare, None
        if spare and spare[0] == (digest, model, effort) and spare[1].alive():
            return spare[1]
        if spare:
            spare[1].kill()
        return self._start(system, model, effort)[1]

    def prewarm(self, system: str, model: str, effort: str) -> None:
        """Starts the process for the next question in the background (blocking part runs in a thread)."""
        digest = hashlib.sha256((system + HISTORY_NOTE).encode("utf-8")).hexdigest()[:16]
        with self.lock:
            if self.spare and self.spare[0] == (digest, model, effort) and self.spare[1].alive():
                return
            old, self.spare = self.spare, None
        if old:
            old[1].kill()
        try:
            started = self._start(system, model, effort)
        except (CliError, OSError):
            return
        with self.lock:
            extra, self.spare = self.spare, started
        if extra:
            extra[1].kill()

    def close(self):
        with self.lock:
            spare, self.spare = self.spare, None
        if spare:
            spare[1].kill()

    async def stream(self, *, system: str, model: str, effort: str, messages: list[dict], on_text,
                     on_notice=None) -> str:
        loop = asyncio.get_running_loop()
        try:
            process = await asyncio.to_thread(self._take, system, model, effort)
        except OSError as exc:
            raise CliError(f"Nie udało się uruchomić Claude Code: {exc}") from exc
        # The next question gets a process that is already started.
        loop.run_in_executor(None, self.prewarm, system, model, effort)
        queue: asyncio.Queue = asyncio.Queue()
        line = json.dumps({"type": "user", "message": {"role": "user", "content": flatten(messages)}},
                          ensure_ascii=False) + "\n"

        def pump():
            try:
                process.proc.stdin.write(line.encode("utf-8"))
                process.proc.stdin.close()
                for raw in process.proc.stdout:
                    loop.call_soon_threadsafe(queue.put_nowait, raw)
            except (OSError, ValueError):
                pass
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        threading.Thread(target=pump, daemon=True).start()
        streamed, error, result = [], "", None
        deadline = loop.time() + ANSWER_TIMEOUT_SECONDS
        try:
            while True:
                raw = await asyncio.wait_for(queue.get(), max(1.0, deadline - loop.time()))
                if raw is None:
                    break
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                kind = event.get("type")
                if kind == "stream_event":
                    inner = event.get("event") or {}
                    delta = inner.get("delta") or {}
                    if inner.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                        streamed.append(delta.get("text", ""))
                        await on_text(delta.get("text", ""))
                elif kind == "assistant" and event.get("error"):
                    error = event["error"]
                elif kind == "system" and event.get("subtype") == "api_retry" and on_notice:
                    await on_notice(f"Claude Code ponawia zapytanie (próba {event.get('attempt', '?')}).")
                elif kind == "result":
                    result = event
        except asyncio.TimeoutError:
            process.kill()
            raise CliError("Claude Code nie odpowiedziało w ciągu 5 minut.") from None
        except asyncio.CancelledError:
            process.kill()
            raise
        finally:
            if process.alive():
                await asyncio.to_thread(_wait_or_kill, process)
        if result is None:
            detail = "".join(process.stderr).strip()[-300:]
            raise CliError("Claude Code zakończyło się bez odpowiedzi" + (f": {detail}" if detail else "."))
        text = str(result.get("result") or "")
        if result.get("is_error") or result.get("subtype") != "success":
            raise CliError(describe_error(error, text))
        if not streamed and text:
            await on_text(text)
            return text
        return "".join(streamed) or text


def _wait_or_kill(process: _Process):
    try:
        process.proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def describe_error(error: str, text: str) -> str:
    if error in ("authentication_failed", "oauth_org_not_allowed") or "auth login" in text:
        return LOGIN_HINT
    if error == "rate_limit":
        return f"Wykorzystany limit subskrypcji Claude: {text[:300]}"
    if error == "billing_error":
        return f"Problem z subskrypcją lub rozliczeniem Claude: {text[:300]}"
    return f"Claude Code: {text[:400] or error or 'nieznany błąd'}"
