import json
import os
import time
import zipfile
from types import SimpleNamespace

from fastapi.testclient import TestClient

from lecture_app import assistant, main
from lecture_app.core import SessionStore
from lecture_app.materials import load_materials, read_document
from lecture_app.settings import SettingsStore


def make_pptx(path, slides):
    with zipfile.ZipFile(path, "w") as archive:
        for number, text in enumerate(slides, 1):
            archive.writestr(f"ppt/slides/slide{number}.xml", f"<p:sld><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:sld>")


def course(tmp_path):
    subject = tmp_path / "OiAK"
    lab = subject / "Laboratorium 1"
    (lab / "Kody").mkdir(parents=True)
    (lab / "Projekty" / "cw1" / "Debug").mkdir(parents=True)
    (subject / "Narzedzia" / "SimulIDE").mkdir(parents=True)
    (subject / "Wyklady").mkdir()
    (lab / "Przewodnik.md").write_text("# Lab 1\nATmega328P, PB0", encoding="utf-8")
    (lab / "Kody" / "cw1.asm").write_text("sbi DDRB, 0\nsbi PORTB, 0", encoding="utf-8")
    (lab / "Projekty" / "cw1" / "Debug" / "cw1.lss").write_text("build output", encoding="utf-8")
    (lab / "Labki [15ccd936].txt").write_text("stara wersja", encoding="utf-8")
    newer = lab / "Labki [15ccd936] (finalny).txt"
    newer.write_text("[00:01:00] finalna transkrypcja", encoding="utf-8")
    os.utime(newer, (time.time() + 60, time.time() + 60))
    (lab / "instrukcja.docx").write_bytes(b"\xd0\xcf\x11\xe0 encrypted office file")
    (subject / "Narzedzia" / "SimulIDE" / "readme.txt").write_text("emulator docs", encoding="utf-8")
    make_pptx(subject / "Wyklady" / "wyklad1.pptx", ["Architektura von Neumanna", "Rejestry"])
    return subject, lab


def test_materials_put_current_class_first_and_skip_tools(tmp_path):
    subject, lab = course(tmp_path)
    materials = load_materials(str(subject), str(lab))
    paths = [f["path"] for f in materials["files"]]
    assert paths[0] == "Laboratorium 1/Przewodnik.md"
    assert {f["group"] for f in materials["files"] if f["path"].startswith("Laboratorium 1/")} == {"focus"}
    assert "Laboratorium 1/Kody/cw1.asm" in paths
    assert "OiAK/Wyklady/wyklad1.pptx" in paths
    assert not any("Narzedzia" in p or "Debug" in p for p in paths)
    assert "Laboratorium 1/Labki [15ccd936] (finalny).txt" in paths
    assert "Laboratorium 1/Labki [15ccd936].txt" not in paths
    assert sum("Laboratorium 1" in p for p in paths) == 3  # lab files are not repeated in the subject group
    assert materials["skipped"] == [{"path": "Laboratorium 1/instrukcja.docx",
                                     "reason": "plik zaszyfrowany albo uszkodzony"}]
    assert "sbi PORTB, 0" in materials["text"]


def test_pptx_text_keeps_slide_order(tmp_path):
    path = tmp_path / "w.pptx"
    make_pptx(path, ["Pierwszy", "Drugi", "Trzeci"] + [f"S{n}" for n in range(4, 12)])
    text = read_document(path)
    assert text.index("Pierwszy") < text.index("Drugi") < text.index("S10") < text.index("S11")


def test_transcript_window_covers_new_speech_within_limits():
    segments = [{"time": float(t), "text": f"zdanie {t}"} for t in range(0, 3000, 30)]
    text, end = assistant.transcript_window(segments, since=None)
    assert end == 2970
    assert "zdanie 2790" in text and "zdanie 2760" not in text  # last three minutes
    text, _ = assistant.transcript_window(segments, since=2400)
    assert "zdanie 2400" in text and "zdanie 2370" not in text  # everything since the previous request
    text, _ = assistant.transcript_window(segments, since=0, partial="czy ktoś wie")
    assert "zdanie 2070" in text and "zdanie 2040" not in text  # never more than 15 minutes
    assert text.endswith("[teraz, jeszcze niezatwierdzone] czy ktoś wie")


def test_messages_keep_finished_turns_as_history():
    turns = [{"mode": "live", "transcript": "t1", "question": "", "answer": "A1", "status": "done"},
             {"mode": "live", "transcript": "t2", "question": "q", "answer": "", "status": "error"}]
    messages = assistant.build_messages(turns, "group", "t3", "Dlaczego PB0?")
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert messages[1]["content"] == "A1"
    assert 'Tryb: "group"' in messages[-1]["content"]
    # history from the former preparation mode is shown to Claude as the merged "group" mode
    old = [{"mode": "practice", "transcript": "t1", "question": "q", "answer": "A1", "status": "done"}]
    assert 'Tryb: "group"' in assistant.build_messages(old, "live", "t2", "")[0]["content"]
    assert assistant.MODES == ("live", "group") and 'trybie "practice"' not in assistant.INSTRUCTIONS
    assert "<pytanie_studenta>Dlaczego PB0?" in messages[-1]["content"]


