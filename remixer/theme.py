"""Colours and fonts."""

from tkinter import font as tkfont

import customtkinter as ctk

# the two mic buttons, deep enough for white text in every theme
MIC_LIVE, MIC_MUTED, MIC_TEXT = "#c23846", "#1a7b4a", "#eef0f4"
# CAP is the fader knob, SLOT the groove it runs in
THEMES = {
    "Near black": dict(
        BG="#08090b",
        CARD="#111318",
        TRACK="#23262e",
        HOVER="#323640",
        TEXT="#eef0f4",
        DIM="#8b92a3",
        SLOT="#000000",
        SHADOW="#000000",
        CAP="#3b3f4a",
        CAP_EDGE="#6a7080",
        CAP_LINE="#1b1d23",
    ),
    "Graphite": dict(
        BG="#17181b",
        CARD="#212327",
        TRACK="#33363c",
        HOVER="#43474f",
        TEXT="#f0f1f3",
        DIM="#9a9fa9",
        SLOT="#0d0e10",
        SHADOW="#121315",
        CAP="#4c5058",
        CAP_EDGE="#7d828c",
        CAP_LINE="#26282c",
    ),
    "Midnight": dict(
        BG="#070b16",
        CARD="#0e1526",
        TRACK="#1e2942",
        HOVER="#2c3a5a",
        TEXT="#eaf0ff",
        DIM="#8796b8",
        SLOT="#03050b",
        SHADOW="#04070f",
        CAP="#33415f",
        CAP_EDGE="#64769f",
        CAP_LINE="#141c30",
    ),
    "Light": dict(
        BG="#e9ebef",
        CARD="#ffffff",
        TRACK="#e2e5eb",
        HOVER="#cfd4dd",
        TEXT="#15171c",
        DIM="#5f6778",
        SLOT="#cdd2db",
        SHADOW="#d3d7df",
        CAP="#f4f5f8",
        CAP_EDGE="#9aa2b1",
        CAP_LINE="#b9bfca",
    ),
}
COLOURS = {
    "Blue": "#7aa2ff",
    "Teal": "#4fd1c5",
    "Green": "#5fd38d",
    "Yellow": "#f2cf63",
    "Orange": "#ff9f5a",
    "Pink": "#ff7eb6",
    "Purple": "#b08cff",
    "White": "#dfe3ec",
}
FADERS = ("Desk", "Slim", "Block")
LAYOUTS = ("Landscape", "Portrait")
FAMILY = "Segoe UI Variable Text"
FONT, SMALL = (FAMILY, 14), (FAMILY, 12)

# The colours of the current theme. apply_theme() changes them while Remixer runs, so read them as
# theme.BG and so on: a copy made by "from theme import BG" would never change.
BG = CARD = TRACK = HOVER = TEXT = DIM = SLOT = SHADOW = CAP = CAP_EDGE = CAP_LINE = ""
ACCENT = MEDIA = MEDIA_SOFT = MEDIA_HOVER = MEDIA_PRESS = MASTER = GREEN = RED = ""


def mix(colour, other, amount):
    """`amount` of `colour` blended into `other`."""
    pairs = ((int(colour[i : i + 2], 16), int(other[i : i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(a * amount + b * (1 - amount)):02x}" for a, b in pairs)


def contrast(colour, other):
    """How well two colours stand apart, from 1 (the same) to 21 (black and white)."""

    def light(value):
        parts = [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(
            share * (part / 12.92 if part <= 0.04 else ((part + 0.055) / 1.055) ** 2.4)
            for share, part in zip((0.2126, 0.7152, 0.0722), parts)
        )

    pair = sorted((light(colour), light(other)))
    return (pair[1] + 0.05) / (pair[0] + 0.05)


def text_on(colour):
    """Near black or white, whichever reads better on `colour`."""
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return "#08090b" if red * 0.3 + green * 0.59 + blue * 0.11 > 130 else "#ffffff"


def apply_theme(prefs):
    """Set the colours every widget is built with."""
    look = THEMES.get(prefs["theme"], THEMES["Near black"])
    light = look is THEMES["Light"]
    deepen = (lambda c: mix(c, "#000000", 0.72)) if light else (lambda c: c)
    accent = deepen(prefs["accent"])
    media = deepen(prefs["media_colour"] or prefs["accent"])
    globals().update(
        look,
        ACCENT=accent,
        MEDIA=media,
        MASTER=deepen("#ffb86b"),
        GREEN=deepen("#4fd18b"),
        RED="#d64550" if light else "#e5626b",
        MEDIA_SOFT=mix(media, look["CARD"], 0.16),
        MEDIA_HOVER=mix(media, look["CARD"], 0.28),
        MEDIA_PRESS=mix(media, "#000000", 0.82),
    )
    ctk.set_appearance_mode("light" if light else "dark")


def pick_fonts():
    """Windows 10 doesn't have the newer Segoe."""
    global FAMILY, FONT, SMALL
    if FAMILY not in tkfont.families():
        FAMILY = "Segoe UI"
    FONT, SMALL = (FAMILY, 14), (FAMILY, 12)
