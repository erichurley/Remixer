import pytest

from remixer.music import media, players, youtube_music
from remixer.storage import DEFAULTS


def song(app, **about):
    found = dict(app=app, title="", yt=False, tab=False, playing=False, current=False)
    return {**found, **about}


@pytest.fixture
def player(monkeypatch):
    monkeypatch.setattr(media, "MediaManager", None)  # no thread; the songs are given
    return media.Media()


def test_browser_tabs():
    assert media.is_browser_tab("chrome")
    assert media.is_browser_tab(media.FIREFOX)
    assert not media.is_browser_tab("chrome._crx_plex")
    assert not media.is_browser_tab("spotify.exe")


def test_a_playing_song_comes_first(player):
    paused, playing = song("spotify.exe", current=True), song("vlc.exe", playing=True)
    player.items = [paused, playing]
    assert player.main() is playing


def test_the_chosen_app_wins_a_tie(player):
    player.items = [song("vlc.exe", current=True), song("spotify.exe")]
    player.preferred = "Spotify"
    assert player.main()["app"] == "spotify.exe"


def test_tabs_only_count_when_allowed(player):
    player.items = [song("chrome", tab=True, playing=True)]
    assert player.main() is None
    assert player.main(tabs=True)
    player.tabs = True
    assert player.main()


def test_youtube_music_and_its_browser_are_apart(player):
    tab, music = song("brave", tab=True), song("brave.mixermusic", yt=True)
    player.items = [tab, music]
    assert player.for_app("YouTube Music") is music
    assert player.for_app("Brave") is tab
    assert player.channel_of(music, ["Brave", "YouTube Music"]) == "YouTube Music"
    assert player.channel_of(tab, ["Brave", "YouTube Music"]) == "Brave"


def test_the_music_button(monkeypatch):
    monkeypatch.setattr(players, "_installed", {"Spotify": "app"})
    assert players.chosen_player(DEFAULTS) == ("Spotify", "app")
    assert players.chosen_player({**DEFAULTS, "player": "TIDAL"}) == ("TIDAL", "")
    own = {**DEFAULTS, "player": "Mine", "player_path": "C:\\mine.exe"}
    assert players.chosen_player(own) == ("Mine", "C:\\mine.exe")
    monkeypatch.setattr(players, "_installed", {})
    assert players.chosen_player(DEFAULTS)[0] == "YouTube Music"


def test_each_browser_gets_its_own_music_profile(pc, monkeypatch):
    started = []
    monkeypatch.setattr(youtube_music.subprocess, "Popen", started.append)
    monkeypatch.setattr(youtube_music, "find_browsers", lambda: {"Brave": "b", "Edge": "e"})
    youtube_music.open_youtube_music()
    youtube_music.open_youtube_music("Edge")
    assert started[0][:2] == ["b", "--user-data-dir=" + youtube_music.MUSIC_PROFILE]
    assert started[1][:2] == ["e", "--user-data-dir=" + youtube_music.MUSIC_PROFILE + "-Edge"]
