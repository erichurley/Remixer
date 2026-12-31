"""Remixer: a small dark volume mixer for Windows. Settings live in %LOCALAPPDATA%\\Remixer.
Install: pip install -U pycaw customtkinter pillow pywin32 sounddevice winrt-runtime
winrt-Windows.Media.Control winrt-Windows.Foundation winrt-Windows.Foundation.Collections
winrt-Windows.Storage.Streams"""
import glob
import hashlib
import io
import asyncio
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
from array import array
import time
import tkinter as tk
import unicodedata
import uuid
import warnings
from collections import deque
from datetime import datetime, timezone
from tkinter import colorchooser, filedialog, font as tkfont, messagebox
import webbrowser
import zlib
import winreg
from ctypes import (POINTER, WINFUNCTYPE, WinDLL, byref, c_int, c_uint8, c_uint32, c_void_p,
                    c_wchar_p, cast, create_string_buffer, create_unicode_buffer,
                    get_last_error, windll)

import customtkinter as ctk
from comtypes import CLSCTX_ALL
import win32api
import win32con
import win32event
import psutil
import win32gui
import win32process
from PIL import Image, ImageDraw
from pycaw.constants import DEVICE_STATE, EDataFlow, ERole
from pycaw.pycaw import (AudioSession, AudioUtilities, IAudioMeterInformation,
                         IAudioSessionControl2, IAudioSessionManager2)

warnings.filterwarnings("ignore")  # pycaw warns about unreadable device properties

NAME, VERSION, AUTHOR = "Remixer", "1.0.0", "Eric Hurley"
# Where Remixer lives on GitHub, as "account/repository". The links and the update check use it,
# and they stay off if it is empty.
REPO = "erichurley/Remixer"

# --- looks ---
# the two mic buttons, deep enough for white text in every theme
MIC_LIVE, MIC_MUTED, MIC_TEXT = "#c23846", "#1a7b4a", "#eef0f4"
# CAP is the fader knob, SLOT the groove it runs in
THEMES = {
    "Near black": dict(BG="#08090b", CARD="#111318", TRACK="#23262e", HOVER="#323640",
                       TEXT="#eef0f4", DIM="#8b92a3", SLOT="#000000", SHADOW="#000000",
                       CAP="#3b3f4a", CAP_EDGE="#6a7080", CAP_LINE="#1b1d23"),
    "Graphite": dict(BG="#17181b", CARD="#212327", TRACK="#33363c", HOVER="#43474f",
                     TEXT="#f0f1f3", DIM="#9a9fa9", SLOT="#0d0e10", SHADOW="#121315",
                     CAP="#4c5058", CAP_EDGE="#7d828c", CAP_LINE="#26282c"),
    "Midnight": dict(BG="#070b16", CARD="#0e1526", TRACK="#1e2942", HOVER="#2c3a5a",
                     TEXT="#eaf0ff", DIM="#8796b8", SLOT="#03050b", SHADOW="#04070f",
                     CAP="#33415f", CAP_EDGE="#64769f", CAP_LINE="#141c30"),
    "Light": dict(BG="#e9ebef", CARD="#ffffff", TRACK="#e2e5eb", HOVER="#cfd4dd",
                  TEXT="#15171c", DIM="#5f6778", SLOT="#cdd2db", SHADOW="#d3d7df",
                  CAP="#f4f5f8", CAP_EDGE="#9aa2b1", CAP_LINE="#b9bfca"),
}
COLOURS = {"Blue": "#7aa2ff", "Teal": "#4fd1c5", "Green": "#5fd38d", "Yellow": "#f2cf63",
           "Orange": "#ff9f5a", "Pink": "#ff7eb6", "Purple": "#b08cff", "White": "#dfe3ec"}
FADERS = ("Desk", "Slim", "Block")
LAYOUTS = ("Landscape", "Portrait")
FAMILY = "Segoe UI Variable Text"


def mix(colour, other, amount):
    """`amount` of `colour` blended into `other`."""
    pairs = ((int(colour[i:i + 2], 16), int(other[i:i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(a * amount + b * (1 - amount)):02x}" for a, b in pairs)


def contrast(colour, other):
    """How well two colours stand apart, from 1 (the same) to 21 (black and white)."""
    def light(value):
        parts = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(share * (part / 12.92 if part <= 0.04 else ((part + 0.055) / 1.055) ** 2.4)
                   for share, part in zip((0.2126, 0.7152, 0.0722), parts))
    pair = sorted((light(colour), light(other)))
    return (pair[1] + 0.05) / (pair[0] + 0.05)


def text_on(colour):
    """Near black or white, whichever reads better on `colour`."""
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return "#08090b" if red * 0.3 + green * 0.59 + blue * 0.11 > 130 else "#ffffff"


def apply_theme(prefs):
    """Set the colours every widget is built with."""
    look = THEMES.get(prefs["theme"], THEMES["Near black"])
    light = look is THEMES["Light"]
    deepen = (lambda c: mix(c, "#000000", 0.72)) if light else (lambda c: c)
    accent = deepen(prefs["accent"])
    media = deepen(prefs["media_colour"] or prefs["accent"])
    globals().update(
        look, ACCENT=accent, MEDIA=media, MASTER=deepen("#ffb86b"),
        GREEN=deepen("#4fd18b"), RED="#d64550" if light else "#e5626b",
        MEDIA_SOFT=mix(media, look["CARD"], 0.16), MEDIA_HOVER=mix(media, look["CARD"], 0.28),
        MEDIA_PRESS=mix(media, "#000000", 0.82))
    ctk.set_appearance_mode("light" if light else "dark")


def pick_fonts():
    """Windows 10 doesn't have the newer Segoe."""
    global FAMILY, FONT, SMALL
    if FAMILY not in tkfont.families():
        FAMILY = "Segoe UI"
    FONT, SMALL = (FAMILY, 14), (FAMILY, 12)


def draw_icon(size):
    """The app's icon: three faders on a dark tile, bolder at taskbar sizes."""
    small, unit = size <= 32, size * 8 / 64  # drawn 8 times bigger, then smoothed
    image = Image.new("RGBA", (size * 8, size * 8))
    draw = ImageDraw.Draw(image)

    def box(x1, y1, x2, y2, radius, colour):
        draw.rounded_rectangle([round(v * unit) for v in (x1, y1, x2, y2)],
                               radius * unit, fill=colour)
    edge = 0 if small else 1
    box(edge, edge, 64 - edge, 64 - edge, 15, "#363c4b")
    box(edge + 1.3, edge + 1.3, 62.7 - edge, 62.7 - edge, 14, "#12141b")
    gap, stem, cap, tall = (17, 2.6, 7.2, 5.6) if small else (15, 1.6, 6.2, 4.6)
    top, bottom = (9, 55) if small else (11, 53)
    for x, y, colour in ((32 - gap, 39, "#7aa2ff"), (32, 22, "#ffb86b"), (32 + gap, 32, "#ff7eb6")):
        box(x - stem, top, x + stem, bottom, stem, "#343a49")
        box(x - stem, y, x + stem, bottom, stem, colour)
        box(x - cap, y - tall, x + cap, y + tall, 3.5, colour)
    return image.resize((size, size), Image.LANCZOS)


def save_icon(path):
    """Write the icon as an .ico with every size Windows asks for."""
    pictures = [draw_icon(size) for size in (256, 128, 64, 48, 40, 32, 24, 20, 16)]
    pictures[0].save(path, sizes=[p.size for p in pictures], append_images=pictures[1:])


def icon_file():
    """The .ico for the windows: packed with the app, or drawn the first time."""
    packed = os.path.join(getattr(sys, "_MEIPASS", HERE), "remixer.ico")
    if os.path.exists(packed):
        return packed
    drawn = os.path.join(DATA, f"remixer-{VERSION}.ico")
    if not os.path.exists(drawn):
        os.makedirs(DATA, exist_ok=True)
        save_icon(drawn)
    return drawn


def use_icon(window):
    try:
        window.iconbitmap(icon_file())
    except Exception as error:
        print("Could not set the window icon:", error)


ICONS = {}


def icon_picture(handle):
    """A Windows icon handle as a 48 pixel picture."""
    screen = win32gui.GetDC(0)
    memory = win32gui.CreateCompatibleDC(screen)
    bitmap = win32gui.CreateCompatibleBitmap(screen, 48, 48)
    before = win32gui.SelectObject(memory, bitmap)
    try:
        win32gui.DrawIconEx(memory, 0, 0, handle, 48, 48, 0, None, win32con.DI_NORMAL)
        pixels = create_string_buffer(48 * 48 * 4)
        windll.gdi32.GetBitmapBits(c_void_p(int(bitmap)), len(pixels), pixels)
        return Image.frombuffer("RGBA", (48, 48), pixels.raw, "raw", "BGRA", 0, 1).copy()
    finally:
        win32gui.SelectObject(memory, before)
        win32gui.DeleteDC(memory)
        win32gui.DeleteObject(bitmap)
        win32gui.ReleaseDC(0, screen)


def exe_icon(path):
    """The program's own icon as a CTkImage, or None if it has none."""
    if not path or path in ICONS:
        return ICONS.get(path)
    ICONS[path] = None
    try:
        file, comma, index = path.lstrip("@").rpartition(",")
        if not comma:
            file, index = index, "0"
        large, small = win32gui.ExtractIconEx(os.path.expandvars(file), int(index))
        if large:
            image = icon_picture(large[0])
            if image.getchannel("A").getextrema()[1] == 0:  # old icon, no alpha
                image.putalpha(255)
            ICONS[path] = ctk.CTkImage(image, image, size=(24, 24))
        for handle in large + small:
            win32gui.DestroyIcon(handle)
    except Exception:
        pass  # fall back to a letter
    return ICONS[path]


def session_label(text):
    """Windows stores some names as references such as @file.dll,-123."""
    if text.startswith("@"):
        buffer = create_unicode_buffer(260)
        if windll.shlwapi.SHLoadIndirectString(text, buffer, 260, None) == 0:
            return buffer.value
        return ""
    return text


# --- where things are saved ---
LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DATA = os.path.join(LOCAL, NAME)
SETTINGS = os.path.join(DATA, "settings.json")
BACKUP = os.path.join(DATA, "settings.backup.json")
ICON_DIR = os.path.join(DATA, "icons")
FROZEN = getattr(sys, "frozen", False)  # True inside a packaged .exe
HERE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
# Python from the Microsoft Store quietly keeps its AppData files in here instead
STORE_DATA = os.path.join(glob.escape(LOCAL), "Packages", "PythonSoftwareFoundation.Python.*",
                          "LocalCache", "Local")
DEFAULTS = {"names": {}, "icons": {}, "order": [], "hidden": [], "width": 108,
            "theme": "Near black", "accent": COLOURS["Blue"], "media_colour": "",
            "fader": "Desk", "layout": "Landscape", "player": "Automatic", "player_path": "",
            "browser": "Automatic", "tabs": False, "mic": True, "alphatrack": False,
            "remember": True, "updates": True, "volumes": {}, "tray": False, "device_names": {},
            "hotkey": [0x11, 0x12, 0x4D], "hotkey_label": "Ctrl + Alt + M",
            "louder": [0x11, 0x12, 0x21], "louder_label": "Ctrl + Alt + Page Up",
            "quieter": [0x11, 0x12, 0x22], "quieter_label": "Ctrl + Alt + Page Down"}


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
    found = [os.path.join(LOCAL, "Mixer", "settings.json"),
             *glob.glob(os.path.join(STORE_DATA, NAME, "settings.json")),
             *glob.glob(os.path.join(STORE_DATA, "Mixer", "settings.json"))]
    found = [path for path in found if os.path.exists(path)]
    return [*sorted(found, key=os.path.getmtime, reverse=True),
            os.path.join(HERE, "mixer_settings.json")]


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


# --- starting with Windows ---
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_command(name=NAME):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return ""


def starts_with_windows():
    return bool(startup_command())


def start_with_windows(on):
    if FROZEN:
        command = f'"{sys.executable}"'
    else:
        python = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        command = f'"{python}" "{os.path.abspath(__file__)}"'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command)
            else:
                winreg.DeleteValue(key, NAME)
    except OSError as error:
        print("Could not change starting with Windows:", error)


def update_startup():
    """Point 'Start with Windows' at this app if it still opens the script or a missing file."""
    old, now = startup_command("Mixer"), startup_command()
    programs = re.findall(r'"([^"]+)"', now)
    if old or (now and (FROZEN and "pythonw" in now.lower()
                        or not all(map(os.path.exists, programs)))):
        start_with_windows(True)
    if old:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "Mixer")
        except OSError:
            pass


def short_device(name):
    """'Speakers (2- SDAC)' -> 'SDAC'."""
    inside = re.search(r"\((.*)\)", name or "")
    text = re.sub(r"^\d+- ", "", inside.group(1) if inside else name or "No device")
    return text if len(text) <= 34 else text[:33] + "…"


def package_icon(path):
    """The icon of a Microsoft Store app, such as WhatsApp."""
    try:
        folder = os.path.dirname(path)
        for _ in range(3):
            manifest = os.path.join(folder, "AppxManifest.xml")
            if os.path.exists(manifest):
                break
            folder = os.path.dirname(folder)
        with open(manifest, encoding="utf-8-sig") as file:
            logo = re.search(r'Square44x44Logo="([^"]+)"', file.read()).group(1)
        stem, ext = os.path.splitext(os.path.join(folder, logo.replace("\\", os.sep)))
        files = [f for f in glob.glob(glob.escape(stem) + "*" + ext)
                 if "contrast" not in f and "lightunplated" not in f]
        best = max(files, key=lambda f: ("unplated" in f, os.path.getsize(f)))
        picture = Image.open(best).convert("RGBA")
        return ctk.CTkImage(picture, picture, size=(24, 24))
    except Exception:
        return None


try:
    from winrt.windows.foundation import collections as _collections  # noqa: F401
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Playback)
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
except ImportError:
    MediaManager = Playback = None



def plain(text):
    """'Apple Music' and 'AppleInc.AppleMusicWin' become comparable."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


FIREFOX = "308046b0af4a39cb"  # what Firefox calls itself to Windows


def is_browser_tab(app):
    """True for a browser's own player, False for web apps and other players."""
    return "_crx_" not in app and any(name in app for name in (
        "brave", "chrome", "msedge", "firefox", "opera", "vivaldi", FIREFOX))


async def read_art(thumbnail):
    """The cover picture's raw bytes, or None if the player doesn't supply one."""
    try:
        stream = await thumbnail.open_read_async()
        result = await stream.read_async(Buffer(stream.size), stream.size,
                                         InputStreamOptions.READ_AHEAD)
        return bytes(memoryview(result))
    except Exception as error:
        print("Cover art failed:", error)
        return None


# YouTube Music gets its own browser profile, so Windows treats it as a separate app
# (it keeps the app's old name, because a new folder would mean signing in again)
MUSIC_PROFILE = os.path.join(LOCAL, "MixerMusic")
_music_pids = {}


def in_music_profile(process):
    if process.pid not in _music_pids:
        try:
            found = any("mixermusic" in part.lower()
                        for each in [process, *process.parents()[:2]]
                        for part in each.cmdline())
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


class Media:
    """A list of everything Windows has media controls for, refreshed each second."""

    def __init__(self):
        self.items, self.covers = [], {}
        self.preferred, self.tabs = "", False  # set from the settings
        self.loop = asyncio.new_event_loop()
        if MediaManager:
            threading.Thread(target=self.loop.run_until_complete,
                             args=(self.poll(),), daemon=True).start()

    async def poll(self):
        manager = None
        while True:
            try:
                manager = manager or await MediaManager.request_async()
                current = manager.get_current_session()
                current_id = current.source_app_user_model_id if current else None
                items, window = [], music_window()
                for session in manager.get_sessions():
                    try:
                        info = await session.try_get_media_properties_async()
                        app = session.source_app_user_model_id.lower()
                        yt = ("mixermusic" in app or "_crx_cinhi" in app
                              or "youtubemusic" in plain(app) or bool(
                            window and info.title and info.title.lower() in window[1].lower()))
                        tab = not yt and is_browser_tab(app)
                        art = None
                        if (self.tabs or not tab) and info.thumbnail:
                            art = await self.cover(app, info)
                        playing = session.get_playback_info().playback_status == Playback.PLAYING
                        position = length = 0
                        try:
                            line = session.get_timeline_properties()
                            length = (line.end_time - line.start_time).total_seconds()
                            position = line.position.total_seconds()
                            if playing:  # Windows only updates this now and then
                                position += (datetime.now(timezone.utc)
                                             - line.last_updated_time).total_seconds()
                            position = min(max(position, 0), length)
                        except Exception:
                            pass
                        items.append({"position": position, "length": length,
                            "session": session, "app": app, "title": info.title,
                            "artist": info.artist, "art": art, "yt": yt, "tab": tab,
                            "playing": playing,
                            "current": session.source_app_user_model_id == current_id})
                    except Exception:
                        pass  # that player just closed
                if {m["app"] for m in items} != {m["app"] for m in self.items}:
                    print("Media players:", [m["app"] for m in items])
                self.items = items
            except Exception as error:
                print("Media check failed:", error)
            await asyncio.sleep(1)

    async def cover(self, app, info):
        """A new song's cover can arrive late, so look a few times and then stop."""
        song = (info.title, info.artist)
        known, art, looks = self.covers.get(app, (None, None, 0))
        if known != song:
            art, looks = None, 0
        if looks < 4:
            art = await read_art(info.thumbnail) or art
            self.covers[app] = (song, art, looks + 1)
        return art

    def main(self, tabs=None):
        """The player to show: your chosen one first, and browser tabs only if allowed."""
        tabs = self.tabs if tabs is None else tabs

        def rank(item):
            app = plain(item["app"])
            chosen = (item["yt"] if self.preferred == "YouTube Music"
                      else bool(self.preferred) and plain(self.preferred) in app)
            known = item["yt"] or any(plain(name) in app for name in PLAYERS)
            return item["playing"], chosen, not item["tab"], known, item["current"]
        return max((m for m in self.items if tabs or not m["tab"]), default=None, key=rank)

    def for_app(self, name):
        """The player belonging to one channel."""
        if name == "YouTube Music":
            found = [m for m in self.items if m["yt"]]
        else:
            wanted = plain(name)
            found = [m for m in self.items if not m["yt"] and "_crx_" not in m["app"] and wanted
                     and (wanted in plain(m["app"])
                          or wanted == "firefox" and FIREFOX in m["app"])]
        return max(found, default=None, key=lambda m: m["playing"])

    def channel_of(self, item, names):
        """Which of these channels the player's sound comes out of, or None."""
        app = plain(item["app"])
        if item["yt"] and "YouTube Music" in names:
            return "YouTube Music"
        # a web app, such as Plex installed from Chrome, sounds through its browser
        found = [name for name in names if plain(name) and (
            plain(name) in app or name == "Firefox" and FIREFOX in app)]
        return max(found, default=None, key=len)

    def send(self, item, action, *args):
        async def run():
            await getattr(item["session"], action)(*args)
        asyncio.run_coroutine_threadsafe(run(), self.loop)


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


