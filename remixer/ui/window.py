"""The main window."""

import json
import os
import re

import customtkinter as ctk
import win32api

from .. import NAME, REPO, theme
from ..alphatrack.device import AlphaTrack
from ..alphatrack.surface import Surface
from ..audio.programs import REAL_NAMES
from ..desktop import paint_title_bar
from ..icons import use_icon
from ..music.media import Media
from ..shortcuts import Shortcuts
from ..storage import DEFAULTS, load_settings, write_settings
from ..theme import FADERS, LAYOUTS, THEMES, apply_theme, pick_fonts
from ..updates import Updates
from .app_channels import AppChannels
from .device_channels import DeviceChannels
from .fader import Fader
from .media_panel import MediaPanel
from .menu import popup
from .output_menu import OutputMenu
from .settings_window import Settings
from .tray import Tray
from .update_notice import UpdateNotice


class Mixer(ctk.CTk):
    """The window, and what its parts share: the settings, the player and the surface.

    `devices` holds Master and the mic, `channels` the apps and `panel` the music. They all find
    each other through this class."""

    _deactivate_windows_window_header_manipulation = True  # see Settings
    SIZES = {
        "Landscape": ("geometry", "1000x460", (720, 300)),
        "Portrait": ("geometry_portrait", "480x720", (410, 340)),
    }

    def __init__(self):
        saved = load_settings()
        self.read(saved)
        apply_theme(self.prefs)
        super().__init__(fg_color=theme.BG)
        pick_fonts()
        self.title(NAME)
        use_icon(self)
        self.settings, self.notice = None, None  # the other windows, once they have been opened
        self.updates, self.asked = Updates(), False
        self.player, self.tray = Media(), Tray()
        self.save_waiting, self.zoomed = None, False
        self.devices, self.channels = DeviceChannels(self), AppChannels(self)
        self.panel, self.outputs = MediaPanel(self), OutputMenu(self)
        self.shortcuts = Shortcuts(self)
        self.attributes("-topmost", self.on_top)
        self.fit_window()
        self.build()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        self.animate()
        self.watch_mic()
        self.surface = Surface(self)
        self.tray.switch(self.prefs["tray"])
        self.after(300, lambda: paint_title_bar(self))
        if saved.get("zoomed"):
            self.after(500, lambda: self.state("zoomed"))
        if self.prefs["updates"] and REPO:
            self.after(2000, self.check_updates)  # once everything else is on screen

    def read(self, saved):
        """Take everything from a settings file."""
        self.prefs = {**json.loads(json.dumps(DEFAULTS)), **saved.get("prefs", {})}
        if "alphatrack" not in saved.get("prefs", {}):  # on only where it was already set up
            device = AlphaTrack().device()
            self.prefs["alphatrack"] = bool(device and device["service"].lower() == "winusb")
        for key, allowed in (("layout", LAYOUTS), ("fader", FADERS), ("theme", THEMES)):
            if self.prefs[key] not in allowed:
                self.prefs[key] = DEFAULTS[key]
        self.sizes = {layout: saved.get(key, size) for layout, (key, size, _) in self.SIZES.items()}
        Fader.meters_on, Fader.style = saved.get("meters", True), self.prefs["fader"]
        self.on_top = bool(saved.get("pin"))

    def fit_window(self):
        """Use the size saved for this layout, unless that monitor is gone."""
        self.minsize(*self.SIZES[self.prefs["layout"]][2])
        size = self.sizes[self.prefs["layout"]]
        place = re.fullmatch(r"(\d+x\d+)\+(-?\d+)\+(-?\d+)", size)
        if place:
            try:  # 0 = no monitor there
                spot = (int(place[2]) + 100, int(place[3]) + 20)
                if not win32api.MonitorFromPoint(spot, 0):
                    size = place[1] + "+80+80"
            except Exception:
                pass
        self.geometry(size)

    def build(self):
        """Create everything in the window for the current theme and layout."""
        for part in self.winfo_children():
            if part not in (self.settings, self.notice):
                part.destroy()
        self.configure(fg_color=theme.BG)
        self.follow_player()
        upright = self.prefs["layout"] == "Landscape"
        self.panel.build(upright)
        self.devices.build(upright)
        self.channels.build(upright)
        for area in (self.channels.list, self.channels.list._parent_canvas, *self.panel.parts):
            area.bind("<Button-3>", self.main_menu)

    def line_up(self):
        """Show the scrollbar only while some apps don't fit, and keep Master and the mic
        the same size as the apps with or without it."""
        area = self.channels.list
        canvas, bar = area._parent_canvas, area._scrollbar
        if not canvas.winfo_exists():  # the window is being rebuilt
            return
        upright = area._orientation == "horizontal"
        room = canvas.winfo_width() if upright else canvas.winfo_height()
        if room <= 1:  # not on screen yet
            return
        needed = area.winfo_reqwidth() if upright else area.winfo_reqheight()
        crowded = needed > room and bool(area.pack_slaves())
        if crowded != bool(bar.winfo_manager()):
            if crowded:
                bar.grid()
            else:
                bar.grid_remove()
                (canvas.xview_moveto if upright else canvas.yview_moveto)(0)
            self.update_idletasks()  # the channels get their new size now, not one step later
        if not upright:  # without the bar, end level with the music panel
            area.pack(padx=(8, 4 if crowded else 8))
        # measured in real pixels, so it also holds when Windows scaling is above 100%
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        lip = int(6 * scale) - int(4 * scale)  # the tray's edge, less an app's gap
        if upright:
            start, size, whole = canvas.winfo_rooty(), canvas.winfo_height(), self.winfo_height()
            start -= self.winfo_rooty()
        else:
            start, size, whole = canvas.winfo_rootx(), canvas.winfo_width(), self.winfo_width()
            start -= self.winfo_rootx()
        gaps = (max(start - lip, 0), max(whole - start - size - lip, 0))
        self.devices.dock.pack_configure(**{"pady" if upright else "padx": gaps})

    def open_sound_settings(self):
        os.startfile("ms-settings:sound")

    def open_settings(self):
        if self.settings and self.settings.winfo_exists():
            self.settings.deiconify()
            self.settings.lift()
            self.settings.focus_force()
        else:
            self.settings = Settings(self)

    def check_updates(self, asked=False):
        self.asked = self.asked or asked
        if not self.updates.busy:
            self.updates.check()
            self.follow_updates()

    def install_update(self):
        if not self.updates.busy:
            self.updates.download()
            self.follow_updates()

    def follow_updates(self):
        """Show how the check or the download is going, until it is done."""
        updates = self.updates
        busy = updates.busy  # read first: it can finish at any moment, and that has to be shown
        if self.settings and self.settings.winfo_exists():
            self.settings.show_updates()
        noticed = bool(self.notice and self.notice.winfo_exists())
        if noticed and updates.version:
            self.notice.show()
        if busy:
            self.after(200, self.follow_updates)
        elif updates.setup:
            self.leave()  # main() starts the installer once the window is gone
        elif updates.version and not noticed:
            if self.asked or self.state() in ("normal", "zoomed"):
                self.asked = False
                self.notice = UpdateNotice(self)
            else:  # hidden or minimised: tell them when it's back
                self.after(1000, self.follow_updates)
        else:
            self.asked = False
            if noticed:
                self.notice.lift()

    def rebuild(self, colours=False):
        self.build()
        self.update_all()
        if colours:
            if self.settings and self.settings.winfo_exists():
                self.settings.build()
            if self.notice and self.notice.winfo_exists():
                self.notice.build()
            self.after(300, lambda: paint_title_bar(self))

    def restyle(self, **changes):
        """Change the theme or a colour."""
        self.prefs.update(changes)
        apply_theme(self.prefs)
        self.rebuild(colours=True)
        self.save()

    def set_fader_style(self, style):
        self.prefs["fader"] = Fader.style = style
        for strip in self.strips():
            strip.fader.redraw()
        self.save()

    def set_layout(self, layout):
        if layout == self.prefs["layout"]:
            return
        self.save()  # remembers this layout's size
        self.state("normal")
        self.prefs["layout"] = layout
        if "+" not in self.sizes[layout]:  # first time: open where the window is now
            self.sizes[layout] += "+" + self.geometry().split("+", 1)[1]
        self.fit_window()
        self.rebuild()
        self.update_idletasks()
        self.save()

    def show_mic(self, on):
        self.prefs["mic"] = on
        self.rebuild()
        self.save()

    def use_alphatrack(self, on):
        """Off lets go of the controller and leaves it dark."""
        self.surface.switch(on)
        self.set_pref("alphatrack", on)

    def use_tray(self, on):
        self.tray.switch(on)
        self.set_pref("tray", on)

    def set_pref(self, key, value):
        """A setting that needs no redrawing."""
        self.prefs[key] = value
        self.follow_player()
        self.save()

    def follow_player(self):
        """Tell the player which music app you chose, and whether browser tabs count."""
        self.player.preferred = "" if self.prefs["player"] == "Automatic" else self.prefs["player"]
        self.player.tabs = self.prefs["tabs"]

    def use(self, saved):
        """Switch to an imported settings file."""
        self.read(saved)
        self.channels.memory.restart()
        self.state("normal")
        self.attributes("-topmost", self.on_top)
        apply_theme(self.prefs)
        self.fit_window()
        self.rebuild(colours=True)
        self.surface.switch(self.prefs["alphatrack"])
        self.tray.switch(self.prefs["tray"])
        self.save()

    def watch_mic(self):
        """Check the shortcuts and the tray icon, and keep the big mic button up to date."""
        self.shortcuts.check()
        while self.tray.heard:
            word = self.tray.heard.popleft()
            if word == "quit":
                self.leave()
                return
            {
                "show": self.come_back,
                "mic": self.devices.toggle_mic,
                "settings": self.settings_from_tray,
            }[word]()
        state = self.devices.mic_state()
        self.panel.show_mic(state)
        self.tray.mic = {"none": "", "muted": "Unmute microphone", "live": "Mute microphone"}[state]
        self.after(50, self.watch_mic)

    def strips(self):
        """Every channel that is on show."""
        yield self.devices.master_strip
        if self.prefs["mic"]:
            yield self.devices.mic_strip
        for name, strip in self.channels.rows.items():
            if name not in self.prefs["hidden"]:
                yield strip

    def toggle_meters(self):
        Fader.meters_on = not Fader.meters_on
        for strip in self.strips():
            strip.fader.shown = 0
            strip.fader.redraw()
        self.save()

    def toggle_on_top(self):
        self.on_top = not self.on_top
        self.attributes("-topmost", self.on_top)
        if self.settings and self.settings.winfo_exists():
            self.settings.attributes("-topmost", self.on_top)
        if self.notice and self.notice.winfo_exists():
            self.notice.attributes("-topmost", self.on_top)
        self.save()

    def save(self):
        if self.state() == "normal":  # a maximised size isn't worth keeping
            self.sizes[self.prefs["layout"]] = self.geometry()
        if self.state() in ("normal", "zoomed"):
            self.zoomed = self.state() == "zoomed"
        write_settings(
            {
                **{self.SIZES[layout][0]: size for layout, size in self.sizes.items()},
                "pin": self.on_top,
                "meters": Fader.meters_on,
                "zoomed": self.zoomed,
                "prefs": self.prefs,
            }
        )

    def save_soon(self):
        """Save once a fader has stopped moving, not at every step."""
        if self.save_waiting:
            self.after_cancel(self.save_waiting)
        self.save_waiting = self.after(2000, self.save)

    def close(self):
        """The X: hide to the tray if that is switched on, otherwise quit."""
        if not (self.prefs["tray"] and self.tray.ready):  # never hide without a way back
            self.leave()
            return
        self.save()
        if self.settings and self.settings.winfo_exists():
            self.focus_set()  # not left on a window that is going away
            self.settings.destroy()
        self.withdraw()

    def come_back(self):
        if self.state() in ("withdrawn", "iconic"):
            self.state("zoomed" if self.zoomed else "normal")
            self.update_all()
            self.after(100, lambda: paint_title_bar(self))
        self.lift()
        self.focus_force()

    def settings_from_tray(self):
        self.come_back()
        self.open_settings()

    def leave(self):
        self.surface.close()
        self.tray.switch(False)
        self.devices.mic_meter.follow(None, False)
        self.save()
        self.destroy()

    def main_menu(self, event):
        """Both settings, Meters, On top and any hidden apps."""
        entries = [
            (f"     {NAME} settings", self.open_settings),
            ("     Windows sound settings", self.open_sound_settings),
            ("     Reset app outputs", self.outputs.reset_outputs),
            (None, None),
        ]
        entries += [
            (("●  " if on else "     ") + label, action)
            for label, on, action in (
                ("Meters", Fader.meters_on, self.toggle_meters),
                ("On top", self.on_top, self.toggle_on_top),
            )
        ]
        solo = self.surface.solo
        if solo:
            label = self.prefs["names"].get(solo) or REAL_NAMES.get(solo, solo)
            entries.append((f"●  Solo: {label}", self.surface.end_solo))
        if self.prefs["hidden"]:
            entries.append((None, None))
        entries += [
            (
                "     Show " + (self.prefs["names"].get(n) or REAL_NAMES.get(n, n)),
                lambda n=n: self.channels.set_hidden(n, False),
            )
            for n in self.prefs["hidden"]
        ]
        if self.prefs["tray"]:  # the X only hides it
            entries += [(None, None), ("     Quit " + NAME, self.leave)]
        popup(self, entries, event)

    def animate(self):
        if not Fader.meters_on or self.state() in ("iconic", "withdrawn"):  # nothing to draw
            self.after(250, self.animate)
            return
        for strip in self.strips():
            strip.animate()
        self.after(50, self.animate)

    def refresh(self):
        self.update_all()
        self.after(2000 if self.state() in ("iconic", "withdrawn") else 1000, self.refresh)

    def update_all(self):
        """Read every volume, app and song from Windows."""
        try:
            self.devices.update_mic()
            self.channels.update(self.devices.update_master())
        except Exception as error:
            print("Audio refresh failed:", error)
        self.after_idle(self.line_up)  # once any new or closed app has been laid out
        self.panel.show_media()
