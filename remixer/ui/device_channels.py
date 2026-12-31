"""The Master and microphone channels."""

import customtkinter as ctk
from pycaw.constants import DEVICE_STATE, EDataFlow, ERole
from pycaw.pycaw import AudioUtilities

from .. import theme
from ..audio.mic_meter import MicMeter
from ..audio.outputs import device_controls, short_device
from ..theme import mix
from .fader import Fader
from .menu import popup
from .strip import Strip
from .widgets import ask_name


class DeviceChannels:
    """Master and the microphone, with the menus to switch and rename their devices."""

    def __init__(self, app):
        self.app = app
        self.speakers, self.mic, self.mic_meter = None, None, MicMeter()

    def build(self, upright):
        """Master and the mic share a tray of their own: they stay put while the apps scroll."""
        self.dock = ctk.CTkFrame(
            self.app, fg_color=mix(theme.HOVER, theme.BG, 0.6), corner_radius=14
        )
        self.master_strip = Strip(
            self.dock,
            "Master",
            None,
            theme.MASTER,
            lambda v: self.speakers and self.speakers.SetMasterVolumeLevelScalar(v, None),
            lambda m: self.speakers and self.speakers.SetMute(m, None),
            glyph="\ue7f6",
            upright=upright,
        )
        self.mic_strip = Strip(
            self.dock,
            "Microphone",
            None,
            theme.RED,
            lambda v: self.mic and self.mic.SetMasterVolumeLevelScalar(v, None),
            lambda m: self.mic and self.mic.SetMute(m, None),
            glyph="\ue720",
            upright=upright,
        )
        self.mic_strip.show_live()
        self.mic_strip.scale_meter = False  # a recording already includes the mic volume
        fixed = [self.master_strip] + [self.mic_strip] * self.app.prefs["mic"]
        if upright:
            self.dock.pack(side="left", fill="y", padx=(12, 4), pady=4)
            for strip in fixed:
                strip.pack(
                    side="left",
                    fill="y",
                    pady=6,
                    padx=(6 if strip is fixed[0] else 2, 6 if strip is fixed[-1] else 2),
                )
        else:
            self.dock.pack(fill="x", padx=6, pady=(8, 2))
            for strip in fixed:
                strip.pack(fill="x", padx=6, pady=(6 if strip is fixed[0] else 0, 6))
        for strip, flow in (
            (self.master_strip, EDataFlow.eRender),
            (self.mic_strip, EDataFlow.eCapture),
        ):
            strip.icon_label.configure(cursor="hand2")
            strip.icon_label.bind("<Button-1>", lambda e, f=flow: self.device_menu(f, e))
            strip.subtitle.bind(
                "<Double-Button-1>", lambda e, s=strip: s.device and self.rename_device(*s.device)
            )
            for part in (
                strip,
                strip.icon_label,
                strip.title_label,
                strip.subtitle,
                strip.percent,
                strip.fader,
            ):
                part.bind("<Button-3>", lambda e, s=strip: self.current_device_menu(s, e))
            strip.set_width(self.app.prefs["width"])
            self.app.channels.bind_grip(strip)

    def update_mic(self):
        """Read the microphone from Windows. There may be none."""
        try:
            if not self.app.prefs["mic"]:
                raise LookupError("microphone channel is off")
            device = AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone())
            self.mic, meter = device_controls(device)
            self.mic_strip.device = device.id, str(device.FriendlyName)
            self.mic_strip.set_subtitle(self.device_note(*self.mic_strip.device))
            self.mic_meter.follow(device.id, Fader.meters_on)
            self.mic_strip.meters = [self.mic_meter if MicMeter.available else meter]
            self.mic_strip.connected = True
            self.mic_strip.show(self.mic.GetMasterVolumeLevelScalar(), self.mic.GetMute())
        except Exception:
            self.mic, self.mic_strip.meters, self.mic_strip.device = None, [], None
            self.mic_meter.follow(None, False)
            self.mic_strip.connected = False
            self.mic_strip.show(0, False)
            self.mic_strip.set_subtitle("(No device)")

    def update_master(self):
        """Read the usual output from Windows, and return its id."""
        device = AudioUtilities.GetSpeakers()
        self.speakers, meter = device_controls(device)
        self.master_strip.device = device.id, str(device.FriendlyName)
        self.master_strip.set_subtitle(self.device_note(*self.master_strip.device))
        self.master_strip.meters = [meter]
        self.master_strip.show(self.speakers.GetMasterVolumeLevelScalar(), self.speakers.GetMute())
        return device.id

    def mic_state(self):
        """In a word: "none", "muted" or "live"."""
        return "none" if not self.mic else "muted" if self.mic_strip.muted else "live"

    def toggle_mic(self):
        if self.mic:
            self.mic_strip.toggle()

    def device_menu(self, flow, event):
        current = (
            AudioUtilities.GetSpeakers()
            if flow == EDataFlow.eRender
            else AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone())
        ).id
        found = [
            (d.id, str(d.FriendlyName))
            for d in AudioUtilities.GetAllDevices(flow.value, DEVICE_STATE.ACTIVE.value)
        ]
        entries = [
            (
                ("●  " if place == current else "     ") + self.device_label(place, name),
                lambda i=place: self.switch(i),
            )
            for place, name in found
        ]
        popup(
            self.app,
            entries
            + [
                (None, None),
                (
                    "     Rename",
                    [
                        (self.device_label(*device), lambda d=device: self.rename_device(*d))
                        for device in found
                    ],
                ),
            ],
            event,
        )

    def current_device_menu(self, strip, event):
        """A right-click on Master or the mic."""
        if not strip.device:  # no microphone
            return
        entries = [("Rename this device", lambda d=strip.device: self.rename_device(*d))]
        if strip.device[0] in self.app.prefs["device_names"]:
            entries.append(
                ("Use its Windows name", lambda i=strip.device[0]: self.name_device(i, ""))
            )
        popup(self.app, entries, event)

    def device_label(self, device_id, name):
        """Your name for a device, or else the one Windows has."""
        return self.app.prefs["device_names"].get(device_id) or name

    def device_note(self, device_id, name):
        """The line under a channel's name: exactly what you typed, or '(SDAC)'."""
        return self.device_label(device_id, name and f"({short_device(name)})")

    def rename_device(self, device_id, name):
        text = ask_name(name)
        if text is not None:
            self.name_device(device_id, text)

    def name_device(self, device_id, text):
        """Only Remixer uses this name; Windows and other apps keep their own."""
        if text:
            self.app.prefs["device_names"][device_id] = text
        else:
            self.app.prefs["device_names"].pop(device_id, None)
        self.app.save()
        self.app.update_all()

    def switch(self, device_id):
        try:
            AudioUtilities.SetDefaultDevice(
                device_id, roles=[ERole.eConsole, ERole.eMultimedia, ERole.eCommunications]
            )
        except Exception as error:
            print("Could not switch device:", error)