# Music apps to look for, in the order Automatic prefers them
PLAYERS = ("Spotify", "YouTube Music", "Apple Music", "TIDAL", "Deezer", "Amazon Music", "Qobuz",
           "Plexamp", "MusicBee", "foobar2000", "AIMP", "Winamp", "iTunes", "VLC media player")
APPS_FOLDER = "shell:AppsFolder\\"
_installed = None
BROWSERS = {"Brave": r"BraveSoftware\Brave-Browser\Application\brave.exe",
            "Chrome": r"Google\Chrome\Application\chrome.exe",
            "Edge": r"Microsoft\Edge\Application\msedge.exe",
            "Vivaldi": r"Vivaldi\Application\vivaldi.exe"}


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
            found = glob.glob(os.path.join(glob.escape(menu), "**", "*YouTube Music*.lnk"),
                              recursive=True)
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
        profile = next(iter(glob.glob(os.path.join(STORE_DATA, os.path.basename(profile)))),
                       profile)
    subprocess.Popen([browsers[name], "--user-data-dir=" + profile, "--no-first-run",
                      "--no-default-browser-check", "--app=https://music.youtube.com"])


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


def system_icon(path):
    """Your own system_sounds.png if present, otherwise an icon from Windows."""
    custom = os.path.join(DATA, "system_sounds.png")
    if os.path.exists(custom):
        picture = Image.open(custom).convert("RGBA")
        return ctk.CTkImage(picture, picture, size=(24, 24))
    return exe_icon(path) or exe_icon(os.path.expandvars(r"%SystemRoot%\System32\SndVol.exe"))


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
REAL_NAMES = {"Msedge": "Microsoft Edge", "Vlc": "VLC", "Obs64": "OBS Studio",
              "Ms-teams": "Microsoft Teams", "Applemusic": "Apple Music",
              "AppleMusic": "Apple Music", "Foobar2000": "foobar2000",
              "Steamwebhelper": "Steam (web)"}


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


class App:
    """One app and all its sounds. The lists run side by side, one entry for each sound."""

    def __init__(self, path):
        self.path, self.found, self.pids = path, [], set()

    def settle(self, default, before):
        """Decide which output the app is on, and put its sounds there first."""
        places = [place for place, *_ in self.found]
        playing = [place for place, active, *_ in self.found if active]
        # an app that moved can leave a silent sound behind on its old output
        choices = playing or places
        self.device = next((place for place in (before, default) if place in choices), choices[0])
        self.found.sort(key=lambda sound: sound[0] != self.device)
        self.devices, _, self.volumes, self.meters, self.keys = map(list, zip(*self.found))


def sounds():
    """Yields (output id, sound) for every output that is plugged in, the usual one first."""
    listing = AudioUtilities.GetDeviceEnumerator()
    usual = listing.GetDefaultAudioEndpoint(EDataFlow.eRender.value, ERole.eMultimedia.value)
    usual_id = usual.GetId()
    found = listing.EnumAudioEndpoints(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    others = [found.Item(i) for i in range(found.GetCount())]
    for device in [usual, *(d for d in others if d.GetId() != usual_id)]:
        try:
            place = device.GetId()
            manager = device.Activate(IAudioSessionManager2._iid_, CLSCTX_ALL, None)
            listed = manager.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            controls = [listed.GetSession(i) for i in range(listed.GetCount())]
        except Exception as error:  # unplugged while we were reading it
            print("Could not read an output:", error)
            continue
        for control in controls:
            try:
                yield place, AudioSession(control.QueryInterface(IAudioSessionControl2))
            except Exception:
                pass  # the app has just closed


def app_sessions(default, before):
    """{name: App}. `default` is the usual output, `before` where each app was last time."""
    apps = {}
    for place, session in sounds():
        try:
            state = session.State
            if state == 2:  # expired
                continue
            process, name, path = session.Process, "System sounds", None
            if process:
                name, path = program(process)
                if name == "Svchost":
                    name = session_label(session.DisplayName) or "Device playthrough"
                    path, process = session.IconPath or None, None
            label = (session.DisplayName or "").lower()
            if (not session.Process or name == "Taskhostw"
                    or label.endswith("audiosrv.dll,-202")):
                name, path, process = "System sounds", session.IconPath or None, None
            if not process and place != default:
                continue  # Windows keeps its own sounds on every output; one set is enough
            meter = session._ctl.QueryInterface(IAudioMeterInformation)
            sound = (place, state == 1, session.SimpleAudioVolume, meter,
                     session.InstanceIdentifier)
            app = apps.setdefault(name, App(path))
            app.found.append(sound)
            if process:
                app.pids.add(process.pid)
        except Exception:
            pass  # the app closed while we were reading it
    for name, app in apps.items():
        app.settle(default, before.get(name))
    return apps


# --- an output for each app ---
_output_names = {}


def outputs():
    """{id: name} of the speakers and headphones that are plugged in."""
    found = {d.id: str(d.FriendlyName) for d in AudioUtilities.GetAllDevices(
        EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)}
    _output_names.update(found)
    return found


def output_name(device_id):
    if device_id not in _output_names:
        _output_names[device_id] = ""
        outputs()
    return _output_names[device_id]


class AppOutputs:
    """Tells Windows which output an app should use, as its own Volume mixer page does.

    Microsoft doesn't document this. The numbers are the ones EarTrumpet uses. Windows
    remembers the choice by program, so it stays after Remixer has closed."""
    FACTORY = "Windows.Media.Internal.AudioPolicyConfig"
    KINDS = ("ab3d4648-e242-459f-b02f-541c70306324",  # Windows 11
             "2a59116d-6c4f-45e0-a74f-707e3fef9258")  # Windows 10
    SET, GET, CLEAR = 25, 26, 27  # places in the factory's list of functions
    ROLES = 1, 0  # multimedia, console
    KIND = c_uint32, c_int, c_int, c_void_p  # process, playing or recording, role, output
    BEFORE, AFTER = "\\\\?\\SWD#MMDEVAPI#", "#{e6327cad-dcec-4949-ae8a-991e976a79d2}"

    def __init__(self):
        self.factory = None

    @staticmethod
    def check(result):
        if result < 0:
            raise OSError(f"Windows answered {result & 0xFFFFFFFF:#010x}")

    def text(self, words):
        """A string the way this part of Windows wants it. It has to be freed afterwards."""
        made = c_void_p()
        self.check(windll.combase.WindowsCreateString(c_wchar_p(words), len(words), byref(made)))
        return made

    def free(self, text):
        windll.combase.WindowsDeleteString(text)

    def call(self, place, *kinds):
        """One of the factory's functions, ready to call."""
        if not self.factory:
            name, found = self.text(self.FACTORY), c_void_p()
            try:
                for kind in self.KINDS:
                    wanted = create_string_buffer(uuid.UUID(kind).bytes_le, 16)
                    result = windll.combase.RoGetActivationFactory(name, wanted, byref(found))
                    if result >= 0 and found.value:
                        break
                self.check(result)
            finally:
                self.free(name)
            self.factory = found
        table = cast(self.factory, POINTER(POINTER(c_void_p)))[0]
        function = WINFUNCTYPE(c_int, c_void_p, *kinds)(table[place])
        return lambda *values: self.check(function(self.factory, *values))

    def get(self, pid):
        """The output chosen for an app, or "" if it follows the Windows default."""
        found = c_void_p()
        self.call(self.GET, *self.KIND)(pid, 0, self.ROLES[0], byref(found))
        if not found.value:
            return ""
        try:
            read = windll.combase.WindowsGetStringRawBuffer
            read.restype = c_wchar_p
            text = read(found, None) or ""
        finally:
            self.free(found)
        return text.removeprefix(self.BEFORE).removesuffix(self.AFTER)

    def set(self, pids, device_id):
        """Send an app to an output, or back to the Windows default with ""."""
        function, problem, done = self.call(self.SET, *self.KIND), None, False
        name = self.text(self.BEFORE + device_id + self.AFTER) if device_id else c_void_p()
        try:
            for pid in pids:
                try:
                    for role in self.ROLES:
                        function(pid, 0, role, name)
                    done = True
                except OSError as error:  # one of the app's processes may have just closed
                    problem = error
        finally:
            if device_id:
                self.free(name)
        if not done:
            raise problem or OSError("the app has closed")

    def clear(self):
        """Forget the choice for every app, open or not. That includes choices of microphone."""
        self.call(self.CLEAR)()


class VolumeMemory:
    """Remembers each app's volume, and puts it back when the app returns with another one.

    prefs["volumes"] holds, for each app, the level on every output device and the last one set.
    An app can be on another output than the Windows default, or even on two at once.
    Apps go by their program name, so moving or reinstalling one makes no difference."""
    SETTLE = 5  # seconds in which an app that sets its own volume on opening is put back, once
    HOLD = 10  # seconds a change made outside Remixer has to last before it is remembered

    def __init__(self, app):
        self.app = app
        self.restart()

    def restart(self):
        """Treat the apps that are open now as if Remixer had just started."""
        self.places, self.seen, self.changing, self.starting = {}, {}, {}, True

    def note(self, name, level, device=None):
        """Remember a level, on one output or on all those the app is using."""
        self.changing.pop(name, None)
        places = self.places.get(name)
        if not places:
            return
        saved, level = self.app.prefs["volumes"].setdefault(name, {}), round(level, 3)
        new = dict.fromkeys([device] if device else places, level)
        if device in (None, places[0]):
            new["last"] = level
        if any(saved.get(key) != level for key in new):
            saved.update(new)
            self.app.save_soon()

    def wanted(self, name, level, device):
        """The level an app should return to, or None to leave it where Windows has it."""
        saved = self.app.prefs["volumes"].get(name, {})
        if level > 0.995:  # full volume is what Windows gives an app it doesn't know
            return saved.get(device, saved.get("last"))
        # anything else was chosen by someone, perhaps while Remixer was closed
        return None if self.starting else saved.get(device)

    def check(self, apps):
        """Look at every app's volume, once per refresh."""
        now, seen = time.monotonic(), {}
        self.places = {name: app.devices for name, app in apps.items()}
        for name, app in apps.items():
            for volume, key, device in zip(app.volumes, app.keys, app.devices):
                try:
                    seen[key] = self.look(name, volume, self.seen.get(key), now, device)
                except Exception:
                    pass  # the app closed while we were reading it
        self.seen, self.starting = seen, False
        for name, (level, since, device) in list(self.changing.items()):
            if name not in apps:
                del self.changing[name]
            elif now - since >= self.HOLD:
                self.note(name, level, device)

    def look(self, name, volume, before, now, device):
        """Returns the level, and until when the app is still settling in."""
        level = volume.GetMasterVolume()
        if before is None:
            if name in self.changing:
                return level, 0
            goal = self.wanted(name, level, device)
            if goal is None or not self.app.prefs["remember"]:
                self.note(name, level, device)
                return level, 0
            if abs(goal - level) > 0.005:
                volume.SetMasterVolume(goal, None)
            self.note(name, goal, device)
            return goal, 0 if self.starting else now + self.SETTLE
        old, settling = before
        if abs(level - old) <= 0.005:
            return old, settling
        goal = self.app.prefs["volumes"].get(name, {}).get(device)
        if goal is not None and abs(level - goal) <= 0.005:  # set here, or back to normal
            self.changing.pop(name, None)
        elif goal is not None and now < settling and self.app.prefs["remember"]:
            volume.SetMasterVolume(goal, None)
            return goal, 0
        else:
            self.changing[name] = level, now, device
        return level, settling


def device_controls(device):
    """Volume control and level meter for a whole device."""
    raw = device._dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
    return device.EndpointVolume, raw.QueryInterface(IAudioMeterInformation)


def button(parent, **options):
    return ctk.CTkButton(parent, width=68, height=28, fg_color=TRACK,
                         hover_color=HOVER, text_color=TEXT, **options)


try:
    import sounddevice as sd
except (ImportError, OSError):
    sd = None


class MicMeter:
    """Windows only meters a mic while something is listening, so listen for the level."""

    def __init__(self):
        self.stream, self.device, self.peak = None, None, 0

    def follow(self, device_id, wanted):
        if not sd or (device_id if wanted else None) == self.device:
            return
        if self.stream:
            self.stream.close()
        self.stream, self.peak, self.device = None, 0, device_id if wanted else None
        if not wanted:
            return
        try:
            sd._terminate()  # re-read devices in case the default changed
            sd._initialize()
            self.stream = sd.RawInputStream(channels=1, dtype="int16", callback=self.hear,
                samplerate=sd.query_devices(kind="input")["default_samplerate"])
            self.stream.start()
        except Exception as error:
            print("Mic meter can't open the mic:", error)

    def hear(self, data, *_):
        samples = array("h", bytes(data))
        self.peak = max(map(abs, samples), default=0) / 32768

    def GetPeakValue(self):
        return self.peak


def shorten(text, limit):
    return text if len(text) <= limit else text[:max(limit - 1, 1)].rstrip() + "…"


class Fader(tk.Canvas):
    """A fader with a level meter beside it, upright or lying down."""
    meters_on = True
    style = "Desk"

    def __init__(self, parent, colour, on_change, upright=True):
        scale = parent.winfo_fpixels("1i") / 96  # Windows display scaling
        self.k, self.upright = scale * (1 if upright else 0.75), upright
        size = (84, 150) if upright else (80, 46)
        super().__init__(parent, width=int(size[0] * scale), height=int(size[1] * scale),
                         bg=CARD, highlightthickness=0, cursor="hand2")
        self.colour, self.on_change = colour, on_change
        self.level, self.shown, self.muted = 0, 0, False
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self.drag)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<MouseWheel>", self.wheel)

    def spot(self, level):
        """Where a level from 0 to 1 sits along the fader."""
        margin = 24 * self.k
        if self.upright:
            return self.winfo_height() - margin - (self.winfo_height() - 2 * margin) * level
        return margin + (self.winfo_width() - 2 * margin) * level

    def box(self, along1, across1, along2, across2):
        """Canvas coordinates; `across` is measured from the middle of the groove."""
        middle = (self.winfo_width() if self.upright else self.winfo_height()) / 2 - 7 * self.k
        along = sorted((along1, along2))
        across = sorted((middle + across1 * self.k, middle + across2 * self.k))
        if self.upright:
            return across[0], along[0], across[1], along[1]
        return along[0], across[0], along[1], across[1]

    def rounded(self, along1, across1, along2, across2, radius, **options):
        x1, y1, x2, y2 = self.box(along1, across1, along2, across2)
        r = min(radius * self.k, (x2 - x1) / 2, (y2 - y1) / 2)
        self.create_polygon(
            (x1+r, y1, x2-r, y1, x2, y1, x2, y1+r, x2, y2-r, x2, y2, x2-r, y2,
             x1+r, y2, x1, y2, x1, y2-r, x1, y1+r, x1, y1), smooth=True, **options)

    def drag(self, event):
        start, end = self.spot(0), self.spot(1)
        place = event.y if self.upright else event.x
        self.change((place - start) / ((end - start) or 1))

    def wheel(self, event):
        self.change(self.level + event.delta / 6000)
        return "break"  # don't scroll the list of channels as well

    def change(self, level):
        self.on_change(min(max(level, 0), 1))

    def set_level(self, level, muted):
        if (level, muted) != (self.level, self.muted):
            self.level, self.muted = level, muted
            self.redraw()

    def redraw(self):
        self.delete("all")
        k, low, high, at = self.k, self.spot(0), self.spot(1), self.spot(self.level)
        colour = DIM if self.muted else self.colour
        if Fader.style == "Slim":
            self.rounded(low, -2.5, high, 2.5, 2.5, fill=TRACK)
            self.rounded(low, -2.5, at, 2.5, 2.5, fill=colour)
            self.rounded(at - 9 * k, -14, at + 9 * k, 14, 9, fill=self["bg"])
            self.rounded(at - 6 * k, -11, at + 6 * k, 11, 6, fill=colour)
        elif Fader.style == "Block":
            self.rounded(low, -14, high, 14, 7, fill=TRACK)
            self.rounded(low, -14, at, 14, 7, fill=mix(colour, self["bg"], 0.45))
            self.rounded(at - 3 * k, -16, at + 3 * k, 16, 3, fill=colour)
        else:
            for step in range(11):  # scale marks every 10%
                place = self.spot(step / 10)
                self.create_line(*self.box(place, -23 if step % 5 == 0 else -19, place, -14),
                                 fill=HOVER)
            self.create_rectangle(*self.box(low, -3, high, 3), fill=SLOT, outline=TRACK)
            self.rounded(at - 18 * k, -15, at + 22 * k, 17, 11, fill=SHADOW)
            self.rounded(at - 21 * k, -17, at + 19 * k, 15, 11, fill=CAP, outline=CAP_EDGE)
            for offset in (-13, -8, 7, 12):
                place = at + offset * k
                self.create_line(*self.box(place, -9, place, 7), fill=CAP_LINE,
                                 width=2 * k, capstyle="round")
            self.rounded(at - 3 * k, -17, at + 2 * k, 15, 2, fill=colour)
        self.create_rectangle(*self.box(low, 30, high, 37), fill=SLOT, outline="",
                              state="normal" if Fader.meters_on else "hidden")
        self.create_rectangle(0, 0, 0, 0, outline="", tags="meter")
        self.paint_meter()

    def draw_meter(self, peak):
        before = self.shown
        self.shown = max(0 if self.muted else peak ** 0.5, self.shown * 0.82)
        if self.shown < 0.04:
            self.shown = 0
        if self.shown != before:
            self.paint_meter()

    def paint_meter(self):
        self.coords("meter", *self.box(self.spot(0), 30, self.spot(min(self.shown, 1)), 37))
        self.itemconfigure("meter", fill=RED if self.shown > 0.92 else GREEN,
                           state="normal" if self.shown and Fader.meters_on else "hidden")


