"""The keyboard shortcuts that work everywhere in Windows."""

import os
import time

import psutil
import win32gui
import win32process

from .audio.programs import program
from .desktop import key_down


class Shortcuts:
    """Watches for the mic and volume shortcuts."""

    def __init__(self, app):
        self.app = app
        self.keys_held, self.key_app = {}, None  # shortcuts that are down: when to repeat

    def check(self):
        """The shortcuts work everywhere in Windows, so look at the keys themselves."""
        if self.app.settings and self.app.settings.winfo_exists() and self.app.settings.recording:
            return
        now = time.monotonic()
        for which in ("hotkey", "louder", "quieter"):
            keys = self.app.prefs[which] if which != "hotkey" or self.app.prefs["mic"] else []
            if not keys or not all(key_down(key) for key in keys):
                self.keys_held.pop(which, None)
                continue
            fresh = which not in self.keys_held
            if not fresh and now < self.keys_held[which]:
                continue
            if which == "hotkey":
                self.keys_held[which] = float("inf")
                self.app.devices.toggle_mic()
                continue
            self.keys_held[which] = now + (0.4 if fresh else 0.08)  # held down: keep going
            if fresh:
                self.key_app = self.app_in_use()
            strip = self.app.channels.rows.get(self.key_app)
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
                win32gui.EnumChildWindows(
                    window,
                    lambda child, _: inside.append(win32process.GetWindowThreadProcessId(child)[1]),
                    None,
                )
                pid = next((other for other in inside if other != pid), pid)
                process = psutil.Process(pid)
            if pid == os.getpid():
                return None
            name = next((n for n, app in self.app.channels.apps.items() if pid in app.pids), None)
            name = name or program(process)[0]
            if name in self.app.channels.rows:
                return name
            for (
                name,
                app,
            ) in self.app.channels.apps.items():  # sound from a helper with a name of its own
                for each in app.pids:
                    if any(parent.pid == pid for parent in psutil.Process(each).parents()):
                        return name
        except Exception as error:
            print("Could not tell which app is in use:", error)
        return None
