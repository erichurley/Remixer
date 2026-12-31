import hashlib
import json

import pytest

from remixer import updates
from remixer.ui import tray

SETUP = b"a new installer"


@pytest.fixture
def github(saved, monkeypatch):
    """What GitHub answers. Returns the release, to be changed by the test."""
    release = {
        "status": 200,
        "tag_name": "v99.0.0",
        "assets": [
            {
                "name": "Remixer-99.0.0-Setup.exe",
                "digest": "sha256:" + hashlib.sha256(SETUP).hexdigest(),
            }
        ],
    }

    def fetch(address):
        if address.endswith(".exe"):
            return 200, SETUP
        return release["status"], json.dumps(release).encode()

    monkeypatch.setattr(updates, "fetch", fetch)
    monkeypatch.setattr(updates.Updates, "FOLDER", str(saved / "update"))
    return release


def test_a_newer_version_is_found_and_downloaded(github, saved):
    found = updates.Updates()
    assert found.look() == "Version 99.0.0 is available."
    assert found.page.endswith("/releases/tag/v99.0.0")
    assert found.get_setup() == "Installing…"
    assert (saved / "update" / "Remixer-99.0.0-Setup.exe").read_bytes() == SETUP


def test_the_same_version_is_not_an_update(github):
    github["tag_name"] = "v" + updates.VERSION
    found = updates.Updates()
    assert found.look() == "You have the latest version."
    assert not found.version


def test_versions_are_compared_as_numbers(github, monkeypatch):
    monkeypatch.setattr(updates, "VERSION", "1.9.0")
    github["tag_name"] = "v1.10.0"
    assert "1.10.0" in updates.Updates().look()


def test_no_releases_yet(github):
    github["status"] = 404
    assert updates.Updates().look() == "No releases yet."


def test_a_damaged_download_is_not_used(github):
    found = updates.Updates()
    found.look()
    found.digest = "0" * 64
    assert "damaged" in found.get_setup()
    assert found.setup is None


def test_an_installer_without_a_checksum_is_not_automatic(github):
    del github["assets"][0]["digest"]
    found = updates.Updates()
    found.look()
    assert found.version and not found.digest and not found.automatic


def test_the_edition_covers_every_file(tmp_path, monkeypatch):
    """An open Remixer in the tray is only replaced by one with another edition."""
    (tmp_path / "remixer" / "ui").mkdir(parents=True)
    inside = tmp_path / "remixer" / "ui" / "part.py"
    inside.write_text("1")
    monkeypatch.setattr(tray, "HERE", str(tmp_path))
    before = tray.edition()
    assert before == tray.edition()
    inside.write_text("2")
    assert before != tray.edition()