def symbol_button(parent, symbol, action, width=46, height=38, size=18, **colours):
    options = {"fg_color": TRACK, "hover_color": HOVER, "text_color": TEXT, **colours}
    return ctk.CTkButton(parent, text=symbol, width=width, height=height, command=action,
                         font=("Segoe MDL2 Assets", size), **options)


def fetch(address):
    """(status, contents) of a web address. It goes through Windows, which looks after the
    certificates, so the packaged app doesn't have to carry its own."""
    import pythoncom
    from win32com.client import dynamic
    pythoncom.CoInitialize()
    try:
        request = dynamic.Dispatch("WinHttp.WinHttpRequest.5.1")
        request.SetTimeouts(5000, 5000, 10000, 30000)
        request.Open("GET", address, False)
        request.SetRequestHeader("User-Agent", NAME)
        request.Send()
        return request.Status, bytes(request.ResponseBody or b"")
    finally:
        request = None
        pythoncom.CoUninitialize()


class Updates:
    """Looks for a newer release on GitHub. The work happens on threads of its own, and the
    window reads `busy`, `status` and `version` to see how it went."""
    FOLDER = os.path.join(DATA, "update")

    def __init__(self):
        self.busy, self.status = False, ""
        self.version = self.digest = ""  # the newer version, and the checksum of its installer
        self.setup = None  # the downloaded installer, once it can be run

    @property
    def page(self):
        """The release with its patch notes."""
        return f"https://github.com/{REPO}/releases/tag/v{self.version}"

    @property
    def automatic(self):
        """Only an installed copy can replace itself; the others get the download page."""
        return bool(FROZEN and self.digest and os.path.exists(os.path.join(HERE, "unins000.exe")))

    def start(self, job, status):
        self.busy, self.status = True, status

        def work():
            try:
                self.status = job()
            except Exception as error:  # no internet, or GitHub is having a bad day
                print("Update problem:", error)
                self.status = "Couldn't reach GitHub. Try again later."
            self.busy = False
        threading.Thread(target=work, daemon=True).start()

    def check(self):
        if REPO:
            self.start(self.look, "Checking…")
        else:
            self.status = f"{NAME} isn't on GitHub yet."

    def look(self):
        shutil.rmtree(self.FOLDER, ignore_errors=True)  # the installer of the last update
        status, found = fetch(f"https://api.github.com/repos/{REPO}/releases/latest")
        if status == 404:
            return "No releases yet."
        if status != 200:
            raise OSError(f"GitHub answered {status}")
        release = json.loads(found)
        tag = re.fullmatch(r"v(\d+\.\d+\.\d+)", release["tag_name"])
        if not tag:
            raise ValueError("unexpected release name")
        new, own = ([int(n) for n in v.split(".")] for v in (tag[1], VERSION))
        self.version = self.digest = ""
        if new <= own:
            return "You have the latest version."
        for file in release.get("assets", ()):
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", file.get("digest") or "")
            if file["name"] == self.file_name(tag[1]) and digest:
                self.digest = digest[1]
        self.version = tag[1]
        return f"Version {self.version} is available."

    @staticmethod
    def file_name(version):
        return f"{NAME}-{version}-Setup.exe"

    def download(self):
        self.start(self.get_setup, "Downloading…")

    def get_setup(self):
        name = self.file_name(self.version)
        status, setup = fetch(f"https://github.com/{REPO}/releases/download/v{self.version}/{name}")
        if status != 200:
            raise OSError(f"GitHub answered {status}")
        if hashlib.sha256(setup).hexdigest() != self.digest:
            print("The update didn't match its checksum")
            return "The download was damaged, so it wasn't used."
        os.makedirs(self.FOLDER, exist_ok=True)
        path = os.path.join(self.FOLDER, name)
        with open(path, "wb") as file:
            file.write(setup)
        self.setup = path
        return "Installing…"

    def install(self):
        """The last thing Remixer does. The installer waits for it to close, then reopens it."""
        # the new Remixer must not take these for its own
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
        try:
            subprocess.Popen([self.setup, "/SILENT", "/NORESTART", "/reopen=1"], env=clean)
        except OSError as error:  # blocked by Windows, for example
            print("Could not start the update:", error)
            webbrowser.open(self.page)


class Tip:
    """A small label that appears after resting the mouse on a button."""

    def __init__(self, widget, text):
        self.widget, self.text = widget, text  # text can be a function, for labels that change
        self.root, self.window, self.waiting = widget.winfo_toplevel(), None, None
        widget.bind("<Enter>", lambda e: self.plan(500, self.show), add=True)
        # crossing from a button's edge to its symbol also counts as leaving, so wait a moment
        widget.bind("<Leave>", lambda e: self.plan(60, self.hide), add=True)
        widget.bind("<Button-1>", lambda e: self.hide(), add=True)
        widget.bind("<Destroy>", lambda e: self.hide(), add=True)

    def plan(self, delay, action):
        if self.waiting:
            self.root.after_cancel(self.waiting)
        self.waiting = self.root.after(delay, action)

    def hide(self):
        if self.waiting:
            self.root.after_cancel(self.waiting)
        if self.window:
            self.window.destroy()
        self.waiting = self.window = None

    def show(self):
        self.waiting = None
        if self.window or not self.widget.winfo_exists():
            return
        scale = self.widget.winfo_fpixels("1i") / 96
        self.window = tip = tk.Toplevel(self.root, bg=HOVER)  # the edge shows as a thin border
        tip.withdraw()
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tk.Label(tip, text=self.text() if callable(self.text) else self.text, bg=CARD, fg=TEXT,
                 font=(FAMILY, 9), padx=int(8 * scale), pady=int(4 * scale)).pack(padx=1, pady=1)
        tip.update_idletasks()
        width, height, gap = tip.winfo_reqwidth(), tip.winfo_reqheight(), int(6 * scale)
        left, top, right, _ = work_area(self.root)
        x = self.widget.winfo_rootx() + (self.widget.winfo_width() - width) // 2
        y = self.widget.winfo_rooty() - height - gap
        if y < top:  # no room above
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + gap
        tip.geometry(f"+{max(min(x, right - width - 4), left + 4)}+{y}")
        tip.deiconify()


class Strip(ctk.CTkFrame):
    """One channel: a column in landscape, a row in portrait."""

    def __init__(self, parent, name, path, colour, on_volume, on_mute, glyph=None, upright=True):
        super().__init__(parent, width=108, height=66, fg_color=CARD, corner_radius=10)
        self.upright, self.on_volume, self.on_mute = upright, on_volume, on_mute
        self.muted, self.state_shown, self.media_shown = False, None, None
        self.meters, self.scale_meter = [], True
        self.connected = True  # False only for a microphone that isn't there
        self.label, self.has_icon = name, False
        self.output, self.solo = "", False
        self.device = None  # Master and the mic: the (id, Windows name) of what they control
        image = system_icon(path) if name == "System sounds" else (
            exe_icon(path) or (path and package_icon(path)))
        self.icon_label = ctk.CTkLabel(
            self, image=image or None, text="" if image else glyph or name[0], width=36, height=36,
            corner_radius=8, font=("Segoe MDL2 Assets", 20) if glyph else FONT,
            text_color=colour, fg_color="transparent" if image else TRACK)
        self.fader = Fader(self, colour, self.moved, upright)
        self.percent = ctk.CTkLabel(self, text="", width=40, font=SMALL, text_color=DIM)
        self.grip = tk.Frame(self, width=8, bg=CARD, cursor="sb_h_double_arrow")
        (self.build_column if upright else self.build_row)()

    def build_column(self):
        self.pack_propagate(False)
        self.icon_label.pack(pady=(10, 2))
        self.title_label = ctk.CTkLabel(self, text="", width=90, font=SMALL, text_color=TEXT)
        self.title_label.pack(padx=4)
        space = ctk.CTkFrame(self, height=32, fg_color="transparent")
        space.pack(fill="x", padx=4)
        space.pack_propagate(False)
        self.subtitle = ctk.CTkLabel(space, text="", width=100, height=32, wraplength=100,
                                     font=(FAMILY, 11), text_color=DIM)
        self.subtitle.pack(side="top")
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", pady=(4, 10), padx=2)
        self.add_buttons(bottom)
        self.button.pack(side="right")
        self.percent.pack(side="bottom")
        self.fader.pack(fill="both", expand=True, padx=4)
        self.grip.place(relx=1, x=-4, rely=0.42, relheight=0.72, anchor="e")

    def build_row(self):
        self.pack_propagate(False)
        # fixed boxes, so every fader starts and ends at the same place
        box = ctk.CTkFrame(self, width=36, height=36, fg_color="transparent")
        box.pack(side="left", padx=(10, 6))
        self.icon_label.place(in_=box, relx=0.5, rely=0.5, anchor="center")
        self.icon_label.lift()
        words = ctk.CTkFrame(self, width=98, height=40, fg_color="transparent")
        words.pack(side="left")
        words.pack_propagate(False)
        self.title_label = ctk.CTkLabel(words, text="", height=20, font=SMALL,
                                        text_color=TEXT, anchor="w")
        self.title_label.pack(fill="x")
        self.subtitle = ctk.CTkLabel(words, text="", height=16, font=(FAMILY, 11),
                                     text_color=DIM, anchor="w")
        self.subtitle.pack(fill="x")
        slot = ctk.CTkFrame(self, width=66, height=30, fg_color="transparent")
        slot.pack(side="right", padx=(2, 10))
        slot.pack_propagate(False)
        self.add_buttons(slot)
        self.button.pack(side="right")
        self.percent.pack(side="right")
        self.fader.pack(side="left", fill="x", expand=True, padx=2)

    def add_buttons(self, parent):
        # words in a column; speaker symbols in a row, where space is tight
        self.words = ("Mute", "Unmute") if self.upright else ("\ue767", "\ue74f")
        self.button = ctk.CTkButton(parent, text=self.words[0], height=28, fg_color=TRACK,
                                    font=(FAMILY, 13) if self.upright
                                    else ("Segoe MDL2 Assets", 13),
                                    width=68 if self.upright else 66, hover_color=HOVER,
                                    text_color=TEXT, command=self.toggle)
        self.play = symbol_button(parent, "", None, 28, 28, 12, fg_color=MEDIA_SOFT,
                                  hover_color=MEDIA_HOVER, text_color=MEDIA)
        # the button's words, colour and text colour: normally, then while muted
        self.looks = (self.words[0], TRACK, TEXT), (self.words[1], RED, "#eef0f4")

    def show_live(self):
        """For the mic: red while it is live, green while it is muted."""
        self.looks = ("Live", MIC_LIVE, MIC_TEXT), ("Muted", MIC_MUTED, MIC_TEXT)
        self.button.configure(font=(FAMILY, 13))

    def show(self, level, muted):
        muted = bool(muted)
        if (level, muted, self.connected) == self.state_shown:
            return  # nothing to redraw
        self.state_shown, self.muted = (level, muted, self.connected), muted
        words, fill, colour = self.looks[muted] if self.connected else ("No mic", TRACK, TEXT)
        self.fader.set_level(level, muted)
        self.show_percent()
        self.button.configure(text=words, fg_color=fill, text_color=colour,
                              hover_color=HOVER if fill == TRACK else mix(fill, "#000000", 0.82))

    def show_percent(self):
        """The volume, marked in the accent colour while this is the app playing solo."""
        text = f"{round(self.fader.level * 100)}%"
        if self.solo:  # a row has no room for both
            text = f"Solo  {text}" if self.upright else "Solo"
        self.percent.configure(text=text, text_color=ACCENT if self.solo else DIM)

    def set_solo(self, on):
        if on != self.solo:
            self.solo = on
            self.show_percent()

    def set_output(self, text):
        """Name the output of an app that isn't on the usual one, when no song is shown."""
        if text != self.output:
            self.output = text
            if not self.media_shown:
                self.set_subtitle(text)

    def set_width(self, width):
        if not self.upright:
            self.title_label.configure(text=shorten(self.label, 15))
            return
        self.configure(width=width)
        self.title_label.configure(width=width - 14,
                                   text=shorten(self.label, max(int(width / 7.5), 8)))
        self.subtitle.configure(width=width - 14, wraplength=width - 14)

    def highlight(self, on):
        """Tint and outline the whole tile while it is the one on the AlphaTrack's fader."""
        tile = mix(ACCENT, CARD, 0.2) if on else CARD
        # an accent too close to the theme's own colours is moved towards the text colour
        edges = (mix(ACCENT, TEXT, amount / 5) for amount in range(5, 0, -1))
        edge = next((e for e in edges if min(contrast(e, CARD), contrast(e, BG)) > 3), TEXT)
        self.configure(fg_color=tile, border_width=2 if on else 0, border_color=edge)
        self.grip.configure(bg=tile)
        self.fader.configure(bg=tile)
        self.fader.redraw()

    def set_subtitle(self, text):
        text = shorten(text, 36 if self.upright else 15)
        if text != self.subtitle.cget("text"):
            self.subtitle.configure(text=text)

    def set_media(self, item, player):
        """Show a play/pause button and the title it controls."""
        shown = (item["title"], item["playing"]) if item else None
        if item:  # keep the button pointed at the newest session
            self.play.configure(command=lambda: player.send(item, "try_toggle_play_pause_async"))
        if shown == self.media_shown:
            return
        self.media_shown = shown
        if not item:
            self.play.pack_forget()
            self.button.configure(width=68 if self.upright else 66)
            self.set_subtitle(self.output)
            return
        self.button.configure(width=48 if self.upright else 34)
        self.play.configure(text="\ue769" if item["playing"] else "\ue768")
        self.play.pack(side="left", padx=(0, 3))
        self.set_subtitle(shorten(item["title"] or "Media", 28))

    def moved(self, level):
        self.on_volume(level)
        self.show(level, self.muted)

    def toggle(self):
        self.on_mute(not self.muted)
        self.show(self.fader.level, not self.muted)

    def peak(self):
        """How loud it is now, from 0 to 1."""
        try:
            return max((m.GetPeakValue() for m in self.meters), default=0)
        except Exception:
            return 0  # app or device just went away

    def animate(self):
        try:
            peak = max((m.GetPeakValue() for m in self.meters), default=0)
            # Windows reads app and speaker levels before their own volume is applied
            self.fader.draw_meter(peak * self.fader.level if self.scale_meter else peak)
        except Exception:
            pass  # app or device just went away


def work_area(window):
    """(left, top, right, bottom) of the usable part of the monitor `window` is on."""
    try:
        handle = win32api.MonitorFromWindow(window.winfo_id(), 2)  # 2 = nearest
        return win32api.GetMonitorInfo(handle)["Work"]
    except Exception:
        return 0, 0, window.winfo_screenwidth(), window.winfo_screenheight()


def paint_title_bar(window):
    """Match the Windows 11 title bar to the background."""
    try:
        hwnd = windll.user32.GetParent(window.winfo_id())
        dark = c_int(BG < "#8")  # light or dark buttons
        windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(dark), 4)
        for attribute, colour in ((35, BG), (36, TEXT)):
            value = c_int(int(colour[5:] + colour[3:5] + colour[1:3], 16))  # Windows wants BGR
            windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, byref(value), 4)
    except Exception:
        pass  # Windows 10, or the window has just closed


def key_down(key):
    return bool(windll.user32.GetAsyncKeyState(key) & 0x8000)


def edition():
    """Different for every version of this file, so that a new one can replace an old one."""
    try:
        with open(sys.executable if FROZEN else __file__, "rb") as file:
            return f"{NAME} {VERSION} {zlib.crc32(file.read()):08x}"
    except OSError:
        return NAME


class Tray:
    """The icon by the clock. It has its own thread, which only leaves words in `heard`."""
    CLASS, EDITION = "RemixerTray", edition()  # read at the start: the file may change later
    CLICKED, SHOW = 0x400 + 20, 0x400 + 21  # messages: the icon was clicked, open the window
    ITEMS = {1: "show", 2: "mic", 3: "settings", 4: "quit"}

    def __init__(self):
        self.heard, self.thread, self.window = deque(), None, None
        self.ready = False  # True while the icon is really there
        self.mic = ""  # what the menu says about the microphone

    def switch(self, on):
        if on and not self.thread:
            started = threading.Event()
            self.thread = threading.Thread(target=self.run, args=(started,), daemon=True)
            self.thread.start()
            started.wait(3)
        elif not on and self.thread:
            if self.window:
                try:
                    win32gui.PostMessage(self.window, win32con.WM_CLOSE, 0, 0)
                except Exception:
                    pass
            self.thread.join(1)
            self.thread = None

    def run(self, started):
        try:
            kind = win32gui.WNDCLASS()
            kind.hInstance = win32api.GetModuleHandle(None)
            kind.lpszClassName = self.CLASS
            kind.lpfnWndProc = {
                self.CLICKED: self.clicked, self.SHOW: self.asked,
                win32con.WM_COMMAND: self.chosen, win32con.WM_DESTROY: self.gone,
                # Windows sends this when its taskbar starts, or restarts after a crash
                win32gui.RegisterWindowMessage("TaskbarCreated"): self.add}
            win32gui.RegisterClass(kind)
            size = win32api.GetSystemMetrics(win32con.SM_CXSMICON)
            self.icon = win32gui.LoadImage(0, icon_file(), win32con.IMAGE_ICON, size, size,
                                           win32con.LR_LOADFROMFILE)
            self.window = win32gui.CreateWindow(self.CLASS, self.EDITION, 0, 0, 0, 0, 0, 0, 0,
                                                kind.hInstance, None)
            self.add()
            started.set()
            win32gui.PumpMessages()
            win32gui.UnregisterClass(self.CLASS, kind.hInstance)
            win32gui.DestroyIcon(self.icon)
        except Exception as error:
            print("Tray icon problem:", error)
        finally:
            self.window, self.ready = None, False
            started.set()

    def add(self, *_):
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, (
                self.window, 0, win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
                self.CLICKED, self.icon, NAME))
            self.ready = True
        except Exception as error:  # no taskbar yet; it calls when it is there
            self.ready = False
            print("Could not add the tray icon:", error)
        return 0

    def asked(self, *_):
        self.heard.append("show")
        return 0

    def clicked(self, window, message, wide, what):
        if what == win32con.WM_LBUTTONUP:
            self.heard.append("show")
        elif what == win32con.WM_RBUTTONUP:
            menu = win32gui.CreatePopupMenu()
            for number, text in ((1, "Open " + NAME), (2, self.mic), (3, "Settings"),
                                 (0, ""), (4, "Quit " + NAME)):
                if text:
                    win32gui.AppendMenu(menu, win32con.MF_STRING, number, text)
                elif not number:
                    win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            try:
                win32gui.SetForegroundWindow(window)  # or a click elsewhere won't close the menu
            except Exception:
                pass
            x, y = win32gui.GetCursorPos()
            win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN | win32con.TPM_RIGHTBUTTON,
                                    x, y, 0, window, None)
            win32gui.PostMessage(window, win32con.WM_NULL, 0, 0)
            win32gui.DestroyMenu(menu)
        return 0

    def chosen(self, window, message, wide, what):
        word = self.ITEMS.get(wide & 0xFFFF)
        if word:
            self.heard.append(word)
        return 0

    def gone(self, window, *_):
        self.ready = False
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (window, 0))
        except Exception:
            pass  # the taskbar went first
        win32gui.PostQuitMessage(0)
        return 0