class FakeStream:
    def __init__(self, calls, kwargs, chunks):
        calls.append(kwargs)
        self.chunks = chunks

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def __aiter__(self):
        for chunk in self.chunks:
            yield SimpleNamespace(type="text", text=chunk)

    async def get_final_message(self):
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text="".join(self.chunks))])


def fake_client(calls, chunks):
    messages = SimpleNamespace(stream=lambda **kwargs: FakeStream(calls, kwargs, chunks))
    return SimpleNamespace(beta=SimpleNamespace(messages=messages))


def test_assist_streams_answer_from_materials_and_saves_it(tmp_path, monkeypatch):
    subject, lab = course(tmp_path)
    data = tmp_path / "data"
    monkeypatch.setattr(main, "store", SessionStore(data))
    monkeypatch.setattr(main, "settings_store", SettingsStore(data / "config"))
    main.settings_store.update({"answer_provider": "anthropic_api"})
    monkeypatch.setattr(main, "get_anthropic_key", lambda: "sk-ant-test")
    monkeypatch.setattr(main, "anthropic_workspace", lambda settings: "")
    calls = []
    monkeypatch.setattr(main, "make_claude_client",
                        lambda key, workspace="": fake_client(calls, ["**Odpowiedź**\n", "PB0 to wyjście."]))
    client = TestClient(main.app)
    sid = client.post("/api/sessions", json={"title": "Lab 1"}).json()["id"]
    main.store.add_segment(sid, 30, "Proszę powiedzieć, dlaczego dioda jest na PB0?")
    assert client.put(f"/api/sessions/{sid}/assistant", json={"subject_dir": str(tmp_path / "brak")}).status_code == 400
    info = client.put(f"/api/sessions/{sid}/assistant", json={"subject_dir": str(subject), "focus_dir": str(lab)}).json()
    assert info["files"][0]["path"] == "Laboratorium 1/Przewodnik.md"

    response = client.post(f"/api/sessions/{sid}/assist", json={"mode": "live", "partial": "i jak to działa"})
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines()]
    assert [e["type"] for e in events] == ["start", "delta", "delta", "done"]
    assert events[-1]["status"] == "done"
    request = calls[0]
    assert request["model"] == "claude-opus-5-5" and request["output_config"] == {"effort": "medium"}
    assert request["fallbacks"] == "default"
    assert "sbi PORTB, 0" in request["system"][0]["text"]
    assert "dlaczego dioda jest na PB0" in request["messages"][-1]["content"]
    assert "i jak to działa" in request["messages"][-1]["content"]

    saved = client.get(f"/api/sessions/{sid}/assistant").json()["turns"]
    assert saved[0]["answer"] == "**Odpowiedź**\nPB0 to wyjście." and saved[0]["transcript_end"] == 30
    export = next(data.glob("* - asystent.txt")).read_text(encoding="utf-8-sig")
    assert "PB0 to wyjście." in export
    transcript = client.get(f"/api/sessions/{sid}/text").content.decode("utf-8-sig")
    assert "PB0 to wyjście." not in transcript  # the transcript file stays a pure transcript

    old_page = client.post(f"/api/sessions/{sid}/assist", json={"mode": "practice", "question": "Co robi sbi?"})
    assert json.loads(old_page.text.splitlines()[0])["turn"]["mode"] == "group"  # an old page's mode still works
    assert calls[1]["output_config"] == {"effort": "medium"}
    assert [m["role"] for m in calls[1]["messages"]] == ["user", "assistant", "user"]

    client.post(f"/api/sessions/{sid}/assist", json={"mode": "group"})
    group = calls[2]
    assert group["output_config"] == {"effort": "medium"}  # used during class, so the faster effort
    assert group["max_tokens"] == assistant.MAX_TOKENS["group"]
    assert 'Tryb: "group"' in group["messages"][-1]["content"]
    assert "kogoś z grupy" in group["messages"][-1]["content"]
    assert 'Format w trybie "group"' in group["system"][0]["text"]
    assert client.get(f"/api/sessions/{sid}/assistant").json()["turns"][-1]["mode"] == "group"
    assert client.delete(f"/api/sessions/{sid}").status_code == 200
    assert not list(data.glob("*.txt"))


