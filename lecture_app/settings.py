"""Local preferences and Windows credential storage."""

import json
import os
import re
import threading
from pathlib import Path

import keyring


SERVICE = "Pomysly-Notatki-z-wykladow"
ACCOUNT = "OpenAI API key"
ANTHROPIC_ACCOUNT = "Anthropic API key"
# The interview assistant stores the same Anthropic key; reuse it so it does not have to be pasted twice.
SHARED_ANTHROPIC_SERVICE = "Pomysly-Asystent-rekrutacyjny"
SHARED_SETTINGS = Path(__file__).resolve().parents[2] / "Asystent rekrutacyjny" / "data" / "config" / "settings.json"

# Where hints come from. Both API options bill per request; both subscription options start the provider's own
# program on this computer (Codex / Claude Code), signed in by the user to their own plan, for personal use.
PROVIDERS = ("openai_api", "anthropic_api", "chatgpt_subscription", "claude_subscription")
OPENAI_PROVIDERS = ("openai_api", "chatgpt_subscription")

MODEL_OPTIONS = {
    "answer_provider": {
        "openai_api": "OpenAI API — ten sam klucz co transkrypcja (polecany, płatne za zapytanie)",
        "anthropic_api": "Claude — klucz Anthropic API (płatne za zapytanie)",
        "chatgpt_subscription": "Subskrypcja ChatGPT — przez Codex na tym komputerze",
        "claude_subscription": "Subskrypcja Claude — przez Claude Code na tym komputerze",
    },
    "transcription_model": {
        "gpt-live-transcribe": "GPT Live Transcribe — polecany, tekst na żywo",
        "gpt-transcribe": "GPT Transcribe — tekst po zatwierdzeniu fragmentu",
    },
    "openai_model": {
        "gpt-6.2-sol": "GPT-6.2 Sol — dobra jakość, szybki (polecany)",
        "gpt-6.3-astra": "GPT-6.3 Astra — najlepsza jakość, droższy i wolniejszy",
        "gpt-6-luna": "GPT-6 Luna — najtańszy i najszybszy, prostsze odpowiedzi",
    },
    "answer_model": {
        "claude-opus-5-5": "Claude Opus 5.5 — najlepsza jakość (polecany)",
        "claude-sonnet-5-5": "Claude Sonnet 5.5 — szybszy, tańszy",
    },
    "live_effort": {
        "low": "low — najszybciej",
        "medium": "medium — dokładniej (polecany na zajęciach)",
        "high": "high — najdokładniej, najwolniej",
    },
}

DEFAULTS = {
    "answer_provider": "openai_api",
    "transcription_model": "gpt-live-transcribe",
    "silence_pause_seconds": 90,
    "openai_model": "gpt-6.2-sol",
    "answer_model": "claude-opus-5-5",
    "live_effort": "medium",
    "anthropic_workspace_id": "",
    "subject_dir": "",
    "focus_dir": "",
}


def legacy_provider(stored: dict) -> str:
    """Settings saved before the provider choice: they could only use Claude, by subscription by default."""
    return "anthropic_api" if stored.get("claude_access") == "api" else "claude_subscription"


class SettingsStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "settings.json"
        self.lock = threading.RLock()

    def load(self) -> dict:
        with self.lock:
            if not self.path.exists():
                return DEFAULTS.copy()
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            result = {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}
            if "answer_provider" not in stored:
                result["answer_provider"] = legacy_provider(stored)
            return result

    def update(self, changes: dict) -> dict:
        if not isinstance(changes, dict) or any(k not in DEFAULTS for k in changes):
            raise ValueError("Nieznane ustawienie")
        with self.lock:
            result = {**self.load(), **changes}
            for name, choices in MODEL_OPTIONS.items():
                if result[name] not in choices:
                    raise ValueError(f"Nieobsługiwany model: {name}")
            pause = result["silence_pause_seconds"]
            if type(pause) is not int or (pause != 0 and not 15 <= pause <= 3600):
                raise ValueError("Pauza po ciszy musi wynosić 15–3600 sekund albo 0 (wyłączona)")
            workspace = result["anthropic_workspace_id"]
            if not isinstance(workspace, str) or not re.fullmatch(r"[A-Za-z0-9_-]{0,100}", workspace.strip()):
                raise ValueError("ID workspace'u Anthropic może zawierać tylko litery, cyfry, _ i -")
            result["anthropic_workspace_id"] = workspace.strip()
            for name in ("subject_dir", "focus_dir"):
                if not isinstance(result[name], str) or len(result[name]) > 500:
                    raise ValueError("Nieprawidłowa ścieżka folderu")
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(self.path)
            return result


def get_api_key() -> str:
    try:
        saved = keyring.get_password(SERVICE, ACCOUNT)
    except keyring.errors.KeyringError:
        saved = None
    return (saved or os.getenv("OPENAI_API_KEY", "")).strip()


def save_api_key(value: str) -> None:
    clean = value.strip()
    if not clean:
        raise ValueError("Wklej klucz API")
    try:
        keyring.set_password(SERVICE, ACCOUNT, clean)
    except keyring.errors.KeyringError as exc:
        raise RuntimeError("Nie udało się zapisać klucza w magazynie poświadczeń Windows") from exc


def delete_api_key() -> None:
    try:
        keyring.delete_password(SERVICE, ACCOUNT)
    except keyring.errors.PasswordDeleteError:
        pass


def get_anthropic_key() -> str:
    """Own key first, then the one saved in the interview assistant, then ANTHROPIC_API_KEY."""
    for service in (SERVICE, SHARED_ANTHROPIC_SERVICE):
        try:
            saved = keyring.get_password(service, ANTHROPIC_ACCOUNT)
        except keyring.errors.KeyringError:
            saved = None
        if saved and saved.strip():
            return saved.strip()
    return os.getenv("ANTHROPIC_API_KEY", "").strip()


def save_anthropic_key(value: str) -> None:
    clean = value.strip()
    if not clean:
        raise ValueError("Wklej klucz Anthropic API")
    try:
        keyring.set_password(SERVICE, ANTHROPIC_ACCOUNT, clean)
    except keyring.errors.KeyringError as exc:
        raise RuntimeError("Nie udało się zapisać klucza w magazynie poświadczeń Windows") from exc


def anthropic_workspace(settings: dict) -> str:
    """Workspace ID from these settings or, when empty, from the interview assistant."""
    if settings.get("anthropic_workspace_id"):
        return settings["anthropic_workspace_id"]
    try:
        shared = json.loads(SHARED_SETTINGS.read_text(encoding="utf-8")).get("anthropic_workspace_id", "")
    except (OSError, ValueError, AttributeError):
        return ""
    if isinstance(shared, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", shared.strip()):
        return shared.strip()
    return ""