class TrackLink:
    """Talks to the AlphaTrack straight over USB, through WinUSB.

    The rest of Remixer uses the messages in Frontier's "AlphaTrack Native Mode MIDI Interface
    Description", and they are translated here to what goes down the cable. To it go
    [0, 0, light, on], [0, 1, part of the screen, 4 letters] and [0, 2, fader high, low]. From it
    come 12 bytes: 0, state, 4 of buttons, fader high, low, 3 knobs and the touch strip."""
    HEAR, SPEAK = 0x81, 0x02
    # the note for each button, in the order of their bits
    BUTTONS = bytes.fromhex("5b5f5c5e5d4632575658103936383708"
                            "4a2a2b2900222c2120747b78797a6867")
    LIGHTS = {0x2C: 0, 0x58: 1, 0x37: 2, 0x29: 3, 0x57: 4, 0x36: 5, 0x2A: 6, 0x46: 9, 0x10: 10,
              0x08: 11, 0x00: 12, 0x4E: 13, 0x4B: 14, 0x73: 15, 0x4A: 16, 0x39: 17, 0x5F: 18,
              0x32: 19, 0x2B: 20, 0x38: 21, 0x56: 22}

    def __init__(self, path, heard, orders):
        self.heard, self.orders, self.gone, self.closing = heard, orders, False, False
        self.awake, self.state = True, None
        self.buttons, self.place, self.strip = 0, None, None
        self.letters = bytearray(b" " * 32)
        self.system = WinDLL("kernel32", use_last_error=True)
        self.system.CreateFileW.argtypes = [c_wchar_p, c_uint32, c_uint32, c_void_p, c_uint32,
                                            c_uint32, c_void_p]
        self.system.CreateFileW.restype = c_void_p
        self.system.CloseHandle.argtypes = [c_void_p]
        self.usb = usb = WinDLL("winusb", use_last_error=True)
        usb.WinUsb_Initialize.argtypes = [c_void_p, c_void_p]
        usb.WinUsb_Free.argtypes = [c_void_p]
        usb.WinUsb_AbortPipe.argtypes = [c_void_p, c_uint8]
        usb.WinUsb_SetPipePolicy.argtypes = [c_void_p, c_uint8, c_uint32, c_uint32, c_void_p]
        usb.WinUsb_ReadPipe.argtypes = usb.WinUsb_WritePipe.argtypes = [
            c_void_p, c_uint8, c_void_p, c_uint32, c_void_p, c_void_p]
        # read and write, shared, must exist already, able to do both at once
        self.file = self.system.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000080, None)
        if self.file in (None, c_void_p(-1).value):
            raise OSError(get_last_error(), "could not open it")
        self.port = c_void_p()
        if not usb.WinUsb_Initialize(self.file, byref(self.port)):
            error = get_last_error()
            self.system.CloseHandle(self.file)
            raise OSError(error, "WinUSB could not open it")
        # 3 = give up on sending after this many milliseconds
        usb.WinUsb_SetPipePolicy(self.port, self.SPEAK, 3, 4, byref(c_uint32(400)))
        self.reader = threading.Thread(target=self.listen, daemon=True)

    def listen(self):
        """Its own thread, asleep until the controller has something to say."""
        data, size = create_string_buffer(64), c_uint32()
        while not self.closing and self.usb.WinUsb_ReadPipe(self.port, self.HEAR, data, 64,
                                                            byref(size), None):
            if size.value >= 12:
                self.hear(data.raw[:12])
        if not self.closing:
            self.gone = True
            self.orders.put(b"")

    def hear(self, packet):
        state, before, self.state = packet[1], self.state, packet[1]
        if state == 0xFF:  # not ready, or busy with its own settings
            self.awake = False
            return
        if not self.awake or (state == 1 and before != 1):
            self.awake = True
            self.renew()
        say = lambda a, b, c: self.heard.append(a | b << 8 | c << 16)
        buttons = int.from_bytes(packet[2:6], "little")
        changed, self.buttons = buttons ^ self.buttons, buttons
        # a touch comes before the fader's move and letting go after it
        for down in (True, False):
            for bit, note in enumerate(self.BUTTONS):
                if changed >> bit & 1 and bool(buttons >> bit & 1) == down:
                    say(0x90, note, 127 if down else 0)
            place = (packet[6] << 8 | packet[7]) >> 6
            if down and place != self.place:
                self.place = place
                say(0xE0, (place & 7) << 4, place >> 3)
            # without a finger on it (bits 25 and 26), the strip's place means nothing
            strip = packet[11] >> 1 if buttons >> 25 & 3 else None
            if down and strip != self.strip:
                self.strip = strip
                if strip is not None:
                    say(0xE9, 0, strip)
        for knob, ticks in enumerate(packet[8:11]):
            if ticks:
                say(0xB0, 0x10 + knob, min(ticks, 63) if ticks < 128 else 64 | min(256 - ticks, 63))

    def write(self, message):
        """False when it has gone."""
        for packet in self.translate(message) if message else ():
            if not self.awake or self.gone:
                break
            size = c_uint32()
            if not self.usb.WinUsb_WritePipe(self.port, self.SPEAK, packet, len(packet),
                                             byref(size), None):
                if get_last_error() != 121:
                    return False
                self.awake = False  # too slow: wait until it says something
        return not self.gone

    def translate(self, message):
        kind, one, two = message[:3]
        if kind == 0x90 and one in self.LIGHTS:
            return [bytes((0, 0, self.LIGHTS[one], two > 0))]
        if kind == 0xE0:
            place = (two << 3 | one >> 4) << 6
            return [bytes((0, 2, place >> 8, place & 255))]
        if message.startswith(AlphaTrack.SCREEN):
            start, text = message[6], message[7:-1]
            self.letters[start:start + len(text)] = text
            return [bytes((0, 1, part)) + self.letters[part * 4:part * 4 + 4]
                    for part in range(start // 4, (start + len(text) + 3) // 4)]
        return []

    def close(self):
        self.closing = True
        for _ in range(20):
            if not self.reader.is_alive():
                break
            self.usb.WinUsb_AbortPipe(self.port, self.HEAR)
            self.reader.join(0.02)
        self.usb.WinUsb_Free(self.port)
        self.system.CloseHandle(self.file)


class AlphaTrack:
    """Finds a Frontier Design AlphaTrack, a desk controller with one motorised fader, and passes
    messages to and from it.

    Windows 11 blocks Frontier's own driver, so it is used through WinUSB, which is part of
    Windows. A small thread looks for it and does all the sending, so a slow or unplugged
    controller can't hold up the mixer."""
    SCREEN = bytes.fromhex("f0 00 01 40 20 00")
    USB = r"SYSTEM\CurrentControlSet\Enum\USB\VID_165B&PID_FAD1"
    # the name Remixer finds it by, then ones that Windows may have given it already
    NAME = "{43e4c114-48b8-4126-99a5-4cc4ecb73ee1}"
    NAMES = (NAME, "{dee824ef-729b-4a0e-9c14-b7117d33a817}",
             "{a5dcbf10-6530-11d2-901f-00c04fb951ed}")

    def __init__(self):
        self.heard, self.orders, self.thread = deque(), None, None
        self.connected, self.session, self.status = False, 0, ""
        self.need, self.lost = "", False  # the button to show in Settings, if any

    def switch(self, on):
        if on and not self.orders:
            self.orders, self.status = queue.SimpleQueue(), "Looking for it…"
            self.thread = threading.Thread(target=self.run, args=(self.orders,), daemon=True)
            self.thread.start()
        elif not on and self.orders:
            self.orders.put(None)
            self.orders, self.status, self.need = None, "", ""

    def send(self, message):
        if self.connected and self.orders:
            self.orders.put(bytes(message))

    def set_up(self):
        """The one-time steps in Settings. Windows asks before anything changes."""
        if self.need == "Device Manager":
            os.startfile("devmgmt.msc")
            return
        device = self.device()
        if device and '"' not in device["id"]:
            key = rf"HKLM\SYSTEM\CurrentControlSet\Enum\{device['id']}\Device Parameters"
            windll.shell32.ShellExecuteW(
                None, "runas", os.path.expandvars(r"%SystemRoot%\System32\reg.exe"),
                f'add "{key}" /v DeviceInterfaceGUIDs /t REG_MULTI_SZ /d {self.NAME} /f', None, 0)

    # --- everything below runs in the thread ---
    def run(self, orders):
        try:
            while self.serve(orders):
                pass
        except Exception as error:
            self.connected, self.status = False, "Something went wrong with it"
            print("AlphaTrack stopped:", error)

    def serve(self, orders):
        """Connect if it's there, then pass messages on. False when switched off."""
        link = None if self.lost else self.open(orders)
        self.lost = False
        try:
            while True:
                try:
                    order = orders.get(timeout=None if link else 2)
                except queue.Empty:
                    return True  # look again
                if order is None:
                    return False
                if link and not link.write(order):
                    print("AlphaTrack stopped answering")
                    self.lost, self.status = True, "Looking for it…"  # rest before trying again
                    return True
        finally:
            if link:
                self.connected = False
                link.close()

    def open(self, orders):
        """A link to it, or None, with the reason in `status`."""
        device, self.need = self.device(), ""
        if not device:
            self.status = "Not plugged in"
            return None
        if device["service"].lower() != "winusb" or device["problem"]:
            self.status = "Needs the WinUsb Device driver"
            if device["problem"] not in (0, 28):  # 28 = no driver yet
                self.status += f" (Windows says code {device['problem']})"
            self.need = "Device Manager"
            return None
        manager, error = WinDLL("cfgmgr32"), 0
        for name in dict.fromkeys([*device["names"], *self.NAMES]):
            try:
                kind = create_string_buffer(uuid.UUID(name).bytes_le, 16)
            except ValueError:
                continue
            size, where = c_uint32(), c_wchar_p(device["id"])
            if manager.CM_Get_Device_Interface_List_SizeW(byref(size), kind, where, 0):
                continue
            path = create_unicode_buffer(size.value + 1)
            if manager.CM_Get_Device_Interface_ListW(kind, where, path, size, 0) or not path.value:
                continue
            try:
                link = TrackLink(path.value, self.heard, orders)
            except OSError as problem:
                print("AlphaTrack:", problem)
                error = error or problem.errno
                continue
            self.heard.clear()
            self.session += 1
            link.renew = self.renew
            link.reader.start()
            self.connected, self.status = True, "Connected"
            print("AlphaTrack connected")
            return link
        if self.NAME not in device["names"]:
            self.status, self.need = "One step left", "Finish setup"
        elif error == 5:
            self.status = "Another program is using it"
        elif error:
            self.status = f"Windows couldn't open it (error {error})"
        else:
            self.status = "Now unplug it and plug it back in"
        return None

    def renew(self):
        """It has just woken up, so everything has to be sent again."""
        self.session += 1

    def device(self):
        """What Windows knows about the AlphaTrack that is plugged in now, or None."""
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.USB) as key:
                ports = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
        except OSError:
            return None  # never plugged into this PC
        manager = WinDLL("cfgmgr32")
        for port in ports:
            place = self.USB.split("Enum\\")[1] + "\\" + port
            node, state, problem = c_uint32(), c_uint32(), c_uint32()
            if manager.CM_Locate_DevNodeW(byref(node), c_wchar_p(place), 0):
                continue  # it was in this USB port once, but isn't now
            manager.CM_Get_DevNode_Status(byref(state), byref(problem), node, 0)
            names = self.look_up(port + r"\Device Parameters", "DeviceInterfaceGUIDs") or []
            return dict(id=place, problem=problem.value,
                        service=self.look_up(port, "Service") or "",
                        names=[name.lower() for name in names])
        return None

    def look_up(self, key, value):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.USB + "\\" + key) as found:
                return winreg.QueryValueEx(found, value)[0]
        except OSError:
            return None


def screen_text(text):
    """Only what the AlphaTrack's screen can show: accents go, other alphabets vanish."""
    text = text.translate({0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-",
                           0x2014: "-", 0x2026: "..."})
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = " ".join(re.sub(r"[^ -~]", " ", text).split())
    return text if re.search(r"\w", text) else ""


