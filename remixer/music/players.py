"""Finding and opening the music app you chose."""

import os
import subprocess

from .media import PLAYERS, plain
from .youtube_music import open_youtube_music

APPS_FOLDER = "shell:AppsFolder\\"
_installed = None


def installed_players():
    """{name: how to open it} for the music apps in the Start menu. Looks only once."""
    global _installed
    if _installed is None:
        found = {}
        try:
            import pythoncom
            from win32com.client import dynamic

            pythoncom.CoInitialize()
            items = dynamic.Dispatch("Shell.Application").NameSpace("shell:AppsFolder").Items()
            for index in range(items.Count):
                item = items.Item(index)
                for name in PLAYERS:
                    if plain(item.Name).startswith(plain(name)):
                        found.setdefault(name, APPS_FOLDER + item.Path)
        except Exception as error:
            print("Could not list the installed apps:", error)
        _installed = {name: found[name] for name in PLAYERS if name in found}
    return _installed


def players_found():
    """What installed_players() found, or None while nothing has looked yet."""
    return _installed


def chosen_player(prefs):
    """(name, how to open it) for the music button."""
    name, path = prefs["player"], prefs["player_path"]
    if name == "Automatic":
        return next(iter(installed_players().items()), ("YouTube Music", ""))
    if name != "YouTube Music" and not path:
        path = installed_players().get(name, "")
    return name, path


def open_player(prefs):
    """Open or switch to the chosen music app."""
    name, path = chosen_player(prefs)
    try:
        if name == "YouTube Music":
            open_youtube_music(prefs["browser"])
        elif path.startswith(APPS_FOLDER):
            subprocess.Popen(["explorer.exe", path])
        elif path:
            os.startfile(path)
        else:
            print(name, "isn't installed")
    except OSError as error:
        print("Could not open", name + ":", error)
