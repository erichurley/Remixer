"""Remixer's own icon, and the icons of other programs."""

import glob
import os
import re
from ctypes import c_void_p, create_string_buffer, windll

import customtkinter as ctk
import win32con
import win32gui
from PIL import Image, ImageDraw

from . import VERSION
from .paths import DATA, packed_file


def draw_icon(size):
    """The app's icon: three faders on a dark tile, bolder at taskbar sizes."""
    small, unit = size <= 32, size * 8 / 64  # drawn 8 times bigger, then smoothed
    image = Image.new("RGBA", (size * 8, size * 8))
    draw = ImageDraw.Draw(image)

    def box(x1, y1, x2, y2, radius, colour):
        draw.rounded_rectangle(
            [round(v * unit) for v in (x1, y1, x2, y2)], radius * unit, fill=colour
        )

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
    packed = packed_file("remixer.ico")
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
        files = [
            f
            for f in glob.glob(glob.escape(stem) + "*" + ext)
            if "contrast" not in f and "lightunplated" not in f
        ]
        best = max(files, key=lambda f: ("unplated" in f, os.path.getsize(f)))
        picture = Image.open(best).convert("RGBA")
        return ctk.CTkImage(picture, picture, size=(24, 24))
    except Exception:
        return None


def system_icon(path):
    """Your own system_sounds.png if present, otherwise an icon from Windows."""
    custom = os.path.join(DATA, "system_sounds.png")
    if os.path.exists(custom):
        picture = Image.open(custom).convert("RGBA")
        return ctk.CTkImage(picture, picture, size=(24, 24))
    return exe_icon(path) or exe_icon(os.path.expandvars(r"%SystemRoot%\System32\SndVol.exe"))
