import json

from remixer import storage


def put(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents if isinstance(contents, str) else json.dumps(contents))


def test_settings_survive_a_round_trip(saved):
    settings = {"pin": True, "prefs": {"names": {"Game": "Star Drifter ★"}}}
    storage.write_settings(settings)
    assert storage.load_settings() == settings
    assert not (saved / "settings.json.new").exists()


def test_a_damaged_file_falls_back_to_the_backup(saved):
    put(saved / "settings.json", '{"prefs": ')
    put(saved / "settings.backup.json", {"pin": True})
    assert storage.load_settings() == {"pin": True}


def test_first_start_has_no_settings(saved):
    assert storage.load_settings() == {}


def test_settings_move_over_from_the_old_name(saved, tmp_path):
    old = tmp_path / "Mixer"
    icon = "C:\\Tools\\icons\\Game.png"  # older versions saved the whole path
    put(old / "settings.json", {"prefs": {"width": 130, "icons": {"Game": icon, "Lost": "x.png"}}})
    put(old / "icons" / "Game.png", "picture")
    put(old / "system_sounds.png", "speaker")

    prefs = storage.load_settings()["prefs"]

    assert prefs["width"] == 130
    assert prefs["icons"] == {"Game": "Game.png"}
    assert prefs["player"] == "YouTube Music"
    assert (saved / "icons" / "Game.png").read_text() == "picture"
    assert (saved / "system_sounds.png").exists()
    assert (saved / "settings.json").exists()


def test_settings_beside_the_script_are_found(saved, tmp_path):
    put(tmp_path / "script" / "mixer_settings.json", {"prefs": {"width": 99}})
    assert storage.load_settings()["prefs"]["width"] == 99
