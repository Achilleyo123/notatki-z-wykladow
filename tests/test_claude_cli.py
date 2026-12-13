import asyncio
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from lecture_app import claude_cli, main
from lecture_app.core import SessionStore
from lecture_app.settings import SettingsStore

FAKE = [sys.executable, str(Path(__file__).with_name("fake_claude.py"))]


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_flatten_keeps_history_as_text_and_the_newest_message_as_is():
    blocks = claude_cli.flatten([
        {"role": "user", "content": "Pierwsze pytanie"},
        {"role": "assistant", "content": "Pierwsza odpowiedź"},
        {"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                                  "data": "AAAA"}},
                                     {"type": "text", "text": "Co jest na zrzucie?"}]},
    ])
    assert blocks[0]["type"] == "text" and blocks[0]["text"].startswith("<conversation_so_far>")
    assert '<message role="assistant">\nPierwsza odpowiedź' in blocks[0]["text"]
    assert blocks[1]["type"] == "image" and blocks[2] == {"type": "text", "text": "Co jest na zrzucie?"}
    assert claude_cli.flatten([{"role": "user", "content": "Samo pytanie"}]) == [{"type": "text", "text": "Samo pytanie"}]


def test_stream_uses_subscription_without_api_key_and_starts_the_next_process(tmp_path, monkeypatch):
    record = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-must-not-be-used")
    cli = claude_cli.ClaudeCli(tmp_path / "cli", command=FAKE)
    seen = []

    async def on_text(text):
        seen.append(text)

    async def run():
        return await cli.stream(system="SYSTEM", model="claude-opus-5-5", effort="medium",
                                messages=[{"role": "user", "content": "Pytanie"}], on_text=on_text)

    try:
        assert asyncio.run(run()) == "**Odpowiedź**\nPB0 to wyjście."
        assert seen == ["**Odpowiedź**\n", "PB0 to wyjście."]
        call = records(record)[0]
        assert call["api_key"] is None  # an API key in the environment must never be billed instead
        args = call["args"]
        assert args[args.index("--model") + 1] == "claude-opus-5-5" and args[args.index("--effort") + 1] == "medium"
        assert args[args.index("--tools") + 1] == "" and "--no-session-persistence" in args
        assert call["system"].startswith("SYSTEM") and "<conversation_so_far>" in call["system"]
        assert call["input"]["message"]["content"] == [{"type": "text", "text": "Pytanie"}]
        for _ in range(100):  # the spare for the next question starts in the background
            if cli.spare:
                break
            asyncio.run(asyncio.sleep(0.05))
        assert cli.spare and cli.spare[1].alive()
    finally:
        cli.close()


def test_login_errors_point_to_claude_auth_login(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "auth")
    cli = claude_cli.ClaudeCli(tmp_path / "cli", command=FAKE)

    async def on_text(text):
        pass

    async def run():
        await cli.stream(system="S", model="claude-opus-5-5", effort="low",
                         messages=[{"role": "user", "content": "x"}], on_text=on_text)

    try:
        asyncio.run(run())
        raise AssertionError("expected CliError")
    except claude_cli.CliError as exc:
        assert "claude auth login" in str(exc)
    finally:
        cli.close()


def test_assist_with_subscription_needs_no_anthropic_key(tmp_path, monkeypatch):
    data = tmp_path / "data"
    record = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
    monkeypatch.setattr(main, "store", SessionStore(data))
    monkeypatch.setattr(main, "settings_store", SettingsStore(data / "config"))
    main.settings_store.update({"answer_provider": "claude_subscription"})
    monkeypatch.setattr(main, "get_anthropic_key", lambda: "")
    monkeypatch.setattr(main.codex_cli, "auth_status", lambda refresh=False: {"found": False})
    monkeypatch.setattr(main, "CLAUDE_CLI", claude_cli.ClaudeCli(data / "cli", command=FAKE))
    monkeypatch.setattr(main.claude_cli, "find_cli", lambda: "claude.exe")
    monkeypatch.setattr(main.claude_cli, "auth_status", lambda refresh=False: {"found": True, "logged_in": True,
                                                                              "method": "claude.ai", "subscription": True})
    client = TestClient(main.app)
    try:
        config = client.get("/api/config").json()
        assert config["answer_provider"] == "claude_subscription" and config["answer_ready"] is True
        assert config["claude_cli"]["subscription"] is True
        sid = client.post("/api/sessions", json={"title": "Lab"}).json()["id"]
        main.store.add_segment(sid, 12, "Dlaczego dioda jest na PB0?")
        response = client.post(f"/api/sessions/{sid}/assist", json={"mode": "live", "image": "/9j/4AAQSkZJRg=="})
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [e["type"] for e in events] == ["start", "delta", "delta", "done"] and events[-1]["status"] == "done"
        call = [r for r in records(record)][0]
        content = call["input"]["message"]["content"]
        assert content[0]["type"] == "image" and "Dlaczego dioda jest na PB0?" in content[1]["text"]
        assert "Jesteś asystentem studenta" in call["system"]
        turns = client.get(f"/api/sessions/{sid}/assistant").json()["turns"]
        assert turns[0]["answer"] == "**Odpowiedź**\nPB0 to wyjście."
    finally:
        main.CLAUDE_CLI.close()
