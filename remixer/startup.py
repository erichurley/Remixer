"""Starting with Windows."""

import os
import re
import sys
import winreg

from . import NAME
from .paths import FROZEN, LAUNCHER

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
        command = f'"{python}" "{LAUNCHER}"'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command)
            else:
                winreg.DeleteValue(key, NAME)
    except OSError as error:
        print("Could not change starting with Windows:", error)


def update_startup():
    """Point 'Start with Windows' at this app if it still opens an older one or a missing file."""
    old, now = startup_command("Mixer"), startup_command()
    program = now.lower()
    # the script before the packaged app, or the single file before it was split up
    replaced = (FROZEN and "pythonw" in program) or "mixer_wide.pyw" in program
    missing = not all(map(os.path.exists, re.findall(r'"([^"]+)"', now)))
    if old or (now and (replaced or missing)):
        start_with_windows(True)
    if old:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "Mixer")
        except OSError:
            pass
