from fastapi.testclient import TestClient

from lecture_app import main
from lecture_app.core import SessionStore
from lecture_app.settings import SettingsStore


def test_session_lifecycle_exports_only_transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", SessionStore(tmp_path))
    monkeypatch.setattr(main, "DATA", tmp_path)
    client = TestClient(main.app)
    assert client.get("/").status_code == 200
    item = client.post("/api/sessions", json={"title": "Próba"}).json()
    session_id = item["id"]
    assert set(item) == {"id", "title", "created_at", "status", "segments"}
    assert client.get(f"/api/sessions/{session_id}").json()["title"] == "Próba"
    main.store.add_segment(session_id, 65, "Treść wykładu")
    result = client.get(f"/api/sessions/{session_id}/text")
    assert result.status_code == 200
    assert "[00:01:05] Treść wykładu" in result.content.decode("utf-8-sig")
    assert not list(tmp_path.glob("*.webm"))
    for endpoint in ("audio", "draft", "finish", "ask"):
        assert client.post(f"/api/sessions/{session_id}/{endpoint}").status_code == 404
    assert client.delete(f"/api/sessions/{session_id}").status_code == 200
    assert not list(tmp_path.glob("*.txt"))
    assert client.get(f"/api/sessions/{session_id}").status_code == 404


def test_gui_settings_endpoint_never_returns_key(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings_store", SettingsStore(tmp_path))
    saved = []
    monkeypatch.setattr(main, "save_api_key", lambda key: saved.append(key))
    monkeypatch.setattr(main, "get_api_key", lambda: "sk-private" if saved else "")
    client = TestClient(main.app)
    result = client.put("/api/config", json={"api_key": "sk-private", "transcription_model": "gpt-transcribe"})
    assert result.status_code == 200
    assert result.json()["transcription_model"] == "gpt-transcribe"
    assert result.json()["key_ready"] is True
    assert "sk-private" not in str(result.json())
    assert "sk-private" not in (tmp_path / "settings.json").read_text(encoding="utf-8")
    assert saved == ["sk-private"]
    assert client.put("/api/config", json={"draft_model": "gpt-6-luna"}).status_code == 400


def test_browser_only_offers_transcription_and_does_not_record_audio():
    client = TestClient(main.app)
    html = client.get("/").text
    script = client.get("/static/app.js").text
    assert 'id="transcription-model"' in html
    for removed in ("draft-model", "final-model", "chat-model", "draft-interval", "audio-box", "Fiszki", "Pytania egzaminacyjne"):
        assert removed not in html
    for removed in ("MediaRecorder", "/draft", "/finish", "/api/sessions/${state.session.id}/audio", "/ask"):
        assert removed not in script


def test_pause_setting_is_exposed_in_gui_and_config_api(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings_store", SettingsStore(tmp_path))
    client = TestClient(main.app)
    assert client.get("/api/config").json()["silence_pause_seconds"] == 90
    assert 'id="silence-pause-seconds"' in client.get("/").text
    updated = client.put("/api/config", json={"silence_pause_seconds": 180})
    assert updated.status_code == 200
    assert updated.json()["silence_pause_seconds"] == 180
    assert SettingsStore(tmp_path).load()["silence_pause_seconds"] == 180


def test_browser_assets_request_fresh_content_after_updates():
    client = TestClient(main.app)
    for path in ("/", "/static/app.js", "/static/style.css"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
    html = client.get("/").text
    assert "/static/app.js?v=" in html
