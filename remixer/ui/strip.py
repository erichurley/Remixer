"""One channel of the mixer."""

import tkinter as tk

import customtkinter as ctk

from .. import theme
from ..icons import exe_icon, package_icon, system_icon
from ..theme import MIC_LIVE, MIC_MUTED, MIC_TEXT, contrast, mix
from .fader import Fader
from .widgets import shorten, symbol_button


class Strip(ctk.CTkFrame):
    """One channel: a column in landscape, a row in portrait."""

    def __init__(self, parent, name, path, colour, on_volume, on_mute, glyph=None, upright=True):
        super().__init__(parent, width=108, height=66, fg_color=theme.CARD, corner_radius=10)
        self.upright, self.on_volume, self.on_mute = upright, on_volume, on_mute
        self.muted, self.state_shown, self.media_shown = False, None, None
        self.meters, self.scale_meter = [], True
        self.connected = True  # False only for a microphone that isn't there
        self.label, self.has_icon = name, False
        self.output, self.solo = "", False
        self.device = None  # Master and the mic: the (id, Windows name) of what they control
        image = (
            system_icon(path)
            if name == "System sounds"
            else (exe_icon(path) or (path and package_icon(path)))
        )
        self.icon_label = ctk.CTkLabel(
            self,
            image=image or None,
            text="" if image else glyph or name[0],
            width=36,
            height=36,
            corner_radius=8,
            font=("Segoe MDL2 Assets", 20) if glyph else theme.FONT,
            text_color=colour,
            fg_color="transparent" if image else theme.TRACK,
        )
        self.fader = Fader(self, colour, self.moved, upright)
        self.percent = ctk.CTkLabel(self, text="", width=40, font=theme.SMALL, text_color=theme.DIM)
        self.grip = tk.Frame(self, width=8, bg=theme.CARD, cursor="sb_h_double_arrow")
        (self.build_column if upright else self.build_row)()

    def build_column(self):
        self.pack_propagate(False)
        self.icon_label.pack(pady=(10, 2))
        self.title_label = ctk.CTkLabel(
            self, text="", width=90, font=theme.SMALL, text_color=theme.TEXT
        )
        self.title_label.pack(padx=4)
        space = ctk.CTkFrame(self, height=32, fg_color="transparent")
        space.pack(fill="x", padx=4)
        space.pack_propagate(False)
        self.subtitle = ctk.CTkLabel(
            space,
            text="",
            width=100,
            height=32,
            wraplength=100,
            font=(theme.FAMILY, 11),
            text_color=theme.DIM,
        )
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
        self.title_label = ctk.CTkLabel(
            words, text="", height=20, font=theme.SMALL, text_color=theme.TEXT, anchor="w"
        )
        self.title_label.pack(fill="x")
        self.subtitle = ctk.CTkLabel(
            words, text="", height=16, font=(theme.FAMILY, 11), text_color=theme.DIM, anchor="w"
        )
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
        self.button = ctk.CTkButton(
            parent,
            text=self.words[0],
            height=28,
            fg_color=theme.TRACK,
            font=(theme.FAMILY, 13) if self.upright else ("Segoe MDL2 Assets", 13),
            width=68 if self.upright else 66,
            hover_color=theme.HOVER,
            text_color=theme.TEXT,
            command=self.toggle,
        )
        self.play = symbol_button(
            parent,
            "",
            None,
            28,
            28,
            12,
            fg_color=theme.MEDIA_SOFT,
            hover_color=theme.MEDIA_HOVER,
            text_color=theme.MEDIA,
        )
        # the button's words, colour and text colour: normally, then while muted
        self.looks = (self.words[0], theme.TRACK, theme.TEXT), (self.words[1], theme.RED, "#eef0f4")

    def show_live(self):
        """For the mic: red while it is live, green while it is muted."""
        self.looks = ("Live", MIC_LIVE, MIC_TEXT), ("Muted", MIC_MUTED, MIC_TEXT)
        self.button.configure(font=(theme.FAMILY, 13))

    def show(self, level, muted):
        muted = bool(muted)
        if (level, muted, self.connected) == self.state_shown:
            return  # nothing to redraw
        self.state_shown, self.muted = (level, muted, self.connected), muted
        words, fill, colour = (
            self.looks[muted] if self.connected else ("No mic", theme.TRACK, theme.TEXT)
        )
        self.fader.set_level(level, muted)
        self.show_percent()
        self.button.configure(
            text=words,
            fg_color=fill,
            text_color=colour,
            hover_color=theme.HOVER if fill == theme.TRACK else mix(fill, "#000000", 0.82),
        )

    def show_percent(self):
        """The volume, marked in the accent colour while this is the app playing solo."""
        text = f"{round(self.fader.level * 100)}%"
        if self.solo:  # a row has no room for both
            text = f"Solo  {text}" if self.upright else "Solo"
        self.percent.configure(text=text, text_color=theme.ACCENT if self.solo else theme.DIM)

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
        self.title_label.configure(
            width=width - 14, text=shorten(self.label, max(int(width / 7.5), 8))
        )
        self.subtitle.configure(width=width - 14, wraplength=width - 14)

    def highlight(self, on):
        """Tint and outline the whole tile while it is the one on the AlphaTrack's fader."""
        tile = mix(theme.ACCENT, theme.CARD, 0.2) if on else theme.CARD
        # an accent too close to the theme's own colours is moved towards the text colour
        edges = (mix(theme.ACCENT, theme.TEXT, amount / 5) for amount in range(5, 0, -1))
        edge = next(
            (e for e in edges if min(contrast(e, theme.CARD), contrast(e, theme.BG)) > 3),
            theme.TEXT,
        )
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
