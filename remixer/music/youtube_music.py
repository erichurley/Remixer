"""YouTube Music, in a browser window of its own."""

import glob
import os
import subprocess
import webbrowser

import psutil
import win32con
import win32gui
import win32process
from PIL import Image

from ..icons import icon_picture
from ..paths import ICON_DIR, LOCAL, STORE_DATA

# YouTube Music gets its own browser profile, so Windows treats it as a separate app
# (it keeps the app's old name, because a new folder would mean signing in again)
MUSIC_PROFILE = os.path.join(LOCAL, "MixerMusic")
_music_pids = {}


def in_music_profile(process):
    if process.pid not in _music_pids:
        try:
            found = any(
                "mixermusic" in part.lower()
                for each in [process, *process.parents()[:2]]
                for part in each.cmdline()
            )
        except Exception:
            found = False
        _music_pids[process.pid] = found
    return _music_pids[process.pid]


def music_window():
    """The separate YouTube Music window as (handle, title), or None."""
    found = []

    def check(window, _):
        title = win32gui.GetWindowText(window)
        if win32gui.IsWindowVisible(window) and "youtube music" in title.lower():
            try:
                pid = win32process.GetWindowThreadProcessId(window)[1]
                if in_music_profile(psutil.Process(pid)):
                    found.append((window, title))
            except Exception:
                pass

    try:
        win32gui.EnumWindows(check, None)
    except Exception:
        pass
    return found[0] if found else None


def youtube_music_icon():
    """The current icon from the YouTube Music window, or the last one we saw."""
    copy = os.path.join(ICON_DIR, "youtube_music_app.png")
    window = music_window()
    try:
        if window:  # WM_GETICON asks a window for its icon
            image = icon_picture(win32gui.SendMessageTimeout(window[0], 0x7F, 1, 0, 2, 200)[1])
            if image.getbbox():
                os.makedirs(os.path.dirname(copy), exist_ok=True)
                image.save(copy)
                return image
    except Exception as error:
        print("Could not read the YouTube Music icon:", error)
    try:
        return Image.open(copy).convert("RGBA")
    except Exception:
        return None


def focus_youtube_music():
    """Bring the YouTube Music window to the front. False if it isn't open."""
    window = music_window()
    if not window:
        return False
    try:
        if win32gui.IsIconic(window[0]):
            win32gui.ShowWindow(window[0], win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(window[0])
    except Exception as error:
        print("Could not switch to YouTube Music:", error)
    return True


BROWSERS = {
    "Brave": r"BraveSoftware\Brave-Browser\Application\brave.exe",
    "Chrome": r"Google\Chrome\Application\chrome.exe",
    "Edge": r"Microsoft\Edge\Application\msedge.exe",
    "Vivaldi": r"Vivaldi\Application\vivaldi.exe",
}


def find_browsers():
    """{name: path} for the installed browsers that can give YouTube Music its own window."""
    found = {}
    for name, tail in BROWSERS.items():
        for root in ("PROGRAMFILES", "LOCALAPPDATA", "PROGRAMFILES(X86)"):
            path = os.path.join(os.environ.get(root, ""), tail)
            if os.environ.get(root) and os.path.exists(path):
                found.setdefault(name, path)
    return found


def music_shortcut():
    """A YouTube Music app installed in the Start menu, or None."""
    for root in (os.environ.get("APPDATA"), os.environ.get("PROGRAMDATA")):
        if root:
            menu = os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs")
            found = glob.glob(
                os.path.join(glob.escape(menu), "**", "*YouTube Music*.lnk"), recursive=True
            )
            if found:
                return found[0]
    return None


def open_youtube_music(choice="Automatic"):
    """Open YouTube Music in its own window, so that it gets its own channel."""
    if focus_youtube_music():
        return
    browsers, shortcut = find_browsers(), None
    if choice == "Installed app" or (choice not in browsers and "Brave" not in browsers):
        shortcut = music_shortcut()
    if shortcut:
        os.startfile(shortcut)
        return
    name = choice if choice in browsers else next(iter(browsers), None)
    if not name:
        webbrowser.open("https://music.youtube.com")
        return
    profile = MUSIC_PROFILE + ("" if name == "Brave" else "-" + name)  # never share a profile
    if not os.path.exists(profile):  # perhaps made while running as a script
        profile = next(
            iter(glob.glob(os.path.join(STORE_DATA, os.path.basename(profile)))), profile
        )
    subprocess.Popen(
        [
            browsers[name],
            "--user-data-dir=" + profile,
            "--no-first-run",
            "--no-default-browser-check",
            "--app=https://music.youtube.com",
        ]
    )
