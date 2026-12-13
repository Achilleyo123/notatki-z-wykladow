import asyncio
import json
import sys
from pathlib import Path

import httpx2 as httpx  # the HTTP library the OpenAI SDK uses
import openai
import pytest
from fastapi.testclient import TestClient

from lecture_app import assistant, codex_cli, main
from lecture_app.core import SessionStore
from lecture_app.settings import SettingsStore


FAKE_CODEX = [sys.executable, str(Path(__file__).with_name("fake_codex.py"))]


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_new_install_uses_openai_api_and_old_settings_keep_their_claude_choice(tmp_path):
    fresh = SettingsStore(tmp_path / "fresh")
    assert fresh.load()["answer_provider"] == "openai_api" and fresh.load()["openai_model"] == "gpt-6.2-sol"
    for stored, expected in (({"answer_model": "claude-opus-5-5"}, "claude_subscription"),
                             ({"claude_access": "subscription"}, "claude_subscription"),
                             ({"claude_access": "api"}, "anthropic_api"),
                             ({"claude_access": "api", "answer_provider": "chatgpt_subscription"}, "chatgpt_subscription")):
        folder = tmp_path / str(len(list(tmp_path.iterdir())))
        folder.mkdir()
        (folder / "settings.json").write_text(json.dumps(stored), encoding="utf-8")
        settings = SettingsStore(folder)
        assert settings.load()["answer_provider"] == expected
        assert settings.update({"live_effort": "low"})["answer_provider"] == expected  # saved from now on
        assert "claude_access" not in json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        fresh.update({"answer_provider": "gemini"})


def test_parse_events_takes_the_final_answer_and_reports_failures():
    lines = [{"type": "item.completed", "item": {"type": "error", "message": "metadata warning"}},
             {"type": "item.completed", "item": {"type": "agent_message", "text": "szkic", "phase": "commentary"}},
             {"type": "item.completed", "item": {"type": "agent_message", "text": "wynik", "phase": "final_answer"}}]
    assert codex_cli.parse_events("\n".join(map(json.dumps, lines))) == ("wynik", "")
    failed = [{"type": "turn.failed", "error": {"message": "boom"}}]
    assert codex_cli.parse_events("nie json\n" + json.dumps(failed[0])) == ("", "boom")


def test_codex_runs_read_only_with_own_instructions_and_drops_api_keys(tmp_path, monkeypatch):
    record = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CODEX_RECORD", str(record))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("CODEX_API_KEY", "sk-should-not-leak")
    cli = codex_cli.CodexCli(tmp_path / "codex", command=FAKE_CODEX)
    messages = [{"role": "user", "content": "pierwsze"}, {"role": "assistant", "content": "A1"},
                {"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                                          "data": "/9j/4AAQ"}},
                                             {"type": "text", "text": "Co robi sbi?"}]}]
    seen = []

    async def on_text(text):
        seen.append(text)

    async def on_notice(message):
        raise AssertionError(message)

    answer = asyncio.run(cli.stream(system="SYSTEM PROMPT", model="gpt-6.2-sol", effort="low", messages=messages,
                                    on_text=on_text, on_notice=on_notice))
    assert answer == "**Odpowiedź:** sbi ustawia bit." and seen == [answer]
    call = records(record)[0]
    args = call["args"]
    assert args[:2] == ["exec", "--json"] and args[-1] == "-"
    for flag in ("--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"):
        assert flag in args
    assert args[args.index("--sandbox") + 1] == "read-only" and args[args.index("-m") + 1] == "gpt-6.2-sol"
    assert 'model_reasoning_effort="low"' in args and 'web_search="disabled"' in args
    assert call["system"].startswith("SYSTEM PROMPT") and "<conversation_so_far>" in call["prompt"]
    assert "Co robi sbi?" in call["prompt"] and call["images"] == [True] and call["image_bytes"] == ["ffd8ffe00010"]
    assert call["api_key"] == "" and call["codex_key"] == ""
    assert not list((tmp_path / "codex" / "shots").iterdir())  # the screenshot is not kept on disk


@pytest.mark.parametrize("mode, text", [("auth", "codex login"), ("model", "nie jest dostępny w Twoim planie")])
def test_codex_errors_are_explained(tmp_path, monkeypatch, mode, text):
    monkeypatch.setenv("FAKE_CODEX_RECORD", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("FAKE_CODEX_MODE", mode)
    cli = codex_cli.CodexCli(tmp_path / "codex", command=FAKE_CODEX)

    async def ignore(_):
        pass

    with pytest.raises(codex_cli.CliError, match=text):
        asyncio.run(cli.stream(system="S", model="", effort="low", messages=[{"role": "user", "content": "x"}],
                               on_text=ignore, on_notice=ignore))


def sse(*events: dict) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events).encode()


