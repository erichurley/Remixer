"""The icon by the clock."""

import glob
import os
import sys
import threading
import zlib
from collections import deque

import win32api
import win32con
import win32gui

from .. import NAME, VERSION
from ..icons import icon_file
from ..paths import FROZEN, HERE


def edition():
    """Different for every version of the code, so that a new one can replace an old one."""
    if FROZEN:
        files = [sys.executable]
    else:
        files = sorted(
            glob.glob(os.path.join(glob.escape(HERE), "remixer", "**", "*.py"), recursive=True)
        )
    code = 0
    try:
        for path in files:
            with open(path, "rb") as file:
                code = zlib.crc32(file.read(), code)
    except OSError:
        return NAME
    return f"{NAME} {VERSION} {code:08x}"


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
                self.CLICKED: self.clicked,
                self.SHOW: self.asked,
                win32con.WM_COMMAND: self.chosen,
                win32con.WM_DESTROY: self.gone,
                # Windows sends this when its taskbar starts, or restarts after a crash
                win32gui.RegisterWindowMessage("TaskbarCreated"): self.add,
            }
            win32gui.RegisterClass(kind)
            size = win32api.GetSystemMetrics(win32con.SM_CXSMICON)
            self.icon = win32gui.LoadImage(
                0, icon_file(), win32con.IMAGE_ICON, size, size, win32con.LR_LOADFROMFILE
            )
            self.window = win32gui.CreateWindow(
                self.CLASS, self.EDITION, 0, 0, 0, 0, 0, 0, 0, kind.hInstance, None
            )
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
            win32gui.Shell_NotifyIcon(
                win32gui.NIM_ADD,
                (
                    self.window,
                    0,
                    win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
                    self.CLICKED,
                    self.icon,
                    NAME,
                ),
            )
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
            for number, text in (
                (1, "Open " + NAME),
                (2, self.mic),
                (3, "Settings"),
                (0, ""),
                (4, "Quit " + NAME),
            ):
                if text:
                    win32gui.AppendMenu(menu, win32con.MF_STRING, number, text)
                elif not number:
                    win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            try:
                win32gui.SetForegroundWindow(window)  # or a click elsewhere won't close the menu
            except Exception:
                pass
            x, y = win32gui.GetCursorPos()
            win32gui.TrackPopupMenu(
                menu, win32con.TPM_LEFTALIGN | win32con.TPM_RIGHTBUTTON, x, y, 0, window, None
            )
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
