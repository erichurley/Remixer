import types

import pytest
from standins import Device, Process, Sound

from remixer.audio import outputs, volume_memory
from remixer.audio.sessions import app_sessions
from remixer.audio.volume_memory import VolumeMemory


# --- which apps there are ---
def test_apps_get_the_names_people_know(pc):
    pc.add_app("Spotify")
    pc.usual.sounds += [
        Sound(None, label="@audiosrv.dll,-202"),
        Sound(Process(7, "brave.exe", command=["--user-data-dir=C:\\MixerMusic"])),
        Sound(Process(8, "brave.exe")),
        Sound(Process(9, "msedgewebview2.exe", parents=[Process(6, "WhatsApp.Root.exe")])),
        Sound(Process(10, "svchost.exe"), label="AirPlay"),
    ]
    assert set(app_sessions("spk", {})) == {
        *("Spotify", "System sounds", "YouTube Music", "Brave", "WhatsApp", "AirPlay")
    }


def test_closed_sounds_are_left_out(pc):
    pc.add_app("Spotify", state=2)
    assert app_sessions("spk", {}) == {}


def test_sounds_of_one_app_share_a_channel(pc):
    game = pc.add_app("Game")
    pc.usual.sounds.append(Sound(game.Process))
    assert len(app_sessions("spk", {})["Game"].volumes) == 2


def test_an_app_is_on_the_output_where_it_plays(pc):
    pc.speakers.append(Device("hp", "Headphones"))
    game = pc.add_app("Game", state=0)
    playing = Sound(game.Process)
    pc.speakers[1].sounds.append(playing)
    app = app_sessions("spk", {})["Game"]
    assert app.device == "hp"
    assert app.volumes[0] is playing.SimpleAudioVolume


def test_short_device_names():
    assert outputs.short_device("Speakers (2- SDAC)") == "SDAC"
    assert outputs.short_device("Headphones") == "Headphones"
    assert outputs.short_device(None) == "No device"


# --- remembering volumes ---
class Clock:
    now = 100.0

    def monotonic(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(volume_memory, "time", clock)
    return clock


@pytest.fixture
def memory(clock):
    prefs = {"volumes": {}, "remember": True}
    return VolumeMemory(types.SimpleNamespace(prefs=prefs, save_soon=lambda: None))


def look(memory):
    memory.check(app_sessions("spk", {}))


def test_a_returning_app_gets_its_volume_back(pc, memory):
    look(memory)  # Remixer has started, and the app isn't open yet
    memory.app.prefs["volumes"]["Game"] = {"spk": 0.4, "last": 0.4}
    game = pc.add_app("Game", level=1.0)
    look(memory)
    assert game.SimpleAudioVolume.level == 0.4


def test_nothing_is_put_back_when_that_is_off(pc, memory):
    memory.app.prefs.update(remember=False, volumes={"Game": {"spk": 0.4, "last": 0.4}})
    look(memory)
    game = pc.add_app("Game", level=1.0)
    look(memory)
    assert game.SimpleAudioVolume.level == 1.0


def test_an_app_that_sets_its_own_volume_on_opening_is_put_back_once(pc, memory, clock):
    look(memory)
    memory.app.prefs["volumes"]["Game"] = {"spk": 0.4, "last": 0.4}
    game = pc.add_app("Game", level=1.0)
    look(memory)
    for expected in (0.4, 0.9):
        clock.now += 1
        game.SimpleAudioVolume.level = 0.9
        look(memory)
        assert game.SimpleAudioVolume.level == expected


def test_a_change_from_outside_has_to_last(pc, memory, clock):
    game = pc.add_app("Game", level=0.5)
    look(memory)
    game.SimpleAudioVolume.level = 0.8
    clock.now += VolumeMemory.SETTLE + 1
    look(memory)
    assert memory.app.prefs["volumes"]["Game"]["last"] == 0.5
    clock.now += VolumeMemory.HOLD
    look(memory)
    assert memory.app.prefs["volumes"]["Game"]["last"] == 0.8
