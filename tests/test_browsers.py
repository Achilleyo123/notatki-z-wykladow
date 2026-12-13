import runpy
from pathlib import Path

import pytest

from lecture_app import browsers

# The optional "Pomysły" hub one folder up; not part of this repository, so these checks run only next to it.
HUB = Path(__file__).resolve().parents[2] / "centrum_pomyslow.pyw"
needs_hub = pytest.mark.skipif(not HUB.exists(), reason="centrum_pomyslow.pyw (hub) not present")


def test_browser_command_parsing():
    assert browsers.command_executable(r'"C:\Program Files\Google\Chrome\chrome.exe" --single-argument %1') \
        == r"C:\Program Files\Google\Chrome\chrome.exe"
    assert browsers.command_executable(r"C:\Apps\browser.exe -url %1") == r"C:\Apps\browser.exe"


def test_browser_choice_is_remembered(tmp_path):
    path = tmp_path / "config" / "launcher.json"
    assert browsers.load_choice(path) == browsers.DEFAULT
    browsers.save_choice("Microsoft Edge", path)
    assert browsers.load_choice(path) == "Microsoft Edge"
    assert browsers.choices({"Microsoft Edge": "edge.exe"}) == [browsers.DEFAULT, "Microsoft Edge"]
    assert browsers.lacks_tab_audio("Mozilla Firefox")
    assert not browsers.lacks_tab_audio("Google Chrome")


def test_chosen_browser_receives_the_url(monkeypatch):
    launched, fallback = [], []
    monkeypatch.setattr(browsers.subprocess, "Popen", lambda args, **_: launched.append(args))
    monkeypatch.setattr(browsers.webbrowser, "open", fallback.append)
    browsers.open_url("http://127.0.0.1:8765/", "Microsoft Edge", {"Microsoft Edge": "edge.exe"})
    browsers.open_url("http://127.0.0.1:8765/", browsers.DEFAULT, {"Microsoft Edge": "edge.exe"})
    assert launched == [["edge.exe", "http://127.0.0.1:8765/"]]
    assert fallback == ["http://127.0.0.1:8765/"]


@needs_hub
def test_hub_loads_the_shared_browser_picker():
    hub = runpy.run_path(str(HUB))
    assert hub["BROWSERS"] is not None
    assert hub["BROWSERS"].DEFAULT == browsers.DEFAULT
