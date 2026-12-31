"""Starting Remixer."""

import os
import sys
import time
import warnings
from ctypes import windll

import win32api
import win32con
import win32event
import win32gui

from . import NAME, VERSION
from .log import Log
from .paths import DATA, FROZEN
from .startup import update_startup
from .ui.tray import Tray
from .ui.window import Mixer

# pycaw warns about unreadable device properties
warnings.filterwarnings("ignore")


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
