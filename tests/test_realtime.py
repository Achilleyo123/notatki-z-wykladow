import asyncio
import json
import struct

from fastapi.testclient import TestClient
from websockets.exceptions import WebSocketException

from lecture_app import main
from lecture_app.core import SessionStore
from lecture_app.settings import SettingsStore


SPEECH = struct.pack("<h", 5000) * 2400  # 100 ms at 24 kHz
QUIET_SPEECH = struct.pack("<h", 64) * 2400
SILENCE = b"\0\0" * 2400


class FakeOpenAI:
    def __init__(self, number, fail_first_append=False, fail_close=False):
        self.number = number
        self.events = asyncio.Queue()
        self.appends = 0
        self.commits = 0
        self.fail_first_append = fail_first_append
        self.fail_close = fail_close

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        if self.fail_close:
            raise OSError("Zerwano połączenie podczas zamykania")
        return None

    async def send(self, raw):
        event = json.loads(raw)
        if event["type"] == "session.update":
            assert event["session"]["audio"]["input"]["transcription"]["model"] == "gpt-live-transcribe"
            await self.events.put({"type": "session.updated"})
        elif event["type"] == "input_audio_buffer.append":
            if self.fail_first_append:
                self.fail_first_append = False
                raise OSError("Połączenie sieciowe zostało zerwane")
            self.appends += 1
        elif event["type"] == "input_audio_buffer.commit":
            self.commits += 1
            item_id = f"item-{self.number}-{self.commits}"
            await self.events.put({"type": "input_audio_buffer.committed", "item_id": item_id})
            await self.events.put({"type": "conversation.item.input_audio_transcription.completed",
                                   "item_id": item_id, "transcript": f"Część {self.number}.{self.commits}."})

    async def recv(self):
        return json.dumps(await self.events.get())

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.recv()


class FakeOpenAIService:
    def __init__(self, fail_first_append=False, fail_next_connections=0, fail_close=False,
                 connect_error=OSError):
        self.connections = []
        self.fail_first_append = fail_first_append
        self.fail_next_connections = fail_next_connections
        self.fail_close = fail_close
        self.connect_error = connect_error

    def connect(self, *args, **kwargs):
        if self.connections and self.fail_next_connections:
            self.fail_next_connections -= 1
            raise self.connect_error("Nowe połączenie chwilowo niedostępne")
        connection = FakeOpenAI(len(self.connections) + 1,
                                self.fail_first_append and not self.connections,
                                self.fail_close and not self.connections)
        self.connections.append(connection)
        return connection


def setup_app(tmp_path, monkeypatch, pause_seconds=90, fail_first_append=False,
              fail_next_connections=0, fail_close=False, connect_error=OSError):
    service = FakeOpenAIService(fail_first_append, fail_next_connections, fail_close,
                                connect_error)
    monkeypatch.setattr(main, "store", SessionStore(tmp_path))
    settings = SettingsStore(tmp_path / "config")
    settings.update({"silence_pause_seconds": pause_seconds})
    monkeypatch.setattr(main, "settings_store", settings)
    monkeypatch.setattr(main.websockets, "connect", service.connect)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    client = TestClient(main.app)
    session_id = client.post("/api/sessions", json={"title": "Próba"}).json()["id"]
    return client, session_id, service


def receive_until_stopped(ws):
    messages = []
    while True:
        message = ws.receive_json()
        messages.append(message)
        if message["type"] == "stopped":
            return messages


