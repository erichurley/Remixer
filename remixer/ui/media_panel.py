"""The music panel: the song, its cover, the media buttons and the big mic button."""

import io
import time
from ctypes import windll

import customtkinter as ctk
import win32gui
from PIL import Image

from .. import NAME, theme
from ..music.media import MediaManager
from ..music.players import chosen_player, open_player, players_found
from ..music.youtube_music import focus_youtube_music
from ..theme import MIC_LIVE, MIC_MUTED, MIC_TEXT, mix, text_on
from .widgets import Tip, shorten, symbol_button


class MediaPanel:
    """The song that is playing, its controls, and the buttons for the settings and the mic."""

    def __init__(self, app):
        self.app = app
        self.seeking, self.played_at = False, 0

    def build(self, upright):
        """Music and buttons: down the right in landscape, along the bottom in portrait."""
        self.art_shown = self.media_shown = self.mic_shown = None
        side = ctk.CTkFrame(self.app, fg_color=theme.CARD, corner_radius=10)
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
            ("\ue892", 0xB1, "Previous"),
            ("\ue768", 0xB3, self.play_tip),
            ("\ue893", 0xB0, "Next"),
        ):
            made = symbol_button(
                media,
                symbol,
                lambda k=key: self.media_key(k),
                width,
                height,
                14,
                fg_color=theme.MEDIA_SOFT,
                hover_color=theme.MEDIA_HOVER,
                text_color=theme.MEDIA,
            )
            made.pack(side="left", padx=2 if upright else (0, 4))
            Tip(made, tip)
            if key == 0xB3:
                self.play_button = made

        # the picture never makes the window bigger
        self.art_box = ctk.CTkFrame(
            controls,
            width=210 if upright else 78,
            height=1 if upright else 78,
            fg_color="transparent",
        )
        self.art_box.pack_propagate(False)
        self.art = ctk.CTkLabel(self.art_box, text="")
        self.art_box.bind("<Configure>", lambda e: self.show_art())
        words = controls
        if not upright:
            self.art_box.pack(side="left", padx=(0, 10))
            words = ctk.CTkFrame(controls, fg_color="transparent")
            words.pack(side="left", fill="x", expand=True)
        place = "center" if upright else "w"
        self.song = ctk.CTkLabel(
            words,
            text="Nothing playing",
            width=210,
            height=22,
            font=(theme.FAMILY, 15, "bold"),
            text_color=theme.TEXT,
            anchor=place,
        )
        self.artist = ctk.CTkLabel(
            words,
            text="",
            width=210,
            height=20,
            font=(theme.FAMILY, 13),
            text_color=theme.DIM,
            anchor=place,
        )
        self.seek = ctk.CTkSlider(
            words,
            width=210,
            height=14,
            from_=0,
            to=1,
            progress_color=theme.MEDIA,
            fg_color=theme.TRACK,
            button_color=theme.TEXT,
            button_hover_color=theme.DIM,
            command=lambda v: setattr(self, "seeking", True),
        )
        self.times = ctk.CTkLabel(words, text="", height=16, font=theme.SMALL, text_color=theme.DIM)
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
            grid,
            width=90,
            height=38,
            text="NO MIC",
            fg_color=theme.TRACK,
            hover_color=theme.HOVER,
            font=(theme.FAMILY, 12, "bold"),
            command=self.app.devices.toggle_mic,
        )
        tools = [
            symbol_button(grid, symbol, action, 36, 38, 16, text_color=colour)
            for symbol, colour, action in (
                ("\ue713", theme.TEXT, self.app.open_settings),
                ("\ue767", theme.TEXT, self.app.open_sound_settings),
                ("\uec4f", theme.MASTER, lambda: open_player(self.app.prefs)),
            )
        ]
        for tool, tip in zip(tools, (NAME + " settings", "Windows sound settings", self.music_tip)):
            Tip(tool, tip)
        if upright:
            for tool in tools:
                tool.pack(side="left", padx=(0, 4))
            if self.app.prefs["mic"]:
                self.mic_button.pack(side="right")
        else:
            if self.app.prefs["mic"]:
                self.mic_button.pack(side="right", padx=(6, 0))
            for tool in reversed(tools):
                tool.pack(side="right", padx=(4, 0))
        self.parts = (side, controls, self.song, self.artist, self.times, self.art_box, self.art)

    def show_mic(self, state):
        """Colour the big mic button. The state is "none", "muted" or "live"."""
        if state == self.mic_shown:
            return
        self.mic_shown = state
        text, colour = {
            "none": ("NO MIC", theme.TRACK),
            "muted": ("MIC MUTED", MIC_MUTED),
            "live": ("MIC LIVE", MIC_LIVE),
        }[state]
        self.mic_button.configure(
            text=text,
            fg_color=colour,
            hover_color=theme.HOVER if state == "none" else mix(colour, "#000000", 0.82),
            text_color=theme.TEXT if state == "none" else MIC_TEXT,
        )

    def play_tip(self):
        item = self.app.player.main()
        if not item:
            return self.music_tip()
        return "Pause" if item["playing"] else "Play"

    def music_tip(self):
        name = self.app.prefs["player"]
        if name == "Automatic":
            name = next(iter(players_found() or ()), "your music app")
        return "Open " + name

    def media_key(self, key):
        """Control the song on show. With no music player, play opens your music app."""
        item = self.app.player.main()
        if item:
            self.app.player.send(
                item,
                {
                    0xB1: "try_skip_previous_async",
                    0xB0: "try_skip_next_async",
                    0xB3: "try_toggle_play_pause_async",
                }[key],
            )
        elif key == 0xB3:
            if chosen_player(self.app.prefs)[0] == "YouTube Music" and focus_youtube_music():
                self.app.after(300, self.press_play_in_youtube_music)  # already open: start it
            else:
                open_player(self.app.prefs)

    def press_play_in_youtube_music(self):
        """With nothing loaded yet, press space in the open YouTube Music window."""
        title = win32gui.GetWindowText(win32gui.GetForegroundWindow()).lower()
        if "youtube music" in title:
            windll.user32.keybd_event(0x20, 0, 0, 0)
            windll.user32.keybd_event(0x20, 0, 2, 0)

    def seek_to(self):
        item = self.app.player.main()
        if item and item["length"]:
            self.app.player.send(
                item,
                "try_change_playback_position_async",
                int(self.seek.get() * item["length"] * 10_000_000),
            )
        self.seeking = False

    def show_art(self):
        """Cover art for a song that is playing, or was in the last five minutes."""
        item = self.app.player.main()
        if item and item["playing"]:
            self.played_at = time.monotonic()
        recent = item and self.played_at and time.monotonic() - self.played_at < 300
        scale = self.app.winfo_fpixels("1i") / 96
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
        image = ctk.CTkImage(
            picture, picture, size=(int(picture.width * fit), int(picture.height * fit))
        )
        self.art.configure(image=image)
        self.art.place(relx=0.5, rely=0.5, anchor="center")

    def show_media(self):
        item = self.app.player.main()
        title, artist = (item["title"], item["artist"]) if item else ("", "")
        if not MediaManager:
            title, artist = "Song info not installed", "see the winrt packages"
        title = title or "Nothing playing"
        self.show_art()
        self.app.channels.show_music_icon()
        playing = bool(item and item["playing"])
        if (title, artist, playing) != self.media_shown:
            self.media_shown = (title, artist, playing)
            self.song.configure(text=shorten(title, 25))
            self.artist.configure(text=shorten(artist, 30))
            self.play_button.configure(
                text="\ue769" if playing else "\ue768",
                fg_color=theme.MEDIA if playing else theme.MEDIA_SOFT,
                text_color=text_on(theme.MEDIA) if playing else theme.MEDIA,
                hover_color=theme.MEDIA_PRESS if playing else theme.MEDIA_HOVER,
            )
        length = item["length"] if item else 0
        if not self.seeking:
            self.seek.set(item["position"] / length if length else 0)
        clock = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"
        self.times.configure(
            text=f"{clock(item['position'])}  /  {clock(length)}" if length else ""
        )
        for name, strip in self.app.channels.rows.items():
            strip.set_media(self.app.player.for_app(name), self.app.player)