def test_assist_requires_anthropic_key_and_known_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", SessionStore(tmp_path))
    monkeypatch.setattr(main, "settings_store", SettingsStore(tmp_path / "config"))
    main.settings_store.update({"answer_provider": "anthropic_api"})
    monkeypatch.setattr(main, "get_anthropic_key", lambda: "")
    client = TestClient(main.app)
    sid = client.post("/api/sessions", json={"title": "x"}).json()["id"]
    detail = client.post(f"/api/sessions/{sid}/assist", json={"mode": "live"}).json()["detail"]
    assert detail.startswith("Wklej klucz Anthropic")
    assert client.post(f"/api/sessions/{sid}/assist", json={"mode": "exam"}).status_code == 400


def test_screenshot_goes_only_to_the_new_request_and_every_heard_utterance_gets_a_hint(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(main, "store", SessionStore(data))
    monkeypatch.setattr(main, "settings_store", SettingsStore(data / "config"))
    main.settings_store.update({"answer_provider": "anthropic_api"})
    monkeypatch.setattr(main, "get_anthropic_key", lambda: "sk-ant-test")
    monkeypatch.setattr(main, "anthropic_workspace", lambda settings: "")
    calls, replies = [], [["Na zrzucie R1 ma 10 kΩ."], ["Prowadzący sprawdza obecność."], ["Literówka: println."]]
    monkeypatch.setattr(main, "make_claude_client", lambda key, workspace="": fake_client(calls, replies[len(calls)]))
    client = TestClient(main.app)
    sid = client.post("/api/sessions", json={"title": "Lab"}).json()["id"]
    main.store.add_segment(sid, 10, "Jaki to rezystor?")

    assert client.post(f"/api/sessions/{sid}/assist", json={"image": "nie<base64>"}).status_code == 400
    shot = client.post(f"/api/sessions/{sid}/assist", json={"mode": "group", "image": "/9j/4AAQSkZJRg=="})
    assert json.loads(shot.text.splitlines()[-1])["status"] == "done"
    content = calls[0]["messages"][-1]["content"]
    assert content[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                      "data": "/9j/4AAQSkZJRg=="}}
    assert "Dołączono zrzut udostępnionego ekranu" in content[1]["text"]
    turns = client.get(f"/api/sessions/{sid}/assistant").json()["turns"]
    assert turns[0]["screenshot"] is True and "/9j/" not in json.dumps(turns)  # the image itself is never saved

    # Live hints as in the interview assistant: no filter, every flushed buffer gets an answer and is saved.
    auto = client.post(f"/api/sessions/{sid}/assist", json={"mode": "live", "auto": True, "heard": "Kto jest obecny"})
    assert json.loads(auto.text.splitlines()[-1])["status"] == "done"
    latest = calls[1]["messages"][-1]["content"]
    assert "<nowa_wypowiedz>Kto jest obecny</nowa_wypowiedz>" in latest
    assert "Student nie wpisał pytania" not in latest
    history = calls[1]["messages"][0]["content"]
    assert isinstance(history, str) and "Dołączono zrzut" in history  # earlier screenshot is only mentioned
    assert "<nowa_wypowiedz>" in calls[1]["system"][0]["text"]

    client.post(f"/api/sessions/{sid}/assist", json={"mode": "live", "auto": True, "heard": "gdzie jest błąd w printeln"})
    assert "<nowa_wypowiedz>Kto jest obecny</nowa_wypowiedz>" in calls[2]["messages"][2]["content"]  # heard kept in history
    turns = client.get(f"/api/sessions/{sid}/assistant").json()["turns"]
    assert len(turns) == 3 and turns[-1]["auto"] is True and turns[-1]["heard"] == "gdzie jest błąd w printeln"
    export = next(data.glob("* - asystent.txt")).read_text(encoding="utf-8-sig")
    assert "+ zrzut ekranu" in export and "Usłyszane: gdzie jest błąd w printeln" in export


def test_page_has_live_hint_controls():
    client = TestClient(main.app)
    html = client.get("/").text
    script = client.get("/static/app.js").text
    for element in ('id="auto-hints"', 'id="hints-pause"', 'id="shot-btn"', 'id="pause-note"', 'id="hint-buffer"',
                    'id="buffer-clear"', "Ctrl+Shift", "Ctrl+Alt"):
        assert element in html
    for panel in ("banner", "sessions", "head", "controls", "transcript", "materials", "ask", "buffer", "history"):
        assert f'data-panel="{panel}"' in html
        assert f"body.hide-{panel}" in client.get("/static/style.css").text
    for name in ("noteSegmentForHints", "noteSpeechForHints", "toggleHintsPause", "captureFrame", "AltLeft", "MIN_READ_MS",
                 "togglePanel", "hiddenPanels"):
        assert name in script