def test_realtime_bridge_saves_timestamped_segment(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        messages = receive_until_stopped(ws)
    assert any(message["type"] == "segment" for message in messages)
    assert sum(connection.appends for connection in service.connections) == 1
    item = main.store.load(session_id)
    assert item["segments"] == [{"time": 0.1, "text": "Część 1.1."}]
    assert "[00:00:00] Część 1.1." in next(tmp_path.glob("*.txt")).read_text(encoding="utf-8-sig")
    assert not list(tmp_path.glob("*.webm"))


def test_silence_pauses_and_speech_resumes_same_lecture(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch, pause_seconds=15)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        for _ in range(151):
            ws.send_bytes(SILENCE)
        ws.send_bytes(QUIET_SPEECH)
        ws.send_text("stop")
        messages = receive_until_stopped(ws)
    assert any(message["type"] == "paused" for message in messages)
    assert len(service.connections) == 2
    assert sum(connection.appends for connection in service.connections) < 30
    segments = main.store.load(session_id)["segments"]
    assert len(segments) == 2
    assert segments[0]["time"] < 1
    assert segments[1]["time"] > 15
    assert len(list(tmp_path.glob("*.txt"))) == 1


def test_connection_rotates_before_limit_without_splitting_lecture(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "ROLLOVER_SECONDS", 0.25, raising=False)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        for _ in range(5):
            ws.send_bytes(SPEECH)
        ws.send_text("stop")
        receive_until_stopped(ws)
    assert len(service.connections) >= 2
    assert sum(connection.appends for connection in service.connections) == 5
    segments = main.store.load(session_id)["segments"]
    assert [segment["time"] for segment in segments] == sorted(segment["time"] for segment in segments)
    assert len(list(tmp_path.glob("*.txt"))) == 1


def test_transient_connection_failure_retries_without_ending_lecture(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch, fail_first_append=True)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        messages = receive_until_stopped(ws)
    assert any(message["type"] == "reconnecting" for message in messages)
    assert len(service.connections) == 2
    assert main.store.load(session_id)["segments"] == [{"time": 0.1, "text": "Część 2.1."}]


def test_failed_early_rotation_keeps_healthy_connection(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch, fail_next_connections=3)
    monkeypatch.setattr(main, "ROLLOVER_SECONDS", 0.15)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        messages = receive_until_stopped(ws)
    assert len(service.connections) == 1
    assert sum(connection.appends for connection in service.connections) == 2
    assert any(message["type"] == "warning" for message in messages)
    assert main.store.load(session_id)["segments"][-1]["time"] == 0.2


def test_failed_reconnect_keeps_browser_session_and_replays_short_audio_gap(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch, fail_first_append=True,
                                            fail_next_connections=3)
    monkeypatch.setattr("lecture_app.realtime.RECONNECT_DELAY_SECONDS", 0, raising=False)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        messages = receive_until_stopped(ws)
    assert any(message["type"] == "reconnecting" for message in messages)
    assert len(service.connections) == 2
    assert [segment["time"] for segment in main.store.load(session_id)["segments"]] == [0.2]
    assert service.connections[-1].appends == 2
    events = (tmp_path / "transcription-events.jsonl").read_text(encoding="utf-8")
    assert "upstream_lost" in events
    assert "upstream_resumed" in events


def test_browser_disconnect_records_reason(tmp_path, monkeypatch):
    client, session_id, _ = setup_app(tmp_path, monkeypatch)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
    events = (tmp_path / "transcription-events.jsonl").read_text(encoding="utf-8")
    assert "browser_disconnected" in events


def test_broken_close_during_reconnect_does_not_end_lecture(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch, fail_first_append=True,
                                            fail_close=True)
    monkeypatch.setattr("lecture_app.realtime.RECONNECT_DELAY_SECONDS", 0)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        messages = receive_until_stopped(ws)
    assert any(message["type"] == "reconnecting" for message in messages)
    assert len(service.connections) == 2
    assert service.connections[-1].appends == 2


def test_capture_track_end_is_logged_separately_from_user_stop(tmp_path, monkeypatch):
    client, session_id, _ = setup_app(tmp_path, monkeypatch)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_text("stop:capture_ended")
        receive_until_stopped(ws)
    events = (tmp_path / "transcription-events.jsonl").read_text(encoding="utf-8")
    assert "capture_ended" in events
    assert "user_stopped" not in events


def test_realtime_handshake_error_retries_without_ending_lecture(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch, fail_first_append=True,
                                            fail_next_connections=3,
                                            connect_error=WebSocketException)
    monkeypatch.setattr("lecture_app.realtime.RECONNECT_DELAY_SECONDS", 0)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        receive_until_stopped(ws)
    assert len(service.connections) == 2
    assert service.connections[-1].appends == 2


def test_audio_buffer_overflow_warns_once_per_outage(tmp_path, monkeypatch):
    client, session_id, _ = setup_app(tmp_path, monkeypatch, fail_first_append=True,
                                      fail_next_connections=6)
    monkeypatch.setattr("lecture_app.realtime.MAX_BUFFER_BYTES", len(SPEECH) * 2)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        for _ in range(6):
            ws.send_bytes(SPEECH)
        ws.send_text("stop")
        receive_until_stopped(ws)
    events = (tmp_path / "transcription-events.jsonl").read_text(encoding="utf-8")
    assert events.count('"event": "audio_buffer_overflow"') == 1


def test_resumed_capture_continues_after_earlier_audio(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        receive_until_stopped(ws)
    first = main.store.load(session_id)
    assert first["status"] == "stopped"
    assert first["audio_seconds"] == 0.1
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["resumed_at"] == 1.1
        assert main.store.load(session_id)["status"] == "recording"
        ws.send_bytes(SPEECH)
        ws.send_text("stop")
        receive_until_stopped(ws)
    times = [segment["time"] for segment in main.store.load(session_id)["segments"]]
    assert times == [0.1, 1.2]


def test_same_session_cannot_be_captured_twice_and_others_are_reported(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    other_id = client.post("/api/sessions", json={"title": "Druga"}).json()["id"]
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["other_active"] == 0
        with client.websocket_connect(f"/ws/{session_id}") as duplicate:
            message = duplicate.receive_json()
            assert message["type"] == "error"
            assert "innej karcie" in message["message"]
        with client.websocket_connect(f"/ws/{other_id}") as other:
            assert other.receive_json()["other_active"] == 1
            other.send_text("stop")
            receive_until_stopped(other)
        ws.send_text("stop")
        receive_until_stopped(ws)
    assert main.ACTIVE_SESSIONS == {}


def test_client_diagnostics_are_logged_without_unknown_events(tmp_path, monkeypatch):
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_text('event:source:{"surface":"browser"}')
        ws.send_text("event:long_silence:5")
        ws.send_text("event:something_else:x")
        ws.send_text("stop")
        receive_until_stopped(ws)
    log = (tmp_path / "transcription-events.jsonl").read_text(encoding="utf-8")
    assert '"client_source"' in log and '"browser' in log
    assert '"client_long_silence"' in log
    assert "something_else" not in log


def test_resume_waits_for_a_dropped_connection_instead_of_refusing(tmp_path, monkeypatch):
    import types
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    finished = asyncio.Event()
    finished.set()  # the dropped connection has just saved its last fragment
    monkeypatch.setitem(main.ACTIVE_SESSIONS, session_id,
                        {"bridge": types.SimpleNamespace(browser_gone=True), "done": finished})
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        assert ws.receive_json()["type"] == "waiting"
        assert ws.receive_json()["type"] == "ready"
        ws.send_text("stop")
        receive_until_stopped(ws)
    assert session_id not in main.ACTIVE_SESSIONS


def test_live_connection_in_another_tab_is_still_refused(tmp_path, monkeypatch):
    import types
    client, session_id, service = setup_app(tmp_path, monkeypatch)
    monkeypatch.setitem(main.ACTIVE_SESSIONS, session_id,
                        {"bridge": types.SimpleNamespace(browser_gone=False), "done": asyncio.Event()})
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        message = ws.receive_json()
    assert message["type"] == "error" and "innej karcie" in message["message"]
