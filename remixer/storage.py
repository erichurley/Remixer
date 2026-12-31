"""The settings file, and bringing settings over from older versions."""

import glob
import json
import os
import re
import shutil

from . import NAME
from .paths import BACKUP, DATA, HERE, ICON_DIR, LOCAL, SETTINGS, STORE_DATA
from .theme import COLOURS

DEFAULTS = {
    "names": {},
    "icons": {},
    "order": [],
    "hidden": [],
    "width": 108,
    "theme": "Near black",
    "accent": COLOURS["Blue"],
    "media_colour": "",
    "fader": "Desk",
    "layout": "Landscape",
    "player": "Automatic",
    "player_path": "",
    "browser": "Automatic",
    "tabs": False,
    "mic": True,
    "alphatrack": False,
    "remember": True,
    "updates": True,
    "volumes": {},
    "tray": False,
    "device_names": {},
    "hotkey": [0x11, 0x12, 0x4D],
    "hotkey_label": "Ctrl + Alt + M",
    "louder": [0x11, 0x12, 0x21],
    "louder_label": "Ctrl + Alt + Page Up",
    "quieter": [0x11, 0x12, 0x22],
    "quieter_label": "Ctrl + Alt + Page Down",
}


def read_json(path):
    try:
        with open(path, encoding="utf-8") as file:
            found = json.load(file)
        return found if isinstance(found, dict) else None
    except (OSError, ValueError):
        return None


def write_settings(saved):
    """Write to a spare file first, so a crash can't leave half a settings file."""
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(SETTINGS + ".new", "w", encoding="utf-8") as file:
            json.dump(saved, file, indent=1)
        os.replace(SETTINGS + ".new", SETTINGS)
    except OSError as error:
        print("Could not save the settings:", error)


def bring_in(path):
    """Read a settings file from another folder and copy its icons. None if unreadable."""
    saved = read_json(path)
    if saved is None:
        return None
    folder = os.path.dirname(os.path.abspath(path))
    prefs = saved.setdefault("prefs", {})
    os.makedirs(ICON_DIR, exist_ok=True)

    def copy(source, target):
        try:
            if os.path.abspath(source) != os.path.abspath(target):
                shutil.copyfile(source, target)
            return True
        except OSError:
            return False

    icons = {}
    for name, icon in prefs.get("icons", {}).items():
        # older versions saved the whole path, which may have moved since
        beside = os.path.join(folder, "icons", re.split(r"[\\/]", icon)[-1])
        target = re.sub(r"\W", "_", name) + ".png"
        if any(copy(source, os.path.join(ICON_DIR, target)) for source in (beside, icon)):
            icons[name] = target
    prefs["icons"] = icons
    for name in ("system_sounds.png", os.path.join("icons", "youtube_music_app.png")):
        if os.path.exists(os.path.join(folder, name)):
            copy(os.path.join(folder, name), os.path.join(DATA, name))
    # before there was a choice, the music button always meant YouTube Music
    prefs.setdefault("player", "YouTube Music")
    return saved


def older_settings():
    """Settings from before the app was called Remixer, or from the script, newest first."""
    found = [
        os.path.join(LOCAL, "Mixer", "settings.json"),
        *glob.glob(os.path.join(STORE_DATA, NAME, "settings.json")),
        *glob.glob(os.path.join(STORE_DATA, "Mixer", "settings.json")),
    ]
    found = [path for path in found if os.path.exists(path)]
    return [
        *sorted(found, key=os.path.getmtime, reverse=True),
        os.path.join(HERE, "mixer_settings.json"),
    ]


def load_settings():
    """The saved settings, brought over from an older version the first time."""
    saved = read_json(SETTINGS)
    if saved is not None:
        try:
            shutil.copyfile(SETTINGS, BACKUP)
        except OSError:
            pass
        return saved
    saved = read_json(BACKUP)
    if saved is None:
        saved = next(filter(None, map(bring_in, older_settings())), {})
    if saved:
        write_settings(saved)
    return saved
