import json

import pytest

from lecture_app.settings import DEFAULTS, SettingsStore, get_api_key, save_api_key


def test_recommended_defaults_and_persistence(tmp_path):
    store = SettingsStore(tmp_path)
    assert store.load() == DEFAULTS
    assert store.load()["silence_pause_seconds"] == 90
    changed = store.update({"transcription_model": "gpt-transcribe", "silence_pause_seconds": 180})
    assert changed == {**DEFAULTS, "transcription_model": "gpt-transcribe", "silence_pause_seconds": 180}
    assert SettingsStore(tmp_path).load() == changed
    assert "api_key" not in (tmp_path / "settings.json").read_text(encoding="utf-8")


def test_rejects_old_note_settings_and_ignores_them_in_existing_file(tmp_path):
    store = SettingsStore(tmp_path)
    with pytest.raises(ValueError):
        store.update({"transcription_model": "unknown-model"})
    with pytest.raises(ValueError):
        store.update({"draft_interval_seconds": 60})
    store.path.write_text(json.dumps({"transcription_model": "gpt-live-transcribe", "draft_model": "gpt-6-luna"}), encoding="utf-8")
    assert store.load() == {**DEFAULTS, "answer_provider": "claude_subscription"}  # saved before the provider choice


@pytest.mark.parametrize("value", [-1, 1, 3601, True, "90"])
def test_pause_timeout_rejects_invalid_values(tmp_path, value):
    with pytest.raises(ValueError):
        SettingsStore(tmp_path).update({"silence_pause_seconds": value})


def test_pause_timeout_can_be_disabled(tmp_path):
    assert SettingsStore(tmp_path).update({"silence_pause_seconds": 0})["silence_pause_seconds"] == 0


def test_key_uses_windows_vault_wrapper(monkeypatch):
    calls = {}
    monkeypatch.setattr("lecture_app.settings.keyring.set_password", lambda service, user, value: calls.update(service=service, user=user, value=value))
    monkeypatch.setattr("lecture_app.settings.keyring.get_password", lambda service, user: "sk-test")
    save_api_key(" sk-test ")
    assert calls["value"] == "sk-test"
    assert get_api_key() == "sk-test"
