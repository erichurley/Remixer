"""Remembering the volume of each app."""

import time


class VolumeMemory:
    """Remembers each app's volume, and puts it back when the app returns with another one.

    prefs["volumes"] holds, for each app, the level on every output device and the last one set.
    An app can be on another output than the Windows default, or even on two at once.
    Apps go by their program name, so moving or reinstalling one makes no difference."""

    SETTLE = 5  # seconds in which an app that sets its own volume on opening is put back, once
    HOLD = 10  # seconds a change made outside Remixer has to last before it is remembered

    def __init__(self, app):
        self.app = app
        self.restart()

    def restart(self):
        """Treat the apps that are open now as if Remixer had just started."""
        self.places, self.seen, self.changing, self.starting = {}, {}, {}, True

    def note(self, name, level, device=None):
        """Remember a level, on one output or on all those the app is using."""
        self.changing.pop(name, None)
        places = self.places.get(name)
        if not places:
            return
        saved, level = self.app.prefs["volumes"].setdefault(name, {}), round(level, 3)
        new = dict.fromkeys([device] if device else places, level)
        if device in (None, places[0]):
            new["last"] = level
        if any(saved.get(key) != level for key in new):
            saved.update(new)
            self.app.save_soon()

    def wanted(self, name, level, device):
        """The level an app should return to, or None to leave it where Windows has it."""
        saved = self.app.prefs["volumes"].get(name, {})
        if level > 0.995:  # full volume is what Windows gives an app it doesn't know
            return saved.get(device, saved.get("last"))
        # anything else was chosen by someone, perhaps while Remixer was closed
        return None if self.starting else saved.get(device)

    def check(self, apps):
        """Look at every app's volume, once per refresh."""
        now, seen = time.monotonic(), {}
        self.places = {name: app.devices for name, app in apps.items()}
        for name, app in apps.items():
            for volume, key, device in zip(app.volumes, app.keys, app.devices):
                try:
                    seen[key] = self.look(name, volume, self.seen.get(key), now, device)
                except Exception:
                    pass  # the app closed while we were reading it
        self.seen, self.starting = seen, False
        for name, (level, since, device) in list(self.changing.items()):
            if name not in apps:
                del self.changing[name]
            elif now - since >= self.HOLD:
                self.note(name, level, device)

    def look(self, name, volume, before, now, device):
        """Returns the level, and until when the app is still settling in."""
        level = volume.GetMasterVolume()
        if before is None:
            if name in self.changing:
                return level, 0
            goal = self.wanted(name, level, device)
            if goal is None or not self.app.prefs["remember"]:
                self.note(name, level, device)
                return level, 0
            if abs(goal - level) > 0.005:
                volume.SetMasterVolume(goal, None)
            self.note(name, goal, device)
            return goal, 0 if self.starting else now + self.SETTLE
        old, settling = before
        if abs(level - old) <= 0.005:
            return old, settling
        goal = self.app.prefs["volumes"].get(name, {}).get(device)
        if goal is not None and abs(level - goal) <= 0.005:  # set here, or back to normal
            self.changing.pop(name, None)
        elif goal is not None and now < settling and self.app.prefs["remember"]:
            volume.SetMasterVolume(goal, None)
            return goal, 0
        else:
            self.changing[name] = level, now, device
        return level, settling