class Surface:
    """Runs the mixer from an AlphaTrack: its fader, buttons, knobs, lights and screen."""
    MASTER, MIC = "*master", "*mic"  # no app can have a * in its name

    def __init__(self, app):
        self.app, self.link = app, AlphaTrack()
        self.key = self.before = self.MASTER  # the channel on the fader, and the app before it
        self.session, self.last, self.busy = 0, 0, 0
        self.solo, self.silenced, self.marked = None, [], None
        self.solo_seen = 0  # when the app playing solo was last open
        self.was_muted = False
        self.owed, self.known = set(), set()  # apps to unmute when they return; apps seen so far
        self.sliding, self.fingers = None, set()  # the song being searched on the touch strip
        self.reset()
        self.link.switch(app.prefs["alphatrack"])
        self.tick()

    def reset(self):
        """Forget what the controller shows, so that everything is sent again."""
        self.sent, self.held, self.touched, self.shift = {}, None, False, False
        self.knob, self.knob_until = None, 0
        self.notice, self.notice_until = (), 0
        self.seek, self.seek_song, self.seek_sent, self.seek_until = None, None, True, 0
        self.fingers.clear()
        self.end_slide(False)

    def switch(self, on):
        if not on:
            self.leave()
        self.link.switch(on)

    def leave(self):
        """Leave the controller dark and the mixer as it was before Solo."""
        self.end_solo()
        self.end_slide(False)
        self.mark(None)
        for note in [key for key, on in self.sent.items() if on is True]:
            self.link.send((0x90, note, 0))
        self.link.send(AlphaTrack.SCREEN + b"\0" + b" " * 32 + b"\xf7")
        self.sent, self.session = {}, 0

    def close(self):
        thread = self.link.thread
        self.switch(False)
        if thread:
            thread.join(0.7)

    def tick(self):
        wait = 1000
        try:
            self.keep_solo()
            if self.link.connected and self.link.orders:
                now = time.monotonic()
                # new, or the PC has been asleep
                if self.link.session != self.session or now - self.last > 5:
                    self.session = self.link.session
                    self.reset()
                self.last = now
                self.read()
                self.show()
                wait = 15 if now - self.busy < 1 else 40
            elif self.session:
                self.leave()
        except Exception as error:
            print("AlphaTrack problem:", error)
        self.app.after(wait, self.tick)

    # --- channels ---
    def channels(self):
        """{key: strip} from left to right."""
        app = self.app
        found = {self.MASTER: app.master_strip}
        if app.prefs["mic"]:
            found[self.MIC] = app.mic_strip
        found.update((name, app.rows[name]) for name in app.prefs["order"]
                     if name in app.rows and name not in app.prefs["hidden"])
        return found

    def shown_apps(self):
        """The apps in view, without Master, the mic and any hidden ones."""
        return [key for key in self.channels() if key not in (self.MASTER, self.MIC)]

    def current(self):
        """(key, strip) on the fader: Master while the chosen app is closed."""
        channels = self.channels()
        key = self.key if self.key in channels else self.MASTER
        return key, channels[key]

    def choose(self, key):
        if key in self.channels():
            self.key = key
            self.reveal(self.current()[1])

    def media_channel(self, listen=False):
        """The app behind the media section. When that isn't playing, whatever else is, even a
        browser tab the section leaves out. With `listen`, also a browser that can be heard."""
        player, rows = self.app.player, self.app.rows
        shown, playing = player.main(), player.main(tabs=True)
        for item in (shown, playing):
            if item and item["playing"]:
                found = player.channel_of(item, rows)
                if found:
                    return found
        if listen:  # some sites play without telling Windows
            loud = {name: rows[name].peak() for name in rows
                    if name in (*BROWSER_APPS, "Firefox", "Opera")}
            found = max(loud, default=None, key=loud.get)
            if found and loud[found] > 0.01:
                return found
        return player.channel_of(shown, rows) if shown else None

    def step(self, places):
        keys = list(self.channels())
        self.choose(keys[(keys.index(self.current()[0]) + places) % len(keys)])

    def reveal(self, strip):
        """Scroll the window until the channel is in view."""
        area = self.app.list
        if strip not in self.app.rows.values():
            return
        canvas, across = area._parent_canvas, strip.upright
        start = strip.winfo_x() if across else strip.winfo_y()
        size = strip.winfo_width() if across else strip.winfo_height()
        view = canvas.winfo_width() if across else canvas.winfo_height()
        whole = (area.winfo_width() if across else area.winfo_height()) or 1
        shown = canvas.canvasx(0) if across else canvas.canvasy(0)
        move = canvas.xview_moveto if across else canvas.yview_moveto
        if start < shown:
            move(max(start - 4, 0) / whole)
        elif start + size > shown + view:
            move((start + size + 4 - view) / whole)

    def mark(self, strip):
        """Highlight the channel that is on the fader."""
        if strip is self.marked:
            return
        if self.marked and self.marked.winfo_exists():
            self.marked.highlight(False)
        if strip:
            strip.highlight(True)
        self.marked = strip

    # --- from the controller ---
    def read(self):
        level = place = None
        while self.link.heard:
            message = self.link.heard.popleft()
            kind, number, value = message & 255, message >> 8 & 127, message >> 16 & 127
            self.busy = self.last
            if kind == 0xE0:  # only the newest position matters
                level = (value << 3 | number >> 4) / 1023
                continue
            if kind == 0xE9:
                place = value
                continue
            if level is not None:
                self.slide(level)
                level = None
            if place is not None:
                self.search(place)
                place = None
            if kind == 0x90:
                self.press(number, value > 0)
            elif kind == 0xB0 and 0x10 <= number <= 0x12 and not self.shift:
                self.turn(number - 0x10, -(value & 63) if value & 64 else value)
        if level is not None:
            self.slide(level)
        if place is not None:
            self.search(place)

    def search(self, place):
        """A finger on the touch strip: the strip is the whole song, from left to right."""
        item = self.app.player.main()
        if self.shift or not self.fingers or not item or not item["length"]:
            return
        song = (item["app"], item["title"])
        if self.sliding not in (None, song):
            return  # the next song has started; lift the finger first
        self.sliding = self.seek_song = song
        share = min(max((place - 4) / 119, 0), 1)  # the very ends are hard to touch
        self.seek, self.seek_sent = min(share * item["length"], item["length"] - 1), True
        self.knob, self.knob_until = 2, float("inf")
        self.seek_until = float("inf")
        self.app.seeking = True  # the song's bar in the window follows the finger
        self.app.seek.set(share)

    def end_slide(self, jump):
        """The finger has left the strip: go to that place in the song."""
        if self.sliding:
            self.sliding, self.app.seeking = None, False
            self.seek_sent = not jump
            self.knob_until = self.seek_until = self.last + 1.5 if jump else 0

    def slide(self, level):
        """The fader moved. It counts only under a finger, and only for the channel it was on
        when touched, so a motor or a closing app can't set anything to the wrong volume."""
        key, strip = self.current()
        if self.held == key:
            strip.moved(0 if level < 0.004 else 1 if level > 0.996 else level)
        elif not self.touched and "fader" not in self.sent:
            print("AlphaTrack's fader moved without reporting a touch")

    def press(self, note, down):
        app, (key, strip) = self.app, self.current()
        if note == 0x46:
            # Shift belongs to the controller: Shift + Stop opens its own settings
            self.shift = down
            if not down:
                self.sent = {}  # its settings wrote over the screen
        elif note == 0x68:
            self.touched, self.held = down, key if down else None
            if down:
                self.key = key
            else:
                self.sent.pop("fader", None)  # tell the motor to rest here
        elif note in (0x74, 0x7B):  # one or two fingers on the touch strip
            (self.fingers.add if down else self.fingers.discard)(note)
            if not self.fingers:
                self.end_slide(True)
        elif 0x78 <= note <= 0x7A:
            self.knob = note - 0x78
            self.knob_until = float("inf") if down else self.last + 1
        elif self.shift or not down:
            return
        elif note in (0x57, 0x58):  # Track left and right
            self.step(1 if note == 0x58 else -1)
        elif note == 0x4A:  # Auto: the app that the media section is about
            source = self.media_channel(listen=True)
            if source in self.channels():
                self.choose(source)
            elif source:
                self.tell(app.rows[source].label, "hidden")
            else:
                self.tell("Nothing playing")
        elif note in (0x10, 0x20):  # Mute, or the left knob
            strip.toggle()
        elif note == 0x08:  # Solo
            self.toggle_solo(key)
        elif note in (0x00, 0x5F):  # Rec and the record button
            app.toggle_mic()
        elif note in (0x56, 0x32):  # Loop: to Master and back. Flip: to the mic and back
            there = self.MASTER if note == 0x56 else self.MIC
            channels = self.channels()
            if there not in channels:
                self.tell("Mic channel off")  # in Remixer's settings
            elif key == there:
                self.choose(self.before if self.before in channels else self.MASTER)
            else:
                if key not in (self.MASTER, self.MIC):
                    self.before = key
                self.choose(there)
        elif 0x36 <= note <= 0x39:  # F1 to F4: the first four apps
            apps = self.shown_apps()
            self.choose(next(iter(apps[note - 0x36:]), None))
        elif note in (0x5B, 0x5C):  # Rewind and forward
            app.media_key(0xB1 if note == 0x5B else 0xB0)
        elif note in (0x5E, 0x22):  # Play, or the right knob
            app.media_key(0xB3)
        elif note == 0x5D:  # Stop
            item = app.player.main()
            if item and item["playing"]:
                app.player.send(item, "try_pause_async")
        elif note == 0x21:  # the middle knob
            app.master_strip.toggle()

    def tell(self, *words):
        """Show a short message on the second line for a moment."""
        self.notice, self.notice_until = words, self.last + 1.5

    def turn(self, knob, ticks):
        """Left: channels. Middle: Master volume. Right: place in the song."""
        self.knob, self.knob_until = knob, max(self.knob_until, self.last + 1.5)
        if knob == 0:
            self.step(ticks)  # one click, one channel
        elif knob == 1:
            master = self.app.master_strip
            master.moved(min(max(master.fader.level + ticks / 100, 0), 1))
        else:
            item = self.app.player.main()
            if item and item["length"]:
                song = (item["app"], item["title"])
                going = self.last < self.seek_until and song == self.seek_song
                place = (self.seek if going else item["position"]) + ticks * 2
                self.seek = min(max(place, 0), item["length"] - 1)
                self.seek_song, self.seek_sent = song, False
                self.seek_until = self.last + 1.5

    def toggle_solo(self, key):
        """Mute every other app. Again, or on another app, puts them back first."""
        before = self.solo
        self.end_solo()
        rows = self.app.rows
        if key == before or key not in rows:  # Master and the mic are not in rows either
            return
        self.solo, self.solo_seen = key, time.monotonic()
        self.was_muted = rows[key].muted
        if self.was_muted:
            rows[key].toggle()
        self.silenced = [name for name, strip in rows.items() if name != key and not strip.muted]
        for name in self.silenced:
            rows[name].toggle()
        rows[key].set_solo(True)

    def end_solo(self):
        for name in self.silenced:
            strip = self.app.rows.get(name)
            if not strip:
                self.owed.add(name)  # closed, but Windows remembers that it was muted
            elif strip.muted:
                strip.toggle()
        strip = self.app.rows.get(self.solo)
        if strip:
            strip.set_solo(False)
            if self.was_muted and not strip.muted:
                strip.toggle()
        self.solo, self.silenced = None, []

    def keep_solo(self):
        """Mute apps that open during Solo, and unmute the ones that closed during it."""
        rows = self.app.rows
        for name in [name for name in self.owed if name in rows]:
            self.owed.discard(name)
            if rows[name].muted:
                rows[name].toggle()
        new, self.known = rows.keys() - self.known, set(rows)
        if self.solo is None:
            return
        if self.solo in rows:
            rows[self.solo].set_solo(True)  # its tile may be a new one
        now = time.monotonic()
        if self.solo in self.app.apps:
            self.solo_seen = now
        elif now - self.solo_seen > 5:  # closed for good: don't leave the rest silent
            self.end_solo()
            return
        for name in new:
            if name != self.solo and name not in self.silenced and not rows[name].muted:
                rows[name].toggle()
                self.silenced.append(name)

    # --- to the controller ---
    def show(self):
        app, (key, strip) = self.app, self.current()
        self.mark(strip)
        if not self.seek_sent and self.last - self.sent.get("seek", 0) > 0.2:
            self.sent["seek"], self.seek_sent = self.last, True
            item = app.player.main()
            if item and (item["app"], item["title"]) == self.seek_song:
                app.player.send(item, "try_change_playback_position_async",
                                int(self.seek * 10_000_000))
        place = round(strip.fader.level * 1023)
        # small differences are only rounding, and would make the motor twitch
        if not self.touched and abs(place - self.sent.get("fader", -99)) > 2:
            self.sent["fader"] = place
            self.link.send((0xE0, (place & 7) << 4, place >> 3))
        live = bool(app.mic) and not app.mic_strip.muted
        lights = {0x10: strip.muted, 0x08: self.solo == key, 0x73: self.solo is not None,
                  0x00: live, 0x5F: live, 0x56: key == self.MASTER,
                  0x32: key == self.MIC, 0x4A: key == self.media_channel()}
        apps = self.shown_apps()
        lights.update((0x36 + i, apps[i:i + 1] == [key]) for i in range(4))
        for note, on in lights.items():
            if self.sent.get(note) != on:
                self.sent[note] = on
                self.link.send((0x90, note, 127 if on else 0))
        if self.shift:
            return  # the controller may be showing its own settings
        for row, text in enumerate(self.words(key, strip)):
            if self.sent.get(("row", row)) != text:
                self.sent["row", row] = text
                self.link.send(AlphaTrack.SCREEN + bytes([row * 16]) + text.encode() + b"\xf7")

    def words(self, key, strip):
        """The two lines of 16 characters."""
        def line(left, right=""):
            room = 16 - len(right) - bool(right)
            return left[:room].ljust(16 - len(right)) + right
        percent = lambda s: f"{round(s.fader.level * 100)}%"
        app = self.app
        top = line(screen_text(strip.label) or "App", percent(strip))
        item = app.player.main()
        if self.last < self.notice_until:
            return top, line(*map(screen_text, self.notice))
        if self.last < self.knob_until:
            if self.knob == 1:
                master = app.master_strip
                return top, line("Master", "Muted" if master.muted else percent(master))
            if self.knob == 2 and item and item["length"]:
                place = self.seek if self.last < self.seek_until else item["position"]
                clock = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"
                return top, line(clock(place), "of " + clock(item["length"]))
        if strip.muted:
            return top, line("Muted")
        if key not in (self.MASTER, self.MIC):
            item = app.player.for_app(key)
        elif key == self.MIC or not (item and item["playing"]):
            return top, line(screen_text(re.sub(r"^\((.*)\)$", r"\1", strip.subtitle.cget("text"))))
        song = screen_text(item["title"]) if item else ""
        apps = self.shown_apps()
        if not song and key in apps:
            song = f"{apps.index(key) + 1} of {len(apps)}"
        return top, line(song)


class UpdateNotice(ctk.CTkToplevel):
    """The small window that says there is a new version."""
    WIDTH, HEIGHT = 400, 168
    _deactivate_windows_window_header_manipulation = True  # see Settings

    def __init__(self, app):
        super().__init__(app, fg_color=BG)
        self.app = app
        self.title(NAME + " update")
        use_icon(self)
        self.transient(app)
        self.attributes("-topmost", app.on_top)
        self.resizable(False, False)
        scale = ctk.ScalingTracker.get_window_scaling(self)
        left, top, right, bottom = work_area(app)
        width, height = self.WIDTH * scale, (self.HEIGHT + 40) * scale
        x = app.winfo_rootx() + (app.winfo_width() - width) / 2
        y = app.winfo_rooty() + (app.winfo_height() - height) / 2
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}+{int(max(min(x, right - width), left))}"
                      f"+{int(max(min(y, bottom - height), top))}")
        self.build()

    def build(self):
        for part in self.winfo_children():
            part.destroy()
        updates = self.app.updates
        self.configure(fg_color=BG)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(18, 0))
        picture = draw_icon(96)
        ctk.CTkLabel(top, text="", image=ctk.CTkImage(picture, picture, size=(48, 48))).pack(
            side="left", padx=(0, 14), anchor="n")
        words = ctk.CTkFrame(top, fg_color="transparent")
        words.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(words, text=f"{NAME} {updates.version} is available", text_color=TEXT,
                     font=(FAMILY, 16, "bold"), height=24, anchor="w").pack(fill="x")
        self.words = ctk.CTkLabel(words, text="", font=SMALL, text_color=DIM, height=36,
                                  wraplength=290, justify="left", anchor="nw")
        self.words.pack(fill="x")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=18, pady=(0, 16))
        look = dict(height=32, font=SMALL, fg_color=TRACK, hover_color=HOVER, text_color=TEXT)
        ctk.CTkButton(row, text="What's new", width=100, **look,
                      command=lambda: webbrowser.open(updates.page)).pack(side="left")
        self.go = ctk.CTkButton(row, text="Update" if updates.automatic else "Download", width=100,
                                command=self.accept, **{**look, "fg_color": ACCENT,
                                                        "hover_color": mix(ACCENT, TEXT, 0.85),
                                                        "text_color": text_on(ACCENT),
                                                        "text_color_disabled": text_on(ACCENT)})
        self.go.pack(side="right")
        self.later = ctk.CTkButton(row, text="Later", width=80, command=self.destroy, **look)
        self.later.pack(side="right", padx=8)
        self.show()
        self.after(300, lambda: paint_title_bar(self))

    def show(self):
        """Say what will happen, or how the download is going."""
        updates = self.app.updates
        text = f"You have {VERSION}. " + (
            f"{NAME} will close, update and open again. Your settings are kept."
            if updates.automatic else "The download page opens in your browser.")
        if updates.busy or updates.setup or not updates.status.startswith("Version"):
            text = updates.status
        self.words.configure(text=text)
        self.go.configure(state="disabled" if updates.busy or updates.setup else "normal")

    def accept(self):
        if self.app.updates.automatic:
            self.app.install_update()
        else:
            webbrowser.open(self.app.updates.page)
            self.destroy()


