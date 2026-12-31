"""The whole window, on the pretend PC."""

import json
import types

import pytest
from standins import Song, picture

from remixer import theme
from remixer.app import already_running

CTRL, ALT, M, PAGE_UP = 0x11, 0x12, 0x4D, 0x21


@pytest.fixture
def busy_pc(pc):
    """A PC with three apps, one song and a game in front."""
    for name, level in (("Spotify", 0.6), ("Game", 0.8), ("Discord", 0.5)):
        pc.add_app(name, level=level)
    pc.songs = [Song("Spotify.exe", "Paper Satellites", "Night Ferry", True, 60, 240, picture())]
    pc.windows[1] = {"title": "Game", "pid": 1001}
    pc.front = 1
    return pc


def volume(pc, name):
    return next(s.SimpleAudioVolume for s in pc.usual.sounds if s.Process.name() == name + ".exe")


def on_disk(saved):
    return json.loads((saved / "settings.json").read_text(encoding="utf-8"))


def test_faders_and_mute(busy_pc, open_mixer):
    app = open_mixer()
    rows = app.channels.rows
    assert list(rows) == ["Spotify", "Game", "Discord"]
    rows["Game"].moved(0.25)
    rows["Discord"].toggle()
    app.devices.master_strip.moved(0.5)
    app.devices.toggle_mic()
    assert volume(busy_pc, "Game").level == 0.25
    assert volume(busy_pc, "Discord").muted
    assert busy_pc.usual.EndpointVolume.level == 0.5
    assert busy_pc.mics[0].EndpointVolume.muted
    app.run_for(0.1)
    assert app.panel.mic_button.cget("text") == "MIC MUTED"


def test_apps_come_and_go(busy_pc, open_mixer):
    app = open_mixer()
    busy_pc.usual.sounds.pop(0)
    busy_pc.add_app("Vlc")
    app.update_all()
    assert list(app.channels.rows) == ["Game", "Discord", "Vlc"]
    assert app.channels.rows["Vlc"].label == "VLC"


def test_changing_the_theme_recolours_everything(busy_pc, open_mixer, saved):
    app = open_mixer()
    app.open_settings()
    app.restyle(theme="Light", accent="#ff7eb6")
    light = theme.THEMES["Light"]
    assert app.cget("fg_color") == light["BG"]
    assert app.settings.cget("fg_color") == light["BG"]
    assert app.channels.rows["Game"].cget("fg_color") == light["CARD"]
    assert app.channels.rows["Game"].fader.colour == theme.ACCENT
    assert on_disk(saved)["prefs"]["theme"] == "Light"


def test_your_choices_are_used_and_kept(busy_pc, open_mixer, saved):
    app = open_mixer(names={"Game": "Star Drifter"}, order=["Discord", "Game"], hidden=["Discord"])
    assert app.channels.rows["Game"].label == "Star Drifter"
    app.channels.set_hidden("Discord", False)
    app.channels.change("names", "Game", None)
    app.update_all()
    assert app.channels.rows["Game"].label == "Game"
    prefs = on_disk(saved)["prefs"]
    assert (prefs["names"], prefs["hidden"]) == ({}, [])
    assert prefs["order"] == ["Discord", "Game", "Spotify"]


def test_both_layouts_fit_a_small_window(busy_pc, open_mixer):
    app = open_mixer()
    for layout, size in (("Portrait", "410x340"), ("Landscape", "720x300")):
        app.set_layout(layout)
        app.geometry(size)
        app.run_for(0.3)
        for strip in app.strips():
            button = strip.button
            assert button.winfo_rooty() + button.winfo_height() <= (
                strip.winfo_rooty() + strip.winfo_height()
            )
        faders = {strip.fader.winfo_height() for strip in app.strips()}
        assert len(faders) == 1  # they line up


def test_the_song_and_its_buttons(busy_pc, open_mixer):
    app = open_mixer()
    app.run_for(0.3)  # the songs are read on a thread
    app.update_all()
    assert app.panel.song.cget("text") == "Paper Satellites"
    assert app.panel.times.cget("text") == "1:00  /  4:00"
    app.panel.media_key(0xB0)
    app.panel.seek.set(0.5)
    app.panel.seek_to()
    app.run_for(0.2)
    assert busy_pc.songs[0].asked == [
        ("try_skip_next_async",),
        ("try_change_playback_position_async", 1_200_000_000),
    ]


def test_shortcuts(busy_pc, open_mixer):
    app = open_mixer()
    busy_pc.keys_down = {CTRL, ALT, M}
    app.shortcuts.check()
    app.shortcuts.check()  # still held down
    assert busy_pc.mics[0].EndpointVolume.muted
    busy_pc.keys_down = {CTRL, ALT, PAGE_UP}
    app.shortcuts.check()
    busy_pc.keys_down = set()
    assert volume(busy_pc, "Game").level == pytest.approx(0.85)


def test_solo_and_back(busy_pc, open_mixer):
    app = open_mixer()
    app.channels.rows["Discord"].toggle()
    app.surface.toggle_solo("Spotify")
    assert volume(busy_pc, "Game").muted and not volume(busy_pc, "Spotify").muted
    app.surface.end_solo()
    assert not volume(busy_pc, "Game").muted
    assert volume(busy_pc, "Discord").muted  # it was before


def test_the_alphatrack(busy_pc, open_mixer):
    busy_pc.plug_in_alphatrack()
    app = open_mixer(alphatrack=True)
    app.run_for(1.2)  # it is looked for once a second
    assert any(b"Mast" in packet for packet in busy_pc.controller.heard)
    app.surface.choose("Game")
    app.run_for(0.1)
    assert app.surface.marked is app.channels.rows["Game"]
    app.use_alphatrack(False)
    assert app.surface.marked is None


def test_closing_to_the_tray_and_opening_again(busy_pc, open_mixer):
    app = open_mixer(tray=True)
    app.close()
    assert app.state() == "withdrawn"
    already_running()  # holds the name, as the first Remixer would
    assert already_running()  # the second one asks the first to show itself
    app.run_for(0.3)
    assert app.state() == "normal"


def test_an_update_that_finishes_at_once_is_shown(busy_pc, open_mixer, monkeypatch):
    app = open_mixer()
    app.open_settings()
    updates = app.updates
    updates.busy, updates.status = True, "Checking…"

    def finish():  # just after the status has been drawn
        type(app.settings).show_updates(app.settings)
        updates.busy, updates.status = False, "You have the latest version."

    monkeypatch.setattr(app.settings, "show_updates", finish)
    app.follow_updates()
    monkeypatch.undo()
    app.run_for(0.4)
    assert app.settings.update_words.cget("text") == "You have the latest version."
    assert app.settings.check.cget("state") == "normal"


def test_setting_a_shortcut(busy_pc, open_mixer):
    app = open_mixer()
    app.open_settings()
    app.settings.record("hotkey")
    busy_pc.keys_down = {CTRL}
    app.settings.key_pressed(types.SimpleNamespace(keysym="k", keycode=0x4B))
    busy_pc.keys_down = set()
    assert app.prefs["hotkey"] == [CTRL, 0x4B]
    assert app.prefs["hotkey_label"] == "Ctrl + K"
