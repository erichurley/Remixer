"""Every test runs against the pretend Windows in standins.py, with its own settings folder."""

import os
import sys
import tempfile
import time

import pytest

sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))]
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="remixer-tests-")

import standins  # noqa: E402

give_back = standins.install()
# app brings in every other part while the stand-ins are in place
from remixer import app as _app  # noqa: E402, F401
from remixer import paths, storage  # noqa: E402

give_back()


@pytest.fixture
def pc():
    standins.PC.reset()
    return standins.PC


@pytest.fixture
def saved(tmp_path, monkeypatch):
    """An empty settings folder. Returns its path."""
    folder = tmp_path / "Remixer"
    places = {
        "LOCAL": tmp_path,
        "DATA": folder,
        "SETTINGS": folder / "settings.json",
        "BACKUP": folder / "settings.backup.json",
        "ICON_DIR": folder / "icons",
        "STORE_DATA": tmp_path / "store",
        "HERE": tmp_path / "script",
    }
    for module in [m for name, m in sys.modules.items() if name.startswith("remixer")]:
        for name, place in places.items():
            if module is not paths and hasattr(module, name):
                monkeypatch.setattr(module, name, str(place))
    return folder


@pytest.fixture
def open_mixer(pc, saved):
    """Opens the real window. Call it with the preferences to start with."""
    tkinter = pytest.importorskip("tkinter")
    from remixer.ui.window import Mixer

    opened = []

    def start(**prefs):
        prefs = {"updates": False, "alphatrack": False, **prefs}
        storage.write_settings({"geometry": "1100x440+0+0", "prefs": prefs})
        try:
            app = Mixer()
        except tkinter.TclError as error:
            pytest.skip(f"no screen: {error}")
        app.problems = []
        app.report_callback_exception = lambda *problem: app.problems.append(problem)
        opened.append(app)
        app.run_for = lambda seconds: run_for(app, seconds)
        app.run_for(0.2)
        return app

    yield start
    for app in opened:
        problems = app.problems
        if app.surface:
            app.leave()
        assert not problems


def run_for(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.005)
