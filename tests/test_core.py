import json
from pathlib import Path

import pytest

from lecture_app.core import SessionStore


def test_store_create_append_delete(tmp_path):
    store = SessionStore(tmp_path)
    session = store.create("Algebra <I>")
    assert session["title"] == "Algebra <I>"
    store.add_segment(session["id"], 12.4, "Macierze")
    assert store.load(session["id"])["segments"] == [{"time": 12.4, "text": "Macierze"}]
    assert len(store.list()) == 1
    store.delete(session["id"])
    assert store.list() == []
    with pytest.raises(FileNotFoundError):
        store.load(session["id"])


def test_session_has_transcript_only_text_export_and_delete_removes_it(tmp_path):
    store = SessionStore(tmp_path)
    session = store.create("Wykład: macierze / ćwiczenia")
    store.add_segment(session["id"], 12.4, "Wyznacznik macierzy")
    store.update(session["id"], status="stopped")
    exports = list(tmp_path.glob("*.txt"))
    assert len(exports) == 1
    assert "Wykład_ macierze _ ćwiczenia" in exports[0].name
    content = exports[0].read_text(encoding="utf-8-sig")
    assert "[00:00:12] Wyznacznik macierzy" in content
    assert "Fiszki" not in content
    assert "Pytania egzaminacyjne" not in content
    store.delete(session["id"])
    assert not exports[0].exists()


def test_existing_json_gets_text_export_on_store_start(tmp_path):
    store = SessionStore(tmp_path)
    session = store.create("Stary wykład")
    store.add_segment(session["id"], 65, "Wprowadzenie")
    next(tmp_path.glob("*.txt")).unlink()

    SessionStore(tmp_path)

    content = next(tmp_path.glob("*.txt")).read_text(encoding="utf-8-sig")
    assert "[00:01:05] Wprowadzenie" in content


def test_existing_text_export_is_not_overwritten_on_store_start(tmp_path):
    store = SessionStore(tmp_path)
    session = store.create("Poprawiany wykład")
    export = next(tmp_path.glob("*.txt"))
    export.write_text("Moje poprawki transkrypcji", encoding="utf-8")

    SessionStore(tmp_path)

    assert export.read_text(encoding="utf-8") == "Moje poprawki transkrypcji"
    assert store.load(session["id"])["title"] == "Poprawiany wykład"


def test_store_rejects_invalid_id(tmp_path):
    store = SessionStore(tmp_path)
    with pytest.raises(ValueError):
        store.load("../../secret")


def test_late_transcript_from_previous_connection_keeps_chronological_order(tmp_path):
    store = SessionStore(tmp_path)
    session = store.create("Długi wykład")
    store.add_segment(session["id"], 120.0, "Drugi fragment")
    store.add_segment(session["id"], 60.0, "Pierwszy fragment")
    assert [part["text"] for part in store.load(session["id"])["segments"]] == [
        "Pierwszy fragment", "Drugi fragment"
    ]
    content = next(tmp_path.glob("*.txt")).read_text(encoding="utf-8-sig")
    assert content.index("Pierwszy fragment") < content.index("Drugi fragment")


def test_connection_events_are_recorded_without_lecture_content(tmp_path):
    store = SessionStore(tmp_path)
    session = store.create("Prywatny wykład")
    store.add_segment(session["id"], 12, "Poufna transkrypcja")
    store.log_event(session["id"], "upstream_lost", "ConnectionClosed")
    event = json.loads((tmp_path / "transcription-events.jsonl").read_text(encoding="utf-8"))
    assert event["session_id"] == session["id"]
    assert event["event"] == "upstream_lost"
    assert event["reason"] == "ConnectionClosed"
    assert "Poufna transkrypcja" not in str(event)


def test_diagnostic_write_failure_does_not_interrupt_transcription(tmp_path, monkeypatch):
    store = SessionStore(tmp_path)
    session = store.create("Wykład")
    original_open = Path.open

    def broken_log(path, *args, **kwargs):
        if path.name == "transcription-events.jsonl":
            raise PermissionError("Log jest zablokowany")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", broken_log)
    store.log_event(session["id"], "upstream_lost")
    store.add_segment(session["id"], 1, "Wykład trwa")
    assert len(store.load(session["id"])["segments"]) == 1
