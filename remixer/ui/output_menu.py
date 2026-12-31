"""Choosing the output of an app."""

import os
from tkinter import messagebox

from .. import NAME
from ..audio.outputs import AppOutputs, outputs


class OutputMenu:
    """The Output menu of an app, and what its choices do."""

    def __init__(self, app):
        self.app = app
        self.policy = AppOutputs()

    def output_entries(self, name):
        """Where an app can play. The dot is on the choice that Windows has for it."""
        try:
            chosen, found = self.policy.get(min(self.app.channels.apps[name].pids)), outputs()
        except Exception as error:
            print("Could not read the app's output:", error)
            return [("     Choose in Windows settings", self.open_app_volume)]
        entries = [
            ("Windows default", ""),
            (None, None),
            *(
                (self.app.devices.device_label(place, label), place)
                for place, label in found.items()
            ),
        ]
        if chosen and chosen not in found:
            entries.append(("Not plugged in", chosen))
        return [
            (
                label and ("●  " if place == chosen else "     ") + label,
                lambda p=place: self.send_to(name, p),
            )
            for label, place in entries
        ] + [(None, None), ("     Reset all apps", self.reset_outputs)]

    def send_to(self, name, place):
        """Move an app to another output. Some only follow after they are restarted."""
        app, strip = self.app.channels.apps.get(name), self.app.channels.rows.get(name)
        if not app or not strip:
            return
        muted = [name] if strip.muted else []
        try:
            self.policy.set(app.pids, place)
        except Exception as error:
            print("Could not change the app's output:", error)
            if messagebox.askyesno(
                NAME,
                f"Windows didn't let {NAME} move {strip.label}.\n\n"
                "Choose its output in Windows settings instead?",
                parent=self.app,
            ):
                self.open_app_volume()
            return

        self.app.after(600, lambda: self.arrived(muted))

    def arrived(self, muted):
        """Show apps on their new output. They can lose their mute on the way."""
        self.app.update_all()
        for name in muted:
            if name in self.app.channels.rows:
                self.app.channels.set_app(name, "SetMute", True)
                self.app.channels.rows[name].show(self.app.channels.rows[name].fader.level, True)

    def reset_outputs(self):
        """Put every app back on the Windows default, also hidden and closed ones."""
        if not messagebox.askokcancel(
            NAME,
            "Put every app back on the Windows default output?\n\n"
            "This includes apps that are closed, and any microphone "
            "you chose for an app in Windows settings.",
            parent=self.app,
        ):
            return
        muted = [name for name, strip in self.app.channels.rows.items() if strip.muted]
        for app in (
            self.app.channels.apps.values()
        ):  # one by one first, so that open apps move straight away
            try:
                if app.pids:
                    self.policy.set(app.pids, "")
            except Exception as error:
                print("Could not reset an app's output:", error)
        try:
            self.policy.clear()
        except Exception as error:
            print("Could not reset every output:", error)
            if messagebox.askyesno(
                NAME,
                "Windows didn't let Remixer reset every app.\n\n"
                "Open the Windows page for app outputs instead?",
                parent=self.app,
            ):
                self.open_app_volume()
        self.app.after(600, lambda: self.arrived(muted))

    def open_app_volume(self):
        os.startfile("ms-settings:apps-volume")
