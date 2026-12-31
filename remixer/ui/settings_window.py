"""The settings window."""

import os
import threading
import webbrowser
from tkinter import colorchooser, filedialog

import customtkinter as ctk

from .. import AUTHOR, NAME, REPO, VERSION, theme
from ..desktop import key_down, paint_title_bar, work_area
from ..icons import draw_icon, use_icon
from ..music.players import installed_players, players_found
from ..music.youtube_music import find_browsers, music_shortcut
from ..paths import SETTINGS, packed_file
from ..startup import start_with_windows, starts_with_windows
from ..storage import bring_in
from ..theme import COLOURS, FADERS, LAYOUTS, THEMES, text_on
from .fader import Fader


class Settings(ctk.CTkToplevel):
    """The settings window. Every change shows in the mixer straight away."""

    WIDTH = 460
    # customtkinter hides a window to recolour its title bar, and this one could stay hidden.
    # paint_title_bar does the same job without hiding anything.
    _deactivate_windows_window_header_manipulation = True

    def __init__(self, app):
        super().__init__(app, fg_color=theme.BG)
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
        self.configure(fg_color=theme.BG)
        self.body = ctk.CTkScrollableFrame(
            self,
            fg_color=theme.BG,
            corner_radius=0,
            scrollbar_button_color=theme.TRACK,
            scrollbar_button_hover_color=theme.HOVER,
        )
        self.recording, self.keys, self.box = None, {}, self.body  # box is where new rows go

        self.section("Appearance")
        self.choice("Theme", list(THEMES), prefs["theme"], lambda v: self.app.restyle(theme=v))
        self.choice("Fader style", FADERS, prefs["fader"], self.app.set_fader_style)
        self.choice("Layout", LAYOUTS, prefs["layout"], self.app.set_layout)
        self.swatches("Faders and accents", "accent", False)
        self.swatches("Media buttons", "media_colour", True)

        self.section("Music")
        self.player_menu = self.menu(
            "Music app",
            ["Automatic"],
            self.player_name(),
            self.pick_player,
            "The note button opens this one, and play starts it.",
        )
        browsers = ["Automatic", *find_browsers()]
        if music_shortcut():
            browsers.append("Installed app")
        self.menu(
            "Open YouTube Music with",
            browsers,
            prefs["browser"] if prefs["browser"] in browsers else "Automatic",
            lambda v: self.app.set_pref("browser", v),
            "Another browser means signing in there once.",
        )
        self.switch(
            "Show browser tabs in the media panel",
            prefs["tabs"],
            lambda on: self.app.set_pref("tabs", on),
            "For YouTube or a web player in a normal tab.",
        )

        self.section("Mixer")
        self.switch("Level meters", Fader.meters_on, lambda on: self.app.toggle_meters())
        self.switch("Keep on top", self.app.on_top, lambda on: self.app.toggle_on_top())
        self.switch("Microphone channel", prefs["mic"], self.app.show_mic)
        self.shortcut("Mic mute shortcut", "hotkey")
        self.shortcut("Turn current app up", "louder", "Works on the app or game you're using.")
        self.shortcut("Turn current app down", "quieter")
        self.switch(
            "Remember app volumes",
            prefs["remember"],
            lambda on: self.app.set_pref("remember", on),
            "Puts an app back where you had it, even after a reinstall.",
        )
        self.switch("Start with Windows", starts_with_windows(), start_with_windows)
        self.switch(
            "Close to the system tray",
            prefs["tray"],
            self.app.use_tray,
            "The X hides Remixer. Bring it back from its icon by the clock.",
        )

        self.section("Saved data")
        files = self.row("Names, icons and settings")
        for text, action in (("Import…", self.bring_in), ("Open folder", self.open_folder)):
            ctk.CTkButton(
                files,
                text=text,
                width=90,
                height=30,
                fg_color=theme.TRACK,
                font=theme.SMALL,
                hover_color=theme.HOVER,
                text_color=theme.TEXT,
                command=action,
            ).pack(side="right", padx=(6, 0))

        self.advanced()
        self.section("About")
        self.switch(
            "Check for updates when Remixer opens",
            prefs["updates"],
            lambda on: self.app.set_pref("updates", on),
        )
        self.about()
        self.body.pack(fill="both", expand=True)
        if old:
            old.destroy()
            self.update_idletasks()
            self.body._parent_canvas.yview_moveto(place)
        if players_found() is not None:
            self.list_players()
        self.after(300, lambda: paint_title_bar(self))

    def section(self, text):
        ctk.CTkLabel(
            self.box, text=text, font=(theme.FAMILY, 15, "bold"), text_color=theme.TEXT, anchor="w"
        ).pack(fill="x", padx=14, pady=(14, 4))

    def row(self, text, hint=None):
        row = ctk.CTkFrame(self.box, fg_color=theme.CARD, corner_radius=10)
        row.pack(fill="x", padx=(10, 6), pady=2)
        inner = ctk.CTkFrame(row, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=7)
        if hint:
            self.hint = ctk.CTkLabel(
                inner,
                text=hint,
                font=(theme.FAMILY, 11),
                text_color=theme.DIM,
                height=16,
                anchor="w",
            )
            self.hint.pack(side="bottom", fill="x")
        ctk.CTkLabel(
            inner, text=text, font=theme.SMALL, text_color=theme.TEXT, height=30, anchor="w"
        ).pack(side="left")
        return inner

    def advanced(self):
        """Things most people don't need, folded away until the heading is clicked."""
        self.fold = ctk.CTkButton(
            self.body,
            height=42,
            corner_radius=10,
            fg_color=theme.CARD,
            hover_color=theme.TRACK,
            text_color=theme.TEXT,
            anchor="w",
            font=(theme.FAMILY, 15, "bold"),
            text="  Advanced",
            command=self.unfold,
        )
        self.fold.pack(fill="x", padx=(10, 6), pady=(18, 2))
        self.arrow = ctk.CTkLabel(
            self.fold,
            text="",
            width=20,
            height=20,
            text_color=theme.DIM,
            font=("Segoe MDL2 Assets", 12),
        )
        self.arrow.place(relx=1, x=-14, rely=0.5, anchor="e")
        self.arrow.bind("<Button-1>", lambda e: self.unfold())
        self.folded = self.box = ctk.CTkFrame(self.body, fg_color=theme.BG, corner_radius=0)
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
                self.fold.winfo_y() / max(self.body.winfo_height(), 1)
            )

    def controllers(self):
        """Physical controllers, one row each."""
        self.section("Hardware controllers")
        ctk.CTkLabel(
            self.box,
            text="Physical faders and knobs that plug in by USB and work "
            "Remixer from your desk. Only turn one on if you own it.",
            font=(theme.FAMILY, 11),
            text_color=theme.DIM,
            wraplength=400,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 4))
        self.switch(
            "Frontier AlphaTrack",
            self.app.prefs["alphatrack"],
            self.app.use_alphatrack,
            self.track_status(),
        )
        self.track_hint = self.hint
        self.track_button = ctk.CTkButton(
            self.hint.master,
            width=110,
            height=30,
            fg_color=theme.TRACK,
            font=theme.SMALL,
            hover_color=theme.HOVER,
            text_color=theme.TEXT,
            text="",
            command=self.app.surface.link.set_up,
        )

    def track_status(self):
        return self.app.surface.link.status or "One motorised fader, with a small screen. Off."

    def about(self):
        row = ctk.CTkFrame(self.body, fg_color=theme.CARD, corner_radius=10)
        row.pack(fill="x", padx=(10, 6), pady=(2, 12))
        top = ctk.CTkFrame(row, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(12, 6))
        picture = draw_icon(96)
        ctk.CTkLabel(top, text="", image=ctk.CTkImage(picture, picture, size=(48, 48))).pack(
            side="left", padx=(0, 12)
        )
        words = ctk.CTkFrame(top, fg_color="transparent")
        words.pack(side="left")
        look = dict(
            height=30,
            font=theme.SMALL,
            fg_color=theme.TRACK,
            hover_color=theme.HOVER,
            text_color=theme.TEXT,
        )
        ctk.CTkLabel(
            words,
            text=NAME,
            font=(theme.FAMILY, 16, "bold"),
            text_color=theme.TEXT,
            height=24,
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            words,
            text=f"Version {VERSION}, by {AUTHOR}",
            font=theme.SMALL,
            text_color=theme.DIM,
            height=18,
            anchor="w",
        ).pack(fill="x")
        licences = packed_file("LICENCES.txt")
        if os.path.exists(licences):  # only in the packaged app
            ctk.CTkButton(
                top, text="Licences", width=90, **look, command=lambda: os.startfile(licences)
            ).pack(side="right")
        links = ctk.CTkFrame(row, fg_color="transparent")
        links.pack(fill="x", padx=12, pady=(2, 8))
        ctk.CTkButton(links, text="GitHub", width=80, **look, command=self.open_github).pack(
            side="left"
        )
        self.check = ctk.CTkButton(
            links,
            text="Check for updates",
            width=130,
            **look,
            command=lambda: self.app.check_updates(asked=True),
        )
        self.check.pack(side="left", padx=8)
        self.update_words = ctk.CTkLabel(
            links,
            text="",
            font=(theme.FAMILY, 11),
            text_color=theme.DIM,
            height=30,
            wraplength=160,
            justify="left",
            anchor="w",
        )
        self.update_words.pack(side="left", fill="x", expand=True)
        self.show_updates()
        ctk.CTkLabel(
            row,
            text="Made with Python, CustomTkinter, pycaw, comtypes, Pillow, "
            "psutil, pywin32, PyWinRT, sounddevice and PortAudio.",
            font=(theme.FAMILY, 11),
            text_color=theme.DIM,
            wraplength=390,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=12, pady=(0, 12))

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
            self.row(text),
            values=list(values),
            font=theme.SMALL,
            height=30,
            fg_color=theme.TRACK,
            unselected_color=theme.TRACK,
            unselected_hover_color=theme.HOVER,
            selected_color=theme.ACCENT,
            selected_hover_color=theme.ACCENT,
            text_color=theme.TEXT,
            command=lambda v: (control.recolour(), self.app.after(20, lambda: action(v))),
        )

        def recolour():  # dark text on the light accent, light text elsewhere
            for name, part in control._buttons_dict.items():
                part.configure(
                    text_color=text_on(theme.ACCENT) if name == control.get() else theme.TEXT
                )

        control.recolour = recolour
        control.set(value if value in values else values[0])
        recolour()
        control.pack(side="right")

    def menu(self, text, values, value, action, hint=None):
        control = ctk.CTkOptionMenu(
            self.row(text, hint),
            values=values,
            width=170,
            height=30,
            font=theme.SMALL,
            dropdown_font=theme.SMALL,
            fg_color=theme.TRACK,
            button_color=theme.TRACK,
            button_hover_color=theme.HOVER,
            text_color=theme.TEXT,
            dropdown_fg_color=theme.CARD,
            dropdown_text_color=theme.TEXT,
            dropdown_hover_color=theme.HOVER,
            command=action,
        )
        control.set(value)
        control.pack(side="right")
        return control

    def switch(self, text, on, action, hint=None):
        control = ctk.CTkSwitch(
            self.row(text, hint),
            text="",
            width=42,
            progress_color=theme.ACCENT,
            fg_color=theme.HOVER,
            button_color=theme.TEXT if theme.BG < "#8" else "#ffffff",
            button_hover_color=theme.DIM,
            command=lambda: action(bool(control.get())),
        )
        if on:
            control.select()
        control.pack(side="right")

    def shortcut(self, text, which, hint=None):
        control = ctk.CTkButton(
            self.row(text, hint),
            width=170,
            height=30,
            fg_color=theme.TRACK,
            text=self.app.prefs[which + "_label"] or "Off",
            font=theme.SMALL,
            hover_color=theme.HOVER,
            text_color=theme.TEXT,
            command=lambda: self.record(which),
        )
        control.pack(side="right")
        self.keys[which] = control

    def swatches(self, text, key, can_match):
        """Coloured dots, with + for any other colour."""
        row, current = self.row(text), self.app.prefs[key]
        dots = [("Match", "")] if can_match else []
        dots += list(COLOURS.items())
        custom = current if current and current not in COLOURS.values() else None
        ctk.CTkButton(
            row,
            text="+",
            width=24,
            height=24,
            corner_radius=12,
            font=theme.FONT,
            fg_color=custom or theme.TRACK,
            hover_color=theme.HOVER,
            text_color=text_on(custom) if custom else theme.TEXT,
            border_width=2 if custom else 0,
            border_color=theme.TEXT,
            command=lambda: self.pick_colour(key),
        ).pack(side="right", padx=(3, 0))
        for name, colour in reversed(dots):
            ctk.CTkButton(
                row,
                text="" if colour else name,
                width=24,
                height=24,
                corner_radius=12,
                fg_color=colour or theme.TRACK,
                hover_color=colour or theme.HOVER,
                text_color=theme.TEXT,
                font=(theme.FAMILY, 11),
                border_width=2 if colour == current else 0,
                border_color=theme.TEXT,
                command=lambda c=colour: self.app.after(20, lambda: self.app.restyle(**{key: c})),
            ).pack(side="right", padx=(3, 0))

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
        installed = players_found()
        if installed is None:
            self.after(100, self.list_players)
            return
        names = ["Automatic", "YouTube Music", *(n for n in installed if n != "YouTube Music")]
        if self.player_name() not in names:
            names.append(self.player_name())
        self.player_menu.configure(values=[*names, "Choose a program…"])

    def pick_player(self, name):
        path = (players_found() or {}).get(name, "")
        if name == "Choose a program…":
            path = filedialog.askopenfilename(
                parent=self,
                title="Choose a music app",
                filetypes=[("Programs and shortcuts", "*.exe *.lnk")],
            )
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
        self.keys[which].configure(
            text="Press keys, or Esc for off",
            fg_color=theme.ACCENT,
            text_color=text_on(theme.ACCENT),
        )
        self.focus_set()

    def stop_recording(self):
        which, self.recording = self.recording, None
        if which:
            self.keys[which].configure(
                text=self.app.prefs[which + "_label"] or "Off",
                fg_color=theme.TRACK,
                text_color=theme.TEXT,
            )

    def key_pressed(self, event):
        """Keep the next key combination as the shortcut that is being set."""
        if not self.recording or event.keysym.split("_")[0] in (
            "Control",
            "Alt",
            "Shift",
            "Win",
            "Super",
            "Meta",
        ):
            return
        held = [
            (key, name)
            for key, name in ((0x11, "Ctrl"), (0x12, "Alt"), (0x10, "Shift"))
            if key_down(key)
        ]
        alone = 0x70 <= event.keycode <= 0x87 or event.keycode in (0x13, 0x91)  # F keys, Pause
        prefs, which = self.app.prefs, self.recording
        if event.keysym == "Escape":
            prefs[which], prefs[which + "_label"] = [], ""
        elif alone or any(key != 0x10 for key, _ in held):
            name = {"Prior": "Page Up", "Next": "Page Down"}.get(
                event.keysym, event.keysym.replace("_", " ")
            )
            keys = [key for key, _ in held] + [event.keycode]
            if any(prefs[other] == keys for other in self.keys if other != which):
                self.keys[which].configure(text="Already in use")
                return "break"
            prefs[which] = keys
            prefs[which + "_label"] = " + ".join(
                [n for _, n in held]
                + [
                    chr(event.keycode)
                    if 0x30 <= event.keycode <= 0x5A
                    else name[:1].upper() + name[1:]
                ]
            )
        else:  # a plain letter would set it off while typing
            self.keys[which].configure(text="Add Ctrl or Alt")
            return "break"
        self.app.shortcuts.keys_held[which] = float(
            "inf"
        )  # nothing happens until it's pressed again
        self.stop_recording()
        self.app.save()
        return "break"

    def bring_in(self):
        path = filedialog.askopenfilename(
            parent=self,
            title=f"Choose a {NAME} settings file",
            filetypes=[(NAME + " settings", "*.json")],
        )
        saved = bring_in(path) if path else None
        if saved:
            self.app.use(saved)

    def open_folder(self):
        self.app.save()
        # the real place: Python from the Microsoft Store quietly keeps its files elsewhere
        os.startfile(os.path.dirname(os.path.realpath(SETTINGS)))
