import runpy
from pathlib import Path

import pytest

# The optional "Pomysły" hub one folder up; not part of this repository, so these checks run only next to it.
HUB = Path(__file__).resolve().parents[2] / "centrum_pomyslow.pyw"
needs_hub = pytest.mark.skipif(not HUB.exists(), reason="centrum_pomyslow.pyw (hub) not present")


@needs_hub
def test_hub_opens_versioned_settings_page():
    hub = runpy.run_path(str(HUB))
    url = hub["lecture_ui_url"](settings=True)
    assert url.startswith("http://127.0.0.1:8765/?v=")
    assert url.endswith("#settings")


@needs_hub
def test_hub_can_detect_running_old_server():
    hub = runpy.run_path(str(HUB))
    assert hub["lecture_source_build"]() == hub["lecture_source_build"]()
    assert hub["lecture_server_status"]({"app": "lecture-notes-mvp"}) == "stale"
    assert hub["lecture_server_status"]({"app": "lecture-notes-mvp",
                                          "server_build": hub["lecture_source_build"]()}) == "current"