class Settings(ctk.CTkToplevel):
    """The settings window. Every change shows in the mixer straight away."""
    WIDTH = 460
    # customtkinter hides a window to recolour its title bar, and this one could stay hidden.
    # paint_title_bar does the same job without hiding anything.
    _deactivate_windows_window_header_manipulation = True

    def __init__(self, app):
        super().__init__(app, fg_color=BG)
        self.app, self.body, self.recording = app, None, None
        self.advanced_open = False
        self.title(NAME + " settings")
        use_icon(self)
        self.transient(app)
        self.attributes("-topmost", app.on_top)
        scale = ctk.ScalingTracker.get_window_scaling(self)
        left, top, right, bottom = work_area(app)
        height = min(660, int((bottom - top) / scale) - 60)
        x = app.winfo_rootx() + (app.winfo_width() - self.WIDTH * scale) / 2
        x = min(max(x, left + 8), right - self.WIDTH * scale - 16)
        y = min(max(app.winfo_rooty(), top + 8), bottom - (height + 44) * scale)
        self.geometry(f"{self.WIDTH}x{height}+{int(x)}+{int(max(y, top))}")
        self.minsize(self.WIDTH, 240)
        self.bind("<KeyPress>", self.key_pressed)
        self.build()
        threading.Thread(target=installed_players, daemon=True).start()
        self.after(100, self.list_players)
        self.watch_track()

    # --- building blocks ---
    def build(self):
        """Fill the window; called again when the colours change."""
        place = self.body._parent_canvas.yview()[0] if self.body else 0
        old = self.body
        prefs = self.app.prefs
        self.configure(fg_color=BG)
        self.body = ctk.CTkScrollableFrame(self, fg_color=BG, corner_radius=0,
                                           scrollbar_button_color=TRACK,
                                           scrollbar_button_hover_color=HOVER)
        self.recording, self.keys, self.box = None, {}, self.body  # box is where new rows go

        self.section("Appearance")
        self.choice("Theme", list(THEMES), prefs["theme"], lambda v: self.app.restyle(theme=v))
        self.choice("Fader style", FADERS, prefs["fader"], self.app.set_fader_style)
        self.choice("Layout", LAYOUTS, prefs["layout"], self.app.set_layout)
        self.swatches("Faders and accents", "accent", False)
        self.swatches("Media buttons", "media_colour", True)

        self.section("Music")
        self.player_menu = self.menu("Music app", ["Automatic"], self.player_name(),
                                     self.pick_player,
                                     "The note button opens this one, and play starts it.")
        browsers = ["Automatic", *find_browsers()]
        if music_shortcut():
            browsers.append("Installed app")
        self.menu("Open YouTube Music with", browsers,
                  prefs["browser"] if prefs["browser"] in browsers else "Automatic",
                  lambda v: self.app.set_pref("browser", v),
                  "Another browser means signing in there once.")
        self.switch("Show browser tabs in the media panel", prefs["tabs"],
                    lambda on: self.app.set_pref("tabs", on),
                    "For YouTube or a web player in a normal tab.")

        self.section("Mixer")
        self.switch("Level meters", Fader.meters_on, lambda on: self.app.toggle_meters())
        self.switch("Keep on top", self.app.on_top, lambda on: self.app.toggle_on_top())
        self.switch("Microphone channel", prefs["mic"], self.app.show_mic)
        self.shortcut("Mic mute shortcut", "hotkey")
        self.shortcut("Turn current app up", "louder", "Works on the app or game you're using.")
        self.shortcut("Turn current app down", "quieter")
        self.switch("Remember app volumes", prefs["remember"],
                    lambda on: self.app.set_pref("remember", on),
                    "Puts an app back where you had it, even after a reinstall.")
        self.switch("Start with Windows", starts_with_windows(), start_with_windows)
        self.switch("Close to the system tray", prefs["tray"], self.app.use_tray,
                    "The X hides Remixer. Bring it back from its icon by the clock.")

        self.section("Saved data")
        files = self.row("Names, icons and settings")
        for text, action in (("Import…", self.bring_in), ("Open folder", self.open_folder)):
            ctk.CTkButton(files, text=text, width=90, height=30, fg_color=TRACK, font=SMALL,
                          hover_color=HOVER, text_color=TEXT, command=action).pack(
                side="right", padx=(6, 0))

        self.advanced()
        self.section("About")
        self.switch("Check for updates when Remixer opens", prefs["updates"],
                    lambda on: self.app.set_pref("updates", on))
        self.about()
        self.body.pack(fill="both", expand=True)
        if old:
            old.destroy()
            self.update_idletasks()
            self.body._parent_canvas.yview_moveto(place)
        if _installed is not None:
            self.list_players()
        self.after(300, lambda: paint_title_bar(self))

    def section(self, text):
        ctk.CTkLabel(self.box, text=text, font=(FAMILY, 15, "bold"), text_color=TEXT,
                     anchor="w").pack(fill="x", padx=14, pady=(14, 4))

    def row(self, text, hint=None):
        row = ctk.CTkFrame(self.box, fg_color=CARD, corner_radius=10)
        row.pack(fill="x", padx=(10, 6), pady=2)
        inner = ctk.CTkFrame(row, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=7)
        if hint:
            self.hint = ctk.CTkLabel(inner, text=hint, font=(FAMILY, 11), text_color=DIM,
                                     height=16, anchor="w")
            self.hint.pack(side="bottom", fill="x")
        ctk.CTkLabel(inner, text=text, font=SMALL, text_color=TEXT, height=30,
                     anchor="w").pack(side="left")
        return inner

    def advanced(self):
        """Things most people don't need, folded away until the heading is clicked."""
        self.fold = ctk.CTkButton(self.body, height=42, corner_radius=10, fg_color=CARD,
                                  hover_color=TRACK, text_color=TEXT, anchor="w",
                                  font=(FAMILY, 15, "bold"), text="  Advanced",
                                  command=self.unfold)
        self.fold.pack(fill="x", padx=(10, 6), pady=(18, 2))
        self.arrow = ctk.CTkLabel(self.fold, text="", width=20, height=20, text_color=DIM,
                                  font=("Segoe MDL2 Assets", 12))
        self.arrow.place(relx=1, x=-14, rely=0.5, anchor="e")
        self.arrow.bind("<Button-1>", lambda e: self.unfold())
        self.folded = self.box = ctk.CTkFrame(self.body, fg_color=BG, corner_radius=0)
        self.controllers()
        self.box = self.body
        self.show_advanced()

    def show_advanced(self):
        self.arrow.configure(text="\ue70e" if self.advanced_open else "\ue70d")
        if self.advanced_open:
            self.folded.pack(fill="x", after=self.fold)
        else:
            self.folded.pack_forget()

    def unfold(self):
        self.advanced_open = not self.advanced_open
        self.show_advanced()
        if self.advanced_open:  # bring what has just appeared into view
            self.update_idletasks()
            self.body._parent_canvas.yview_moveto(
                self.fold.winfo_y() / max(self.body.winfo_height(), 1))

    def controllers(self):
        """Physical controllers, one row each."""
        self.section("Hardware controllers")
        ctk.CTkLabel(self.box, text="Physical faders and knobs that plug in by USB and work "
                     "Remixer from your desk. Only turn one on if you own it.",
                     font=(FAMILY, 11), text_color=DIM, wraplength=400, justify="left",
                     anchor="w").pack(fill="x", padx=14, pady=(0, 4))
        self.switch("Frontier AlphaTrack", self.app.prefs["alphatrack"],
                    self.app.use_alphatrack, self.track_status())
        self.track_hint = self.hint
        self.track_button = ctk.CTkButton(
            self.hint.master, width=110, height=30, fg_color=TRACK, font=SMALL, hover_color=HOVER,
            text_color=TEXT, text="", command=self.app.surface.link.set_up)

    def track_status(self):
        return self.app.surface.link.status or "One motorised fader, with a small screen. Off."

    def about(self):
        row = ctk.CTkFrame(self.body, fg_color=CARD, corner_radius=10)
        row.pack(fill="x", padx=(10, 6), pady=(2, 12))
        top = ctk.CTkFrame(row, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(12, 6))
        picture = draw_icon(96)
        ctk.CTkLabel(top, text="", image=ctk.CTkImage(picture, picture, size=(48, 48))).pack(
            side="left", padx=(0, 12))
        words = ctk.CTkFrame(top, fg_color="transparent")
        words.pack(side="left")
        look = dict(height=30, font=SMALL, fg_color=TRACK, hover_color=HOVER, text_color=TEXT)
        ctk.CTkLabel(words, text=NAME, font=(FAMILY, 16, "bold"), text_color=TEXT, height=24,
                     anchor="w").pack(fill="x")
        ctk.CTkLabel(words, text=f"Version {VERSION}, by {AUTHOR}", font=SMALL, text_color=DIM,
                     height=18, anchor="w").pack(fill="x")
        licences = os.path.join(getattr(sys, "_MEIPASS", HERE), "LICENCES.txt")
        if os.path.exists(licences):  # only in the packaged app
            ctk.CTkButton(top, text="Licences", width=90, **look,
                          command=lambda: os.startfile(licences)).pack(side="right")
        links = ctk.CTkFrame(row, fg_color="transparent")
        links.pack(fill="x", padx=12, pady=(2, 8))
        ctk.CTkButton(links, text="GitHub", width=80, **look, command=self.open_github).pack(
            side="left")
        self.check = ctk.CTkButton(links, text="Check for updates", width=130, **look,
                                   command=lambda: self.app.check_updates(asked=True))
        self.check.pack(side="left", padx=8)
        self.update_words = ctk.CTkLabel(links, text="", font=(FAMILY, 11), text_color=DIM,
                                         height=30, wraplength=160, justify="left", anchor="w")
        self.update_words.pack(side="left", fill="x", expand=True)
        self.show_updates()
        ctk.CTkLabel(row, text="Made with Python, CustomTkinter, pycaw, comtypes, Pillow, "
                     "psutil, pywin32, PyWinRT, sounddevice and PortAudio.",
                     font=(FAMILY, 11), text_color=DIM, wraplength=390, justify="left",
                     anchor="w").pack(fill="x", padx=12, pady=(0, 12))

    def show_updates(self):
        updates = self.app.updates
        self.update_words.configure(text=updates.status)
        self.check.configure(state="disabled" if updates.busy else "normal")

    def open_github(self):
        if REPO:
            webbrowser.open("https://github.com/" + REPO)
        else:
            self.update_words.configure(text=f"{NAME} isn't on GitHub yet.")

    def choice(self, text, values, value, action):
        control = ctk.CTkSegmentedButton(
            self.row(text), values=list(values), font=SMALL, height=30, fg_color=TRACK,
            unselected_color=TRACK, unselected_hover_color=HOVER, selected_color=ACCENT,
            selected_hover_color=ACCENT, text_color=TEXT,
            command=lambda v: (control.recolour(), self.app.after(20, lambda: action(v))))

        def recolour():  # dark text on the light accent, light text elsewhere
            for name, part in control._buttons_dict.items():
                part.configure(text_color=text_on(ACCENT) if name == control.get() else TEXT)
        control.recolour = recolour
        control.set(value if value in values else values[0])
        recolour()
        control.pack(side="right")

    def menu(self, text, values, value, action, hint=None):
        control = ctk.CTkOptionMenu(
            self.row(text, hint), values=values, width=170, height=30, font=SMALL,
            dropdown_font=SMALL, fg_color=TRACK, button_color=TRACK, button_hover_color=HOVER,
            text_color=TEXT, dropdown_fg_color=CARD, dropdown_text_color=TEXT,
            dropdown_hover_color=HOVER, command=action)
        control.set(value)
        control.pack(side="right")
        return control

    def switch(self, text, on, action, hint=None):
        control = ctk.CTkSwitch(self.row(text, hint), text="", width=42, progress_color=ACCENT,
                                fg_color=HOVER, button_color=TEXT if BG < "#8" else "#ffffff",
                                button_hover_color=DIM, command=lambda: action(bool(control.get())))
        if on:
            control.select()
        control.pack(side="right")

    def shortcut(self, text, which, hint=None):
        control = ctk.CTkButton(self.row(text, hint), width=170, height=30, fg_color=TRACK,
                                text=self.app.prefs[which + "_label"] or "Off", font=SMALL,
                                hover_color=HOVER, text_color=TEXT,
                                command=lambda: self.record(which))
        control.pack(side="right")
        self.keys[which] = control

    def swatches(self, text, key, can_match):
        """Coloured dots, with + for any other colour."""
        row, current = self.row(text), self.app.prefs[key]
        dots = [("Match", "")] if can_match else []
        dots += list(COLOURS.items())
        custom = current if current and current not in COLOURS.values() else None
        ctk.CTkButton(row, text="+", width=24, height=24, corner_radius=12, font=FONT,
                      fg_color=custom or TRACK, hover_color=HOVER,
                      text_color=text_on(custom) if custom else TEXT,
                      border_width=2 if custom else 0, border_color=TEXT,
                      command=lambda: self.pick_colour(key)).pack(side="right", padx=(3, 0))
        for name, colour in reversed(dots):
            ctk.CTkButton(row, text="" if colour else name, width=24, height=24, corner_radius=12,
                          fg_color=colour or TRACK, hover_color=colour or HOVER, text_color=TEXT,
                          font=(FAMILY, 11), border_width=2 if colour == current else 0, border_color=TEXT,
                          command=lambda c=colour: self.app.after(
                              20, lambda: self.app.restyle(**{key: c}))).pack(
                side="right", padx=(3, 0))

    def watch_track(self):
        """Keep the line under the AlphaTrack switch true while the window is open."""
        link, status = self.app.surface.link, self.track_status()
        if self.track_hint.cget("text") != status:
            self.track_hint.configure(text=status)
        if self.track_button.cget("text") != link.need:
            self.track_button.configure(text=link.need)
            if link.need:
                self.track_button.pack(side="right", padx=8)
            else:
                self.track_button.pack_forget()
        self.after(500, self.watch_track)

    # --- actions ---
    def pick_colour(self, key):
        prefs = self.app.prefs
        colour = colorchooser.askcolor(prefs[key] or prefs["accent"], parent=self)[1]
        if colour:
            self.app.restyle(**{key: colour})

    def player_name(self):
        return self.app.prefs["player"]

    def list_players(self):
        """Add the installed music apps once they have been found."""
        if _installed is None:
            self.after(100, self.list_players)
            return
        names = ["Automatic", "YouTube Music", *(n for n in _installed if n != "YouTube Music")]
        if self.player_name() not in names:
            names.append(self.player_name())
        self.player_menu.configure(values=[*names, "Choose a program…"])

    def pick_player(self, name):
        path = (_installed or {}).get(name, "")
        if name == "Choose a program…":
            path = filedialog.askopenfilename(parent=self, title="Choose a music app", filetypes=[
                ("Programs and shortcuts", "*.exe *.lnk")])
            if not path:
                self.player_menu.set(self.player_name())
                return
            path = os.path.normpath(path)
            name = os.path.splitext(os.path.basename(path))[0]
        elif name == self.player_name():
            return  # keep the path of a program chosen by hand
        self.app.prefs["player_path"] = path
        self.app.set_pref("player", name)
        self.player_menu.set(name)
        self.list_players()

    def record(self, which):
        self.stop_recording()  # if another one was waiting
        self.recording = which
        self.keys[which].configure(text="Press keys, or Esc for off", fg_color=ACCENT,
                                   text_color=text_on(ACCENT))
        self.focus_set()

    def stop_recording(self):
        which, self.recording = self.recording, None
        if which:
            self.keys[which].configure(text=self.app.prefs[which + "_label"] or "Off",
                                       fg_color=TRACK, text_color=TEXT)

    def key_pressed(self, event):
        """Keep the next key combination as the shortcut that is being set."""
        if not self.recording or event.keysym.split("_")[0] in (
                "Control", "Alt", "Shift", "Win", "Super", "Meta"):
            return
        held = [(key, name) for key, name in ((0x11, "Ctrl"), (0x12, "Alt"), (0x10, "Shift"))
                if key_down(key)]
        alone = 0x70 <= event.keycode <= 0x87 or event.keycode in (0x13, 0x91)  # F keys, Pause
        prefs, which = self.app.prefs, self.recording
        if event.keysym == "Escape":
            prefs[which], prefs[which + "_label"] = [], ""
        elif alone or any(key != 0x10 for key, _ in held):
            name = {"Prior": "Page Up", "Next": "Page Down"}.get(
                event.keysym, event.keysym.replace("_", " "))
            keys = [key for key, _ in held] + [event.keycode]
            if any(prefs[other] == keys for other in self.keys if other != which):
                self.keys[which].configure(text="Already in use")
                return "break"
            prefs[which] = keys
            prefs[which + "_label"] = " + ".join(
                [n for _, n in held] + [chr(event.keycode) if 0x30 <= event.keycode <= 0x5A
                                        else name[:1].upper() + name[1:]])
        else:  # a plain letter would set it off while typing
            self.keys[which].configure(text="Add Ctrl or Alt")
            return "break"
        self.app.keys_held[which] = float("inf")  # nothing happens until it's pressed again
        self.stop_recording()
        self.app.save()
        return "break"

    def bring_in(self):
        path = filedialog.askopenfilename(parent=self, title=f"Choose a {NAME} settings file",
                                          filetypes=[(NAME + " settings", "*.json")])
        saved = bring_in(path) if path else None
        if saved:
            self.app.use(saved)

    def open_folder(self):
        self.app.save()
        # the real place: Python from the Microsoft Store quietly keeps its files elsewhere
        os.startfile(os.path.dirname(os.path.realpath(SETTINGS)))


