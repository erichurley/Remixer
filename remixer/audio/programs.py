"""Which program a sound belongs to, and what to call it."""

from ..music.youtube_music import in_music_profile


def webview_host(process):
    """The app that is using Edge WebView2 to play audio, such as WhatsApp."""
    try:
        for parent in process.parents():
            name = parent.name()
            if name.lower() in ("explorer.exe", "svchost.exe"):
                break
            if name.lower() != "msedgewebview2.exe":
                return name.removesuffix(".exe").removesuffix(".Root"), parent.exe()
    except Exception:
        pass
    return None


BROWSER_APPS = ("Brave", "Chrome", "Msedge", "Vivaldi")
# nicer names for programs whose file name isn't what people call them
REAL_NAMES = {
    "Msedge": "Microsoft Edge",
    "Vlc": "VLC",
    "Obs64": "OBS Studio",
    "Ms-teams": "Microsoft Teams",
    "Applemusic": "Apple Music",
    "AppleMusic": "Apple Music",
    "Foobar2000": "foobar2000",
    "Steamwebhelper": "Steam (web)",
}


def program(process):
    """(name, path) of the app a process belongs to, as it is called in the mixer."""
    name, path = process.name().removesuffix(".exe"), None
    name = name[:1].upper() + name[1:]
    try:
        path = process.exe()
    except Exception:
        pass
    if name in BROWSER_APPS and in_music_profile(process):
        return "YouTube Music", None
    if name == "Msedgewebview2":
        return webview_host(process) or (name, path)
    return name, path
