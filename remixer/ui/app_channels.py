"""The channels of the apps."""

import os
import re
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image

from .. import theme
from ..audio.outputs import output_name
from ..audio.programs import REAL_NAMES
from ..audio.sessions import app_sessions
from ..audio.volume_memory import VolumeMemory
from ..icons import exe_icon
from ..music.youtube_music import youtube_music_icon
from ..paths import ICON_DIR
from .menu import popup
from .strip import Strip
from .widgets import ask_name


class AppChannels:
    """A channel for each app: its sound, name, icon, place and width."""

    def __init__(self, app):
        self.app = app
        self.rows, self.apps = {}, {}
        self.memory, self.resize_waiting = VolumeMemory(app), False

    def build(self, upright):
        """The part of the window that scrolls. The apps come in at the next update."""
        self.rows = {}
        self.list = ctk.CTkScrollableFrame(
            self.app,
            fg_color=theme.BG,
            orientation="horizontal" if upright else "vertical",
            corner_radius=0,
            scrollbar_button_color=theme.HOVER,
            scrollbar_button_hover_color=theme.DIM,
        )
        if upright:
            self.list.pack(side="left", fill="both", expand=True, padx=(4, 4), pady=6)
        else:
            self.list.pack(fill="both", expand=True, padx=(8, 4), pady=(4, 0))
        self.list._scrollbar.grid_remove()  # until there is something to scroll
        for area in (self.list, self.list._parent_canvas):
            area.bind("<Configure>", lambda e: self.app.line_up(), add=True)

    def update(self, default):
        """Read every app from Windows, and add or remove channels to match. `default` is the id
        of the usual output."""
        self.apps = app_sessions(default, {n: app.device for n, app in self.apps.items()})
        self.memory.check(self.apps)  # before the faders are drawn
        for name in list(self.rows):
            if name not in self.apps:
                self.rows.pop(name).destroy()
        for name, app in self.apps.items():
            if name not in self.rows:
                strip = Strip(
                    self.list,
                    name,
                    app.path,
                    theme.ACCENT,
                    lambda v, n=name: self.set_app(n, "SetMasterVolume", v),
                    lambda m, n=name: self.set_app(n, "SetMute", m),
                    upright=self.app.prefs["layout"] == "Landscape",
                )
                self.rows[name] = strip
                self.dress(name, strip)
                self.arrange()
            strip = self.rows[name]
            strip.meters = app.meters
            strip.show(app.volumes[0].GetMasterVolume(), app.volumes[0].GetMute())
            strip.set_output(
                ""
                if app.device == default
                else self.app.devices.device_note(app.device, output_name(app.device))
            )

    def set_app(self, name, method, value):
        if method == "SetMasterVolume":
            self.memory.note(name, value)
        for volume in self.apps[name].volumes if name in self.apps else ():
            try:
                getattr(volume, method)(value, None)
            except Exception:
                pass

    def show_music_icon(self):
        strip = self.rows.get("YouTube Music")
        if not strip or strip.has_icon or "YouTube Music" in self.app.prefs["icons"]:
            return
        picture = youtube_music_icon()
        if picture:
            strip.has_icon = True
            strip.icon_label.configure(
                image=ctk.CTkImage(picture, picture, size=(24, 24)), text="", fg_color="transparent"
            )

    def app_menu(self, name, event):
        solo = self.app.surface.solo == name
        entries = [
            (("●  " if solo else "     ") + "Solo", lambda: self.app.surface.toggle_solo(name))
        ]
        if name in self.apps and self.apps[name].pids:
            entries.append(("     Output", self.app.outputs.output_entries(name)))
        popup(
            self.app,
            entries
            + [
                (None, None),
                ("     Rename", lambda: self.rename(name)),
                ("     Change icon", lambda: self.pick_icon(name)),
                ("     Reset icon", lambda: self.change("icons", name, None)),
                ("     Hide", lambda: self.set_hidden(name, True)),
            ],
            event,
        )

    def dress(self, name, strip):
        """Apply saved choices to a new channel and hook up its mouse actions."""
        strip.label = self.app.prefs["names"].get(name) or REAL_NAMES.get(name, name)
        try:
            picture = Image.open(os.path.join(ICON_DIR, self.app.prefs["icons"][name])).convert(
                "RGBA"
            )
            strip.icon_label.configure(
                image=ctk.CTkImage(picture, picture, size=(24, 24)), text="", fg_color="transparent"
            )
        except Exception:
            if name == "YouTube Music":  # a music note until you pick an icon
                strip.icon_label.configure(text="\uec4f", font=("Segoe MDL2 Assets", 20))
        strip.set_width(self.app.prefs["width"])
        self.bind_grip(strip)
        for part in (
            strip,
            strip.icon_label,
            strip.title_label,
            strip.subtitle,
            strip.percent,
            strip.fader,
        ):
            part.bind("<Button-3>", lambda e: self.app_menu(name, e))
        for part in (strip, strip.icon_label, strip.title_label):
            part.bind("<B1-Motion>", lambda e: self.drag(name, e))
            part.bind("<ButtonRelease-1>", lambda e: self.app.save())
        strip.title_label.bind("<Double-Button-1>", lambda e: self.rename(name))
        strip.icon_label.bind("<Double-Button-1>", lambda e: self.pick_icon(name))
        if name not in self.app.prefs["order"]:
            self.app.prefs["order"].append(name)

    def change(self, kind, name, value):
        """Save a new name or icon; the channel is rebuilt on the next refresh."""
        if value:
            self.app.prefs[kind][name] = value
        else:
            self.app.prefs[kind].pop(name, None)
        self.app.save()
        if name in self.rows:
            self.rows.pop(name).destroy()

    def rename(self, name):
        text = ask_name(name)
        if text is not None:
            self.change("names", name, text)

    def pick_icon(self, name):
        path = filedialog.askopenfilename(
            title="Choose an icon", filetypes=[("Images and programs", "*.png *.ico *.jpg *.exe")]
        )
        if not path:
            return
        try:  # keep our own copy, so moving the original doesn't matter
            found = exe_icon(path) if path.lower().endswith(".exe") else None
            picture = found._light_image if found else Image.open(path).convert("RGBA")
            picture.thumbnail((64, 64))
            os.makedirs(ICON_DIR, exist_ok=True)
            copy = re.sub(r"\W", "_", name) + ".png"
            picture.save(os.path.join(ICON_DIR, copy))
            self.change("icons", name, copy)
        except Exception as error:
            print("Could not use that icon:", error)

    def arrange(self):
        for strip in self.rows.values():
            strip.pack_forget()
        for name in self.app.prefs["order"]:
            if name in self.rows and name not in self.app.prefs["hidden"]:
                self.rows[name].pack(
                    **(
                        {"side": "left", "fill": "y", "padx": 4, "pady": 4}
                        if self.rows[name].upright
                        else {"fill": "x", "padx": 4, "pady": 3}
                    )
                )

    def drag(self, name, event):
        order = self.app.prefs["order"]
        shown = [n for n in order if n in self.rows and n not in self.app.prefs["hidden"]]
        others = [n for n in shown if n != name]
        if self.rows[name].upright:
            place = sum(
                event.x_root > self.rows[n].winfo_rootx() + self.rows[n].winfo_width() / 2
                for n in others
            )
        else:
            place = sum(
                event.y_root > self.rows[n].winfo_rooty() + self.rows[n].winfo_height() / 2
                for n in others
            )
        others.insert(place, name)
        if others != shown:
            moved = iter(others)
            self.app.prefs["order"] = [next(moved) if n in shown else n for n in order]
            self.arrange()

    def set_hidden(self, name, hide):
        hidden = self.app.prefs["hidden"]
        if hide:
            hidden.append(name)
        elif name in hidden:
            hidden.remove(name)
            if name in self.rows:  # catch up with any changes made while it was hidden
                self.rows[name].set_width(self.app.prefs["width"])
                self.rows[name].fader.redraw()
        self.arrange()
        self.app.save()

    def bind_grip(self, strip):
        def start(event):
            self.grab = (event.x_root, self.app.prefs["width"])

        def apply():
            self.resize_waiting = False
            for other in self.app.strips():
                other.configure(width=self.app.prefs["width"])

        def resize(event):
            scale = self.app.winfo_fpixels("1i") / 96
            width = int(self.grab[1] + (event.x_root - self.grab[0]) / scale)
            width = min(max(width, 88), 200)
            if width != self.app.prefs["width"]:
                self.app.prefs["width"] = width
                if not self.resize_waiting:
                    self.resize_waiting = True
                    self.app.after(33, apply)

        def finish(event):
            for other in self.app.strips():
                other.set_width(self.app.prefs["width"])
            self.app.save()

        strip.grip.bind("<Button-1>", start)
        strip.grip.bind("<B1-Motion>", resize)
        strip.grip.bind("<ButtonRelease-1>", finish)