def openai_with(handler) -> openai.AsyncOpenAI:
    return openai.AsyncOpenAI(api_key="sk-test", max_retries=0,
                              http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def new_app(tmp_path, monkeypatch, provider: str) -> TestClient:
    data = tmp_path / "data"
    monkeypatch.setattr(main, "store", SessionStore(data))
    monkeypatch.setattr(main, "settings_store", SettingsStore(data / "config"))
    main.settings_store.update({"answer_provider": provider})
    monkeypatch.setattr(main.claude_cli, "auth_status", lambda refresh=False: {"found": False})
    monkeypatch.setattr(main.codex_cli, "auth_status", lambda refresh=False: {"found": True, "logged_in": True,
                                                                             "method": "chatgpt", "subscription": True})
    return TestClient(main.app)


def test_assist_through_openai_api_uses_the_transcription_key(tmp_path, monkeypatch):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.headers["authorization"], json.loads(request.content)))
        body = sse({"type": "response.output_text.delta", "item_id": "m", "output_index": 0, "content_index": 0,
                    "delta": "Pytanie: ", "logprobs": [], "sequence_number": 1},
                   {"type": "response.output_text.delta", "item_id": "m", "output_index": 0, "content_index": 0,
                    "delta": "co robi sbi?", "logprobs": [], "sequence_number": 2},
                   {"type": "response.completed", "sequence_number": 3,
                    "response": {"id": "r", "object": "response", "created_at": 1, "model": "gpt-6.2-sol",
                                 "status": "completed", "output": [], "parallel_tool_calls": True,
                                 "tool_choice": "auto", "tools": []}})
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    client = new_app(tmp_path, monkeypatch, "openai_api")
    monkeypatch.setattr(main, "get_api_key", lambda: "sk-transcription")
    keys = []
    monkeypatch.setattr(main.assistant, "make_openai_client", lambda key: keys.append(key) or openai_with(handler))
    config = client.get("/api/config").json()
    assert config["answer_provider"] == "openai_api" and config["answer_ready"] is True
    sid = client.post("/api/sessions", json={"title": "Lab"}).json()["id"]
    main.store.add_segment(sid, 5, "Co robi sbi?")
    response = client.post(f"/api/sessions/{sid}/assist", json={"mode": "group", "image": "/9j/4AAQ"})
    events = [json.loads(line) for line in response.text.splitlines()]
    assert [e["type"] for e in events] == ["start", "delta", "delta", "done"] and events[-1]["status"] == "done"
    assert events[0]["turn"]["model"] == "gpt-6.2-sol" and keys == ["sk-transcription"]
    _, body = requests[0]
    assert body["model"] == "gpt-6.2-sol" and body["reasoning"] == {"effort": "medium"} and body["store"] is False
    assert body["stream"] is True and body["max_output_tokens"] == assistant.MAX_TOKENS["group"] * 2
    assert body["input"][0]["role"] == "developer" and "Jesteś asystentem studenta" in body["input"][0]["content"]
    image, text = body["input"][-1]["content"]
    assert image == {"type": "input_image", "detail": "auto", "image_url": "data:image/jpeg;base64,/9j/4AAQ"}
    assert text["type"] == "input_text" and "Co robi sbi?" in text["text"]
    assert main.store.load(sid)["assistant"][0]["answer"] == "Pytanie: co robi sbi?"


def test_assist_through_openai_api_needs_the_openai_key(tmp_path, monkeypatch):
    client = new_app(tmp_path, monkeypatch, "openai_api")
    monkeypatch.setattr(main, "get_api_key", lambda: "")
    sid = client.post("/api/sessions", json={"title": "Lab"}).json()["id"]
    response = client.post(f"/api/sessions/{sid}/assist", json={"mode": "live"})
    assert response.status_code == 400 and "klucz OpenAI" in response.json()["detail"]


def test_assist_through_chatgpt_subscription(tmp_path, monkeypatch):
    record = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CODEX_RECORD", str(record))
    client = new_app(tmp_path, monkeypatch, "chatgpt_subscription")
    monkeypatch.setattr(main, "get_api_key", lambda: "")   # no API key needed at all
    monkeypatch.setattr(main.codex_cli, "find_cli", lambda: "codex.exe")
    monkeypatch.setattr(main, "CODEX_CLI", codex_cli.CodexCli(tmp_path / "codex", command=FAKE_CODEX))
    main.settings_store.update({"openai_model": "gpt-6.3-astra", "live_effort": "high"})
    config = client.get("/api/config").json()
    assert config["answer_ready"] is True and config["codex_cli"]["subscription"] is True
    sid = client.post("/api/sessions", json={"title": "Lab"}).json()["id"]
    main.store.add_segment(sid, 5, "Dlaczego PB0?")
    events = [json.loads(line) for line in
              client.post(f"/api/sessions/{sid}/assist", json={"mode": "live"}).text.splitlines()]
    assert [e["type"] for e in events] == ["start", "delta", "done"] and events[0]["turn"]["model"] == "gpt-6.3-astra"
    args = records(record)[0]["args"]
    assert args[args.index("-m") + 1] == "gpt-6.3-astra" and 'model_reasoning_effort="high"' in args
    assert main.store.load(sid)["assistant"][0]["answer"] == "**Odpowiedź:** sbi ustawia bit."