class Mixer(ctk.CTk):
    _deactivate_windows_window_header_manipulation = True  # see Settings
    SIZES = {"Landscape": ("geometry", "1000x460", (720, 300)),
             "Portrait": ("geometry_portrait", "480x720", (410, 340))}

    def __init__(self):
        saved = load_settings()
        self.read(saved)
        apply_theme(self.prefs)
        super().__init__(fg_color=BG)
        pick_fonts()
        self.title(NAME)
        use_icon(self)
        self.rows, self.apps, self.settings = {}, {}, None
        self.updates, self.notice, self.asked = Updates(), None, False
        self.player, self.mic_meter = Media(), MicMeter()
        self.memory, self.save_waiting = VolumeMemory(self), None
        self.resize_waiting = self.seeking = self.zoomed = False
        self.keys_held, self.key_app = {}, None  # shortcuts that are down: when to repeat
        self.app_outputs, self.tray = AppOutputs(), Tray()
        self.speakers, self.mic, self.played_at = None, None, 0
        self.attributes("-topmost", self.on_top)
        self.fit_window()
        self.build()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        self.animate()
        self.watch_mic()
        self.surface = Surface(self)
        self.tray.switch(self.prefs["tray"])
        self.after(300, lambda: paint_title_bar(self))
        if saved.get("zoomed"):
            self.after(500, lambda: self.state("zoomed"))
        if self.prefs["updates"] and REPO:
            self.after(2000, self.check_updates)  # once everything else is on screen

    def read(self, saved):
        """Take everything from a settings file."""
        self.prefs = {**json.loads(json.dumps(DEFAULTS)), **saved.get("prefs", {})}
        if "alphatrack" not in saved.get("prefs", {}):  # on only where it was already set up
            device = AlphaTrack().device()
            self.prefs["alphatrack"] = bool(device and device["service"].lower() == "winusb")
        for key, allowed in (("layout", LAYOUTS), ("fader", FADERS), ("theme", THEMES)):
            if self.prefs[key] not in allowed:
                self.prefs[key] = DEFAULTS[key]
        self.sizes = {layout: saved.get(key, size)
                      for layout, (key, size, _) in self.SIZES.items()}
        Fader.meters_on, Fader.style = saved.get("meters", True), self.prefs["fader"]
        self.on_top = bool(saved.get("pin"))

    # --- building the window ---
    def fit_window(self):
        """Use the size saved for this layout, unless that monitor is gone."""
        self.minsize(*self.SIZES[self.prefs["layout"]][2])
        size = self.sizes[self.prefs["layout"]]
        place = re.fullmatch(r"(\d+x\d+)\+(-?\d+)\+(-?\d+)", size)
        if place:
            try:  # 0 = no monitor there
                spot = (int(place[2]) + 100, int(place[3]) + 20)
                if not win32api.MonitorFromPoint(spot, 0):
                    size = place[1] + "+80+80"
            except Exception:
                pass
        self.geometry(size)

    def build(self):
        """Create everything in the window for the current theme and layout."""
        for part in self.winfo_children():
            if part not in (self.settings, self.notice):
                part.destroy()
        self.configure(fg_color=BG)
        self.player.preferred = "" if self.prefs["player"] == "Automatic" else self.prefs["player"]
        self.player.tabs = self.prefs["tabs"]
        self.rows, self.art_shown, self.mic_state = {}, None, None
        self.media_shown = None
        upright = self.prefs["layout"] == "Landscape"
        self.build_panel(upright)
        # Master and the mic share a tray of their own: they stay put while the apps scroll
        self.dock = ctk.CTkFrame(self, fg_color=mix(HOVER, BG, 0.6), corner_radius=14)
        self.master_strip = Strip(
            self.dock, "Master", None, MASTER,
            lambda v: self.speakers and self.speakers.SetMasterVolumeLevelScalar(v, None),
            lambda m: self.speakers and self.speakers.SetMute(m, None),
            glyph="\ue7f6", upright=upright)
        self.mic_strip = Strip(
            self.dock, "Microphone", None, RED,
            lambda v: self.mic and self.mic.SetMasterVolumeLevelScalar(v, None),
            lambda m: self.mic and self.mic.SetMute(m, None), glyph="\ue720", upright=upright)
        self.mic_strip.show_live()
        self.mic_strip.scale_meter = False  # a recording already includes the mic volume
        self.list = ctk.CTkScrollableFrame(
            self, fg_color=BG, orientation="horizontal" if upright else "vertical",
            corner_radius=0, scrollbar_button_color=HOVER, scrollbar_button_hover_color=DIM)
        fixed = [self.master_strip] + [self.mic_strip] * self.prefs["mic"]
        if upright:
            self.dock.pack(side="left", fill="y", padx=(12, 4), pady=4)
            for strip in fixed:
                strip.pack(side="left", fill="y", pady=6,
                           padx=(6 if strip is fixed[0] else 2, 6 if strip is fixed[-1] else 2))
            self.list.pack(side="left", fill="both", expand=True, padx=(4, 4), pady=6)
        else:
            self.dock.pack(fill="x", padx=6, pady=(8, 2))
            for strip in fixed:
                strip.pack(fill="x", padx=6, pady=(6 if strip is fixed[0] else 0, 6))
            self.list.pack(fill="both", expand=True, padx=(8, 4), pady=(4, 0))
        self.list._scrollbar.grid_remove()  # until there is something to scroll
        for area in (self.list, self.list._parent_canvas):
            area.bind("<Configure>", lambda e: self.line_up(), add=True)
        for strip, flow in ((self.master_strip, EDataFlow.eRender),
                            (self.mic_strip, EDataFlow.eCapture)):
            strip.icon_label.configure(cursor="hand2")
            strip.icon_label.bind("<Button-1>", lambda e, f=flow: self.device_menu(f, e))
            strip.subtitle.bind("<Double-Button-1>",
                                lambda e, s=strip: s.device and self.rename_device(*s.device))
            for part in (strip, strip.icon_label, strip.title_label, strip.subtitle,
                         strip.percent, strip.fader):
                part.bind("<Button-3>", lambda e, s=strip: self.current_device_menu(s, e))
            strip.set_width(self.prefs["width"])
            self.bind_grip(strip)
        for area in (self.list, self.list._parent_canvas, *self.panel_parts):
            area.bind("<Button-3>", self.main_menu)

    def line_up(self):
        """Show the scrollbar only while some apps don't fit, and keep Master and the mic
        the same size as the apps with or without it."""
        canvas, bar = self.list._parent_canvas, self.list._scrollbar
        if not canvas.winfo_exists():  # the window is being rebuilt
            return
        upright = self.list._orientation == "horizontal"
        room = canvas.winfo_width() if upright else canvas.winfo_height()
        if room <= 1:  # not on screen yet
            return
        needed = self.list.winfo_reqwidth() if upright else self.list.winfo_reqheight()
        crowded = needed > room and bool(self.list.pack_slaves())
        if crowded != bool(bar.winfo_manager()):
            if crowded:
                bar.grid()
            else:
                bar.grid_remove()
                (canvas.xview_moveto if upright else canvas.yview_moveto)(0)
            self.update_idletasks()  # the channels get their new size now, not one step later
        if not upright:  # without the bar, end level with the music panel
            self.list.pack(padx=(8, 4 if crowded else 8))
        # measured in real pixels, so it also holds when Windows scaling is above 100%
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        lip = int(6 * scale) - int(4 * scale)  # the tray's edge, less an app's gap
        if upright:
            start, size, whole = canvas.winfo_rooty(), canvas.winfo_height(), self.winfo_height()
            start -= self.winfo_rooty()
        else:
            start, size, whole = canvas.winfo_rootx(), canvas.winfo_width(), self.winfo_width()
            start -= self.winfo_rootx()
        gaps = (max(start - lip, 0), max(whole - start - size - lip, 0))
        self.dock.pack_configure(**{"pady" if upright else "padx": gaps})

    def build_panel(self, upright):
        """Music and buttons: down the right in landscape, along the bottom in portrait."""
        side = ctk.CTkFrame(self, fg_color=CARD, corner_radius=10)
        controls = ctk.CTkFrame(side, fg_color="transparent")
        if upright:
            side.pack(side="right", fill="y", padx=(4, 12), pady=10)
            controls.pack(fill="y", expand=True, padx=10, pady=4)
        else:
            side.pack(side="bottom", fill="x", padx=12, pady=(6, 10))
            controls.pack(fill="x", padx=10, pady=8)
        grid = ctk.CTkFrame(controls, fg_color="transparent")
        if not upright:
            grid.pack(side="bottom", fill="x", pady=(8, 0))
        media = ctk.CTkFrame(controls if upright else grid, fg_color="transparent")
        media.pack(**({"pady": 6} if upright else {"side": "left"}))
        width, height = (66, 30) if upright else (40, 38)
        for symbol, key, tip in (
                ("\ue892", 0xB1, "Previous"), ("\ue768", 0xB3, self.play_tip),
                ("\ue893", 0xB0, "Next")):
            made = symbol_button(media, symbol, lambda k=key: self.media_key(k), width, height, 14,
                                 fg_color=MEDIA_SOFT, hover_color=MEDIA_HOVER, text_color=MEDIA)
            made.pack(side="left", padx=2 if upright else (0, 4))
            Tip(made, tip)
            if key == 0xB3:
                self.play_button = made

        # the picture never makes the window bigger
        self.art_box = ctk.CTkFrame(controls, width=210 if upright else 78,
                                    height=1 if upright else 78, fg_color="transparent")
        self.art_box.pack_propagate(False)
        self.art = ctk.CTkLabel(self.art_box, text="")
        self.art_box.bind("<Configure>", lambda e: self.show_art())
        words = controls
        if not upright:
            self.art_box.pack(side="left", padx=(0, 10))
            words = ctk.CTkFrame(controls, fg_color="transparent")
            words.pack(side="left", fill="x", expand=True)
        place = "center" if upright else "w"
        self.song = ctk.CTkLabel(words, text="Nothing playing", width=210, height=22,
                                 font=(FAMILY, 15, "bold"), text_color=TEXT, anchor=place)
        self.artist = ctk.CTkLabel(words, text="", width=210, height=20,
                                   font=(FAMILY, 13), text_color=DIM, anchor=place)
        self.seek = ctk.CTkSlider(words, width=210, height=14, from_=0, to=1,
                                  progress_color=MEDIA, fg_color=TRACK, button_color=TEXT,
                                  button_hover_color=DIM,
                                  command=lambda v: setattr(self, "seeking", True))
        self.times = ctk.CTkLabel(words, text="", height=16, font=SMALL, text_color=DIM)
        self.song.pack(fill="x")
        self.artist.pack(fill="x")
        self.seek.pack(fill="x", pady=(4, 0))
        self.times.pack(anchor=place)
        self.seek.set(0)
        self.seek.bind("<ButtonRelease-1>", lambda e: self.seek_to())
        self.seeking = False

        if upright:
            grid.pack(side="bottom", fill="x", pady=(0, 4))
            self.art_box.pack(fill="both", expand=True, pady=4)
        self.mic_button = ctk.CTkButton(
            grid, width=90, height=38, text="NO MIC", fg_color=TRACK, hover_color=HOVER,
            font=(FAMILY, 12, "bold"), command=self.toggle_mic)
        tools = [symbol_button(grid, symbol, action, 36, 38, 16, text_color=colour)
                 for symbol, colour, action in (
                     ("\ue713", TEXT, self.open_settings),
                     ("\ue767", TEXT, self.open_sound_settings),
                     ("\uec4f", MASTER, lambda: open_player(self.prefs)))]
        for tool, tip in zip(tools, (NAME + " settings", "Windows sound settings", self.music_tip)):
            Tip(tool, tip)
        if upright:
            for tool in tools:
                tool.pack(side="left", padx=(0, 4))
            if self.prefs["mic"]:
                self.mic_button.pack(side="right")
        else:
            if self.prefs["mic"]:
                self.mic_button.pack(side="right", padx=(6, 0))
            for tool in reversed(tools):
                tool.pack(side="right", padx=(4, 0))
        self.panel_parts = (side, controls, self.song, self.artist, self.times,
                            self.art_box, self.art)

    def play_tip(self):
        item = self.player.main()
        if not item:
            return self.music_tip()
        return "Pause" if item["playing"] else "Play"

    def music_tip(self):
        name = self.prefs["player"]
        if name == "Automatic":
            name = next(iter(_installed or ()), "your music app")
        return "Open " + name

    # --- settings ---
    def open_sound_settings(self):
        os.startfile("ms-settings:sound")

    def open_settings(self):
        if self.settings and self.settings.winfo_exists():
            self.settings.deiconify()
            self.settings.lift()
            self.settings.focus_force()
        else:
            self.settings = Settings(self)

    # --- updates ---
    def check_updates(self, asked=False):
        self.asked = self.asked or asked
        if not self.updates.busy:
            self.updates.check()
            self.follow_updates()

    def install_update(self):
        if not self.updates.busy:
            self.updates.download()
            self.follow_updates()

    def follow_updates(self):
        """Show how the check or the download is going, until it is done."""
        updates = self.updates
        if self.settings and self.settings.winfo_exists():
            self.settings.show_updates()
        noticed = bool(self.notice and self.notice.winfo_exists())
        if noticed and updates.version:
            self.notice.show()
        if updates.busy:
            self.after(200, self.follow_updates)
        elif updates.setup:
            self.leave()  # main() starts the installer once the window is gone
        elif updates.version and not noticed:
            if self.asked or self.state() in ("normal", "zoomed"):
                self.asked = False
                self.notice = UpdateNotice(self)
            else:  # hidden or minimised: tell them when it's back
                self.after(1000, self.follow_updates)
        else:
            self.asked = False
            if noticed:
                self.notice.lift()

    def rebuild(self, colours=False):
        self.build()
        self.update_all()
        if colours:
            if self.settings and self.settings.winfo_exists():
                self.settings.build()
            if self.notice and self.notice.winfo_exists():
                self.notice.build()
            self.after(300, lambda: paint_title_bar(self))

    def restyle(self, **changes):
        """Change the theme or a colour."""
        self.prefs.update(changes)
        apply_theme(self.prefs)
        self.rebuild(colours=True)
        self.save()

    def set_fader_style(self, style):
        self.prefs["fader"] = Fader.style = style
        for strip in self.strips():
            strip.fader.redraw()
        self.save()

    def set_layout(self, layout):
        if layout == self.prefs["layout"]:
            return
        self.save()  # remembers this layout's size
        self.state("normal")
        self.prefs["layout"] = layout
        if "+" not in self.sizes[layout]:  # first time: open where the window is now
            self.sizes[layout] += "+" + self.geometry().split("+", 1)[1]
        self.fit_window()
        self.rebuild()
        self.update_idletasks()
        self.save()

    def show_mic(self, on):
        self.prefs["mic"] = on
        self.rebuild()
        self.save()

    def use_alphatrack(self, on):
        """Off lets go of the controller and leaves it dark."""
        self.surface.switch(on)
        self.set_pref("alphatrack", on)

    def use_tray(self, on):
        self.tray.switch(on)
        self.set_pref("tray", on)

    def set_pref(self, key, value):
        """A setting that needs no redrawing."""
        self.prefs[key] = value
        self.player.preferred = "" if self.prefs["player"] == "Automatic" else self.prefs["player"]
        self.player.tabs = self.prefs["tabs"]
        self.save()

    def use(self, saved):
        """Switch to an imported settings file."""
        self.read(saved)
        self.memory.restart()
        self.state("normal")
        self.attributes("-topmost", self.on_top)
        apply_theme(self.prefs)
        self.fit_window()
        self.rebuild(colours=True)
        self.surface.switch(self.prefs["alphatrack"])
        self.tray.switch(self.prefs["tray"])
        self.save()

    def media_key(self, key):
        """Control the song on show. With no music player, play opens your music app."""
        item = self.player.main()
        if item:
            self.player.send(item, {0xB1: "try_skip_previous_async", 0xB0: "try_skip_next_async",
                                    0xB3: "try_toggle_play_pause_async"}[key])
        elif key == 0xB3:
            if chosen_player(self.prefs)[0] == "YouTube Music" and focus_youtube_music():
                self.after(300, self.press_play_in_youtube_music)  # already open: start it
            else:
                open_player(self.prefs)

    def show_art(self):
        """Cover art for a song that is playing, or was in the last five minutes."""
        item = self.player.main()
        if item and item["playing"]:
            self.played_at = time.monotonic()
        recent = item and self.played_at and time.monotonic() - self.played_at < 300
        scale = self.winfo_fpixels("1i") / 96
        size = int(min(self.art_box.winfo_height(), self.art_box.winfo_width()) / scale)
        data = item["art"] if recent and size >= 48 else None
        if (data, size) == self.art_shown:
            return
        self.art_shown = (data, size)
        try:
            picture = Image.open(io.BytesIO(data)).convert("RGBA")
        except Exception:  # no song, no room, or no picture
            self.art.place_forget()
            return
        fit = size / max(picture.size)
        image = ctk.CTkImage(picture, picture,
                             size=(int(picture.width * fit), int(picture.height * fit)))
        self.art.configure(image=image)
        self.art.place(relx=0.5, rely=0.5, anchor="center")

    def show_music_icon(self):
        strip = self.rows.get("YouTube Music")
        if not strip or strip.has_icon or "YouTube Music" in self.prefs["icons"]:
            return
        picture = youtube_music_icon()
        if picture:
            strip.has_icon = True
            strip.icon_label.configure(image=ctk.CTkImage(picture, picture, size=(24, 24)),
                                       text="", fg_color="transparent")

    def show_media(self):
        item = self.player.main()
        title, artist = (item["title"], item["artist"]) if item else ("", "")
        if not MediaManager:
            title, artist = "Song info not installed", "see the winrt packages"
        title = title or "Nothing playing"
        self.show_art()
        self.show_music_icon()
        playing = bool(item and item["playing"])
        if (title, artist, playing) != self.media_shown:
            self.media_shown = (title, artist, playing)
            self.song.configure(text=shorten(title, 25))
            self.artist.configure(text=shorten(artist, 30))
            self.play_button.configure(
                text="\ue769" if playing else "\ue768", fg_color=MEDIA if playing else MEDIA_SOFT,
                text_color=text_on(MEDIA) if playing else MEDIA,
                hover_color=MEDIA_PRESS if playing else MEDIA_HOVER)
        length = item["length"] if item else 0
        if not self.seeking:
            self.seek.set(item["position"] / length if length else 0)
        clock = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"
        self.times.configure(
            text=f'{clock(item["position"])}  /  {clock(length)}' if length else "")
        for name, strip in self.rows.items():
            strip.set_media(self.player.for_app(name), self.player)

    def toggle_mic(self):
        if self.mic:
            self.mic_strip.toggle()

    def watch_mic(self):
        """Check the shortcuts and the tray icon, and keep the big mic button up to date."""
        self.check_keys()
        while self.tray.heard:
            word = self.tray.heard.popleft()
            if word == "quit":
                self.leave()
                return
            {"show": self.come_back, "mic": self.toggle_mic,
             "settings": self.settings_from_tray}[word]()
        state = "none" if not self.mic else "muted" if self.mic_strip.muted else "live"
        if state != self.mic_state:
            self.mic_state = state
            self.tray.mic = {"none": "", "muted": "Unmute microphone",
                             "live": "Mute microphone"}[state]
            text, colour = {"none": ("NO MIC", TRACK), "muted": ("MIC MUTED", MIC_MUTED),
                            "live": ("MIC LIVE", MIC_LIVE)}[state]
            self.mic_button.configure(text=text, fg_color=colour,
                                      hover_color=HOVER if state == "none"
                                      else mix(colour, "#000000", 0.82),
                                      text_color=TEXT if state == "none" else MIC_TEXT)
        self.after(50, self.watch_mic)

    def check_keys(self):
        """The shortcuts work everywhere in Windows, so look at the keys themselves."""
        if self.settings and self.settings.winfo_exists() and self.settings.recording:
            return
        now = time.monotonic()
        for which in ("hotkey", "louder", "quieter"):
            keys = self.prefs[which] if which != "hotkey" or self.prefs["mic"] else []
            if not keys or not all(key_down(key) for key in keys):
                self.keys_held.pop(which, None)
                continue
            fresh = which not in self.keys_held
            if not fresh and now < self.keys_held[which]:
                continue
            if which == "hotkey":
                self.keys_held[which] = float("inf")
                self.toggle_mic()
                continue
            self.keys_held[which] = now + (0.4 if fresh else 0.08)  # held down: keep going
            if fresh:
                self.key_app = self.app_in_use()
            strip = self.rows.get(self.key_app)
            if strip:  # in steps of 5%
                step = round(strip.fader.level * 20 + (1 if which == "louder" else -1)) / 20
                strip.moved(min(max(step, 0), 1))

    def app_in_use(self):
        """The channel of the app whose window is in front, or None."""
        try:
            window = win32gui.GetForegroundWindow()
            pid = win32process.GetWindowThreadProcessId(window)[1]
            process = psutil.Process(pid)
            if process.name().lower() == "applicationframehost.exe":  # a frame around a Store app
                inside = []
                win32gui.EnumChildWindows(window, lambda child, _: inside.append(
                    win32process.GetWindowThreadProcessId(child)[1]), None)
                pid = next((other for other in inside if other != pid), pid)
                process = psutil.Process(pid)
            if pid == os.getpid():
                return None
            name = next((n for n, app in self.apps.items() if pid in app.pids), None)
            name = name or program(process)[0]
            if name in self.rows:
                return name
            for name, app in self.apps.items():  # sound from a helper with a name of its own
                for each in app.pids:
                    if any(parent.pid == pid for parent in psutil.Process(each).parents()):
                        return name
        except Exception as error:
            print("Could not tell which app is in use:", error)
        return None

    def strips(self):
        """Every channel that is on show."""
        yield self.master_strip
        if self.prefs["mic"]:
            yield self.mic_strip
        for name, strip in self.rows.items():
            if name not in self.prefs["hidden"]:
                yield strip

    def toggle_meters(self):
        Fader.meters_on = not Fader.meters_on
        for strip in self.strips():
            strip.fader.shown = 0
            strip.fader.redraw()
        self.save()

    def toggle_on_top(self):
        self.on_top = not self.on_top
        self.attributes("-topmost", self.on_top)
        if self.settings and self.settings.winfo_exists():
            self.settings.attributes("-topmost", self.on_top)
        if self.notice and self.notice.winfo_exists():
            self.notice.attributes("-topmost", self.on_top)
        self.save()

    def save(self):
        if self.state() == "normal":  # a maximised size isn't worth keeping
            self.sizes[self.prefs["layout"]] = self.geometry()
        if self.state() in ("normal", "zoomed"):
            self.zoomed = self.state() == "zoomed"
        write_settings({**{self.SIZES[layout][0]: size for layout, size in self.sizes.items()},
                        "pin": self.on_top, "meters": Fader.meters_on,
                        "zoomed": self.zoomed, "prefs": self.prefs})

    def save_soon(self):
        """Save once a fader has stopped moving, not at every step."""
        if self.save_waiting:
            self.after_cancel(self.save_waiting)
        self.save_waiting = self.after(2000, self.save)

    def close(self):
        """The X: hide to the tray if that is switched on, otherwise quit."""
        if not (self.prefs["tray"] and self.tray.ready):  # never hide without a way back
            self.leave()
            return
        self.save()
        if self.settings and self.settings.winfo_exists():
            self.focus_set()  # not left on a window that is going away
            self.settings.destroy()
        self.withdraw()

    def come_back(self):
        if self.state() in ("withdrawn", "iconic"):
            self.state("zoomed" if self.zoomed else "normal")
            self.update_all()
            self.after(100, lambda: paint_title_bar(self))
        self.lift()
        self.focus_force()

    def settings_from_tray(self):
        self.come_back()
        self.open_settings()

    def leave(self):
        self.surface.close()
        self.tray.switch(False)
        self.mic_meter.follow(None, False)
        self.save()
        self.destroy()

    def popup(self, entries, event):
        self.make_menu(self, entries).tk_popup(event.x_root, event.y_root)

    def make_menu(self, parent, entries):
        """Entries are (label, action); a list of entries as the action opens beside it."""
        menu = tk.Menu(parent, tearoff=0, bg=CARD, fg=TEXT, activebackground=ACCENT,
                       activeforeground=text_on(ACCENT))
        for label, action in entries:
            if not label:
                menu.add_separator()
            elif isinstance(action, list):
                menu.add_cascade(label=label, menu=self.make_menu(menu, action))
            else:
                menu.add_command(label=label, command=action)
        return menu

    def app_menu(self, name, event):
        solo = self.surface.solo == name
        entries = [(("●  " if solo else "     ") + "Solo",
                    lambda: self.surface.toggle_solo(name))]
        if name in self.apps and self.apps[name].pids:
            entries.append(("     Output", self.output_entries(name)))
        self.popup(entries + [
            (None, None),
            ("     Rename", lambda: self.rename(name)),
            ("     Change icon", lambda: self.pick_icon(name)),
            ("     Reset icon", lambda: self.change("icons", name, None)),
            ("     Hide", lambda: self.set_hidden(name, True))], event)

    def output_entries(self, name):
        """Where an app can play. The dot is on the choice that Windows has for it."""
        try:
            chosen, found = self.app_outputs.get(min(self.apps[name].pids)), outputs()
        except Exception as error:
            print("Could not read the app's output:", error)
            return [("     Choose in Windows settings", self.open_app_volume)]
        entries = [("Windows default", ""), (None, None),
                   *((self.device_label(place, label), place) for place, label in found.items())]
        if chosen and chosen not in found:
            entries.append(("Not plugged in", chosen))
        return [(label and ("●  " if place == chosen else "     ") + label,
                 lambda p=place: self.send_to(name, p)) for label, place in entries] + [
                     (None, None), ("     Reset all apps", self.reset_outputs)]

    def send_to(self, name, place):
        """Move an app to another output. Some only follow after they are restarted."""
        app, strip = self.apps.get(name), self.rows.get(name)
        if not app or not strip:
            return
        muted = [name] if strip.muted else []
        try:
            self.app_outputs.set(app.pids, place)
        except Exception as error:
            print("Could not change the app's output:", error)
            if messagebox.askyesno(NAME, f"Windows didn't let {NAME} move {strip.label}.\n\n"
                                   "Choose its output in Windows settings instead?", parent=self):
                self.open_app_volume()
            return

        self.after(600, lambda: self.arrived(muted))

    def arrived(self, muted):
        """Show apps on their new output. They can lose their mute on the way."""
        self.update_all()
        for name in muted:
            if name in self.rows:
                self.set_app(name, "SetMute", True)
                self.rows[name].show(self.rows[name].fader.level, True)

    def reset_outputs(self):
        """Put every app back on the Windows default, also hidden and closed ones."""
        if not messagebox.askokcancel(NAME, "Put every app back on the Windows default output?\n\n"
                                      "This includes apps that are closed, and any microphone "
                                      "you chose for an app in Windows settings.", parent=self):
            return
        muted = [name for name, strip in self.rows.items() if strip.muted]
        for app in self.apps.values():  # one by one first, so that open apps move straight away
            try:
                if app.pids:
                    self.app_outputs.set(app.pids, "")
            except Exception as error:
                print("Could not reset an app's output:", error)
        try:
            self.app_outputs.clear()
        except Exception as error:
            print("Could not reset every output:", error)
            if messagebox.askyesno(NAME, "Windows didn't let Remixer reset every app.\n\n"
                                   "Open the Windows page for app outputs instead?", parent=self):
                self.open_app_volume()
        self.after(600, lambda: self.arrived(muted))

    def open_app_volume(self):
        os.startfile("ms-settings:apps-volume")

    def device_menu(self, flow, event):
        current = (AudioUtilities.GetSpeakers() if flow == EDataFlow.eRender
                   else AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone())).id
        found = [(d.id, str(d.FriendlyName)) for d in
                 AudioUtilities.GetAllDevices(flow.value, DEVICE_STATE.ACTIVE.value)]
        entries = [(("●  " if place == current else "     ") + self.device_label(place, name),
                    lambda i=place: self.switch(i)) for place, name in found]
        self.popup(entries + [(None, None), ("     Rename", [
            (self.device_label(*device), lambda d=device: self.rename_device(*d))
            for device in found])], event)

    def current_device_menu(self, strip, event):
        """A right-click on Master or the mic."""
        if not strip.device:  # no microphone
            return
        entries = [("Rename this device", lambda d=strip.device: self.rename_device(*d))]
        if strip.device[0] in self.prefs["device_names"]:
            entries.append(("Use its Windows name",
                            lambda i=strip.device[0]: self.name_device(i, "")))
        self.popup(entries, event)

    def device_label(self, device_id, name):
        """Your name for a device, or else the one Windows has."""
        return self.prefs["device_names"].get(device_id) or name

    def device_note(self, device_id, name):
        """The line under a channel's name: exactly what you typed, or '(SDAC)'."""
        return self.device_label(device_id, name and f"({short_device(name)})")

    def rename_device(self, device_id, name):
        text = self.ask_name(name)
        if text is not None:
            self.name_device(device_id, text)

    def name_device(self, device_id, text):
        """Only Remixer uses this name; Windows and other apps keep their own."""
        if text:
            self.prefs["device_names"][device_id] = text
        else:
            self.prefs["device_names"].pop(device_id, None)
        self.save()
        self.update_all()

    def switch(self, device_id):
        try:
            AudioUtilities.SetDefaultDevice(device_id, roles=[
                ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
        except Exception as error:
            print("Could not switch device:", error)

    # --- renaming, icons, order, hiding and width ---
    def dress(self, name, strip):
        """Apply saved choices to a new channel and hook up its mouse actions."""
        strip.label = self.prefs["names"].get(name) or REAL_NAMES.get(name, name)
        try:
            picture = Image.open(os.path.join(ICON_DIR, self.prefs["icons"][name])).convert("RGBA")
            strip.icon_label.configure(image=ctk.CTkImage(picture, picture, size=(24, 24)),
                                       text="", fg_color="transparent")
        except Exception:
            if name == "YouTube Music":  # a music note until you pick an icon
                strip.icon_label.configure(text="\uec4f", font=("Segoe MDL2 Assets", 20))
        strip.set_width(self.prefs["width"])
        self.bind_grip(strip)
        for part in (strip, strip.icon_label, strip.title_label, strip.subtitle,
                     strip.percent, strip.fader):
            part.bind("<Button-3>", lambda e: self.app_menu(name, e))
        for part in (strip, strip.icon_label, strip.title_label):
            part.bind("<B1-Motion>", lambda e: self.drag(name, e))
            part.bind("<ButtonRelease-1>", lambda e: self.save())
        strip.title_label.bind("<Double-Button-1>", lambda e: self.rename(name))
        strip.icon_label.bind("<Double-Button-1>", lambda e: self.pick_icon(name))
        if name not in self.prefs["order"]:
            self.prefs["order"].append(name)

    def change(self, kind, name, value):
        """Save a new name or icon; the channel is rebuilt on the next refresh."""
        if value:
            self.prefs[kind][name] = value
        else:
            self.prefs[kind].pop(name, None)
        self.save()
        if name in self.rows:
            self.rows.pop(name).destroy()

    def ask_name(self, name):
        """The new name, "" to go back to the original, or None if cancelled."""
        dialog = ctk.CTkInputDialog(title="Rename",
                                    text=f"New name for {name}\n(leave empty to reset)")
        use_icon(dialog)
        text = dialog.get_input()
        return text if text is None else text.strip()

    def rename(self, name):
        text = self.ask_name(name)
        if text is not None:
            self.change("names", name, text)

    def pick_icon(self, name):
        path = filedialog.askopenfilename(
            title="Choose an icon", filetypes=[("Images and programs", "*.png *.ico *.jpg *.exe")])
        if not path:
            return
        try:  # keep our own copy, so moving the original doesn't matter
            found = exe_icon(path) if path.lower().endswith(".exe") else None
            picture = found._light_image if found else Image.open(path).convert("RGBA")
            picture.thumbnail((64, 64))
            os.makedirs(ICON_DIR, exist_ok=True)
            copy = re.sub(r"\W", "_", name) + ".png"
            picture.save(os.path.join(ICON_DIR, copy))
            self.change("icons", name, copy)
        except Exception as error:
            print("Could not use that icon:", error)

    def arrange(self):
        for strip in self.rows.values():
            strip.pack_forget()
        for name in self.prefs["order"]:
            if name in self.rows and name not in self.prefs["hidden"]:
                self.rows[name].pack(**({"side": "left", "fill": "y", "padx": 4, "pady": 4}
                                        if self.rows[name].upright else
                                        {"fill": "x", "padx": 4, "pady": 3}))

    def drag(self, name, event):
        order = self.prefs["order"]
        shown = [n for n in order if n in self.rows and n not in self.prefs["hidden"]]
        others = [n for n in shown if n != name]
        if self.rows[name].upright:
            place = sum(event.x_root > self.rows[n].winfo_rootx() + self.rows[n].winfo_width() / 2
                        for n in others)
        else:
            place = sum(event.y_root > self.rows[n].winfo_rooty() + self.rows[n].winfo_height() / 2
                        for n in others)
        others.insert(place, name)
        if others != shown:
            moved = iter(others)
            self.prefs["order"] = [next(moved) if n in shown else n for n in order]
            self.arrange()

    def set_hidden(self, name, hide):
        hidden = self.prefs["hidden"]
        if hide:
            hidden.append(name)
        elif name in hidden:
            hidden.remove(name)
            if name in self.rows:  # catch up with any changes made while it was hidden
                self.rows[name].set_width(self.prefs["width"])
                self.rows[name].fader.redraw()
        self.arrange()
        self.save()

    def main_menu(self, event):
        """Both settings, Meters, On top and any hidden apps."""
        entries = [(f"     {NAME} settings", self.open_settings),
                   ("     Windows sound settings", self.open_sound_settings),
                   ("     Reset app outputs", self.reset_outputs), (None, None)]
        entries += [(("●  " if on else "     ") + label, action) for label, on, action in (
            ("Meters", Fader.meters_on, self.toggle_meters),
            ("On top", self.on_top, self.toggle_on_top))]
        solo = self.surface.solo
        if solo:
            label = self.prefs["names"].get(solo) or REAL_NAMES.get(solo, solo)
            entries.append((f"●  Solo: {label}", self.surface.end_solo))
        if self.prefs["hidden"]:
            entries.append((None, None))
        entries += [("     Show " + (self.prefs["names"].get(n) or REAL_NAMES.get(n, n)),
                     lambda n=n: self.set_hidden(n, False)) for n in self.prefs["hidden"]]
        if self.prefs["tray"]:  # the X only hides it
            entries += [(None, None), ("     Quit " + NAME, self.leave)]
        self.popup(entries, event)

    def bind_grip(self, strip):
        def start(event):
            self.grab = (event.x_root, self.prefs["width"])

        def apply():
            self.resize_waiting = False
            for other in self.strips():
                other.configure(width=self.prefs["width"])

        def resize(event):
            scale = self.winfo_fpixels("1i") / 96
            width = int(self.grab[1] + (event.x_root - self.grab[0]) / scale)
            width = min(max(width, 88), 200)
            if width != self.prefs["width"]:
                self.prefs["width"] = width
                if not self.resize_waiting:
                    self.resize_waiting = True
                    self.after(33, apply)

        def finish(event):
            for other in self.strips():
                other.set_width(self.prefs["width"])
            self.save()
        strip.grip.bind("<Button-1>", start)
        strip.grip.bind("<B1-Motion>", resize)
        strip.grip.bind("<ButtonRelease-1>", finish)

    # --- media ---
    def seek_to(self):
        item = self.player.main()
        if item and item["length"]:
            self.player.send(item, "try_change_playback_position_async",
                             int(self.seek.get() * item["length"] * 10_000_000))
        self.seeking = False

    def press_play_in_youtube_music(self):
        """With nothing loaded yet, press space in the open YouTube Music window."""
        title = win32gui.GetWindowText(win32gui.GetForegroundWindow()).lower()
        if "youtube music" in title:
            windll.user32.keybd_event(0x20, 0, 0, 0)
            windll.user32.keybd_event(0x20, 0, 2, 0)

    def set_app(self, name, method, value):
        if method == "SetMasterVolume":
            self.memory.note(name, value)
        for volume in self.apps[name].volumes if name in self.apps else ():
            try:
                getattr(volume, method)(value, None)
            except Exception:
                pass

    def animate(self):
        if not Fader.meters_on or self.state() in ("iconic", "withdrawn"):  # nothing to draw
            self.after(250, self.animate)
            return
        for strip in self.strips():
            strip.animate()
        self.after(50, self.animate)

    def refresh(self):
        self.update_all()
        self.after(2000 if self.state() in ("iconic", "withdrawn") else 1000, self.refresh)

    def update_all(self):
        """Read every volume, app and song from Windows."""
        try:
            try:
                if not self.prefs["mic"]:
                    raise LookupError("microphone channel is off")
                device = AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone())
                self.mic, meter = device_controls(device)
                self.mic_strip.device = device.id, str(device.FriendlyName)
                self.mic_strip.set_subtitle(self.device_note(*self.mic_strip.device))
                self.mic_meter.follow(device.id, Fader.meters_on)
                self.mic_strip.meters = [self.mic_meter if sd else meter]
                self.mic_strip.connected = True
                self.mic_strip.show(self.mic.GetMasterVolumeLevelScalar(), self.mic.GetMute())
            except Exception:
                self.mic, self.mic_strip.meters, self.mic_strip.device = None, [], None
                self.mic_meter.follow(None, False)
                self.mic_strip.connected = False
                self.mic_strip.show(0, False)
                self.mic_strip.set_subtitle("(No device)")
            device = AudioUtilities.GetSpeakers()
            self.speakers, meter = device_controls(device)
            self.master_strip.device = device.id, str(device.FriendlyName)
            self.master_strip.set_subtitle(self.device_note(*self.master_strip.device))
            self.master_strip.meters = [meter]
            self.master_strip.show(self.speakers.GetMasterVolumeLevelScalar(),
                                   self.speakers.GetMute())
            self.apps = app_sessions(device.id, {n: app.device for n, app in self.apps.items()})
            self.memory.check(self.apps)  # before the faders are drawn
            for name in list(self.rows):
                if name not in self.apps:
                    self.rows.pop(name).destroy()
            for name, app in self.apps.items():
                if name not in self.rows:
                    strip = Strip(
                        self.list, name, app.path, ACCENT,
                        lambda v, n=name: self.set_app(n, "SetMasterVolume", v),
                        lambda m, n=name: self.set_app(n, "SetMute", m),
                        upright=self.prefs["layout"] == "Landscape")
                    self.rows[name] = strip
                    self.dress(name, strip)
                    self.arrange()
                self.rows[name].meters = app.meters
                self.rows[name].show(app.volumes[0].GetMasterVolume(), app.volumes[0].GetMute())
                self.rows[name].set_output("" if app.device == device.id else self.device_note(
                    app.device, output_name(app.device)))
        except Exception as error:
            print("Audio refresh failed:", error)
        self.after_idle(self.line_up)  # once any new or closed app has been laid out
        self.show_media()


class Log:
    """The packaged app has no console, so messages go to a small file, without repeats."""

    def __init__(self, path):
        self.file = open(path, "w", encoding="utf-8", buffering=1)
        self.seen, self.part = set(), ""

    def write(self, text):
        *lines, self.part = (self.part + text).split("\n")
        for line in lines:
            if line.strip() and line not in self.seen and len(self.seen) < 500:
                self.seen.add(line)
                self.file.write(f"{datetime.now():%H:%M:%S}  {line}\n")
        return len(text)

    def flush(self):
        pass


def only_one():
    """True if no other Remixer is open. The installer looks for this name too, so that it
    never replaces files in use."""
    only_one.mutex = win32event.CreateMutex(None, False, "RemixerIsOpen")
    if win32api.GetLastError() != 183:  # 183 = that name already exists
        return True
    only_one.mutex.Close()
    return False


def already_running():
    """True if Remixer is open already, after bringing it to the front."""
    if only_one():
        return False
    tray = win32gui.FindWindow(Tray.CLASS, None)
    if tray:  # it may be hidden
        try:
            if win32gui.GetWindowText(tray) != Tray.EDITION:
                # another version, still in the tray: quit it from its menu and take over
                win32gui.PostMessage(tray, win32con.WM_COMMAND, 4, 0)
                for _ in range(80):
                    time.sleep(0.1)
                    if only_one():
                        return False
            windll.user32.AllowSetForegroundWindow(-1)
            win32gui.PostMessage(tray, Tray.SHOW, 0, 0)
        except Exception:
            pass
        return True
    window = win32gui.FindWindow("TkTopLevel", NAME)
    if window:
        try:
            if win32gui.IsIconic(window):
                win32gui.ShowWindow(window, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(window)
        except Exception:
            pass
    return True


def main():
    if already_running():
        return
    if FROZEN:
        try:
            os.makedirs(DATA, exist_ok=True)
            sys.stdout = sys.stderr = Log(os.path.join(DATA, "log.txt"))
            print(NAME, VERSION)
        except OSError:
            pass
        # otherwise the browsers and players we open would look for DLLs in our folder
        windll.kernel32.SetDllDirectoryW(None)
    else:  # give the script its own taskbar button and icon instead of Python's
        windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)
    update_startup()
    app = Mixer()
    app.mainloop()
    if app.updates.setup:
        app.updates.install()


if __name__ == "__main__":
    main()
