"""Small questions for Windows about the screen, the keyboard and names."""

from ctypes import byref, c_int, create_unicode_buffer, windll

import win32api

from . import theme


def session_label(text):
    """Windows stores some names as references such as @file.dll,-123."""
    if text.startswith("@"):
        buffer = create_unicode_buffer(260)
        if windll.shlwapi.SHLoadIndirectString(text, buffer, 260, None) == 0:
            return buffer.value
        return ""
    return text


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
        dark = c_int(theme.BG < "#8")  # light or dark buttons
        windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(dark), 4)
        for attribute, colour in ((35, theme.BG), (36, theme.TEXT)):
            value = c_int(int(colour[5:] + colour[3:5] + colour[1:3], 16))  # Windows wants BGR
            windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, byref(value), 4)
    except Exception:
        pass  # Windows 10, or the window has just closed


def key_down(key):
    return bool(windll.user32.GetAsyncKeyState(key) & 0x8000)
