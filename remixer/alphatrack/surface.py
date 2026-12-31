"""What the AlphaTrack's controls and screen do in Remixer."""

import re
import time
import unicodedata

from ..audio.programs import BROWSER_APPS
from .device import AlphaTrack
from .link import SCREEN


def screen_text(text):
    """Only what the AlphaTrack's screen can show: accents go, other alphabets vanish."""
    text = text.translate(
        {
            0x2019: "'",
            0x2018: "'",
            0x201C: '"',
            0x201D: '"',
            0x2013: "-",
            0x2014: "-",
            0x2026: "...",
        }
    )
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = " ".join(re.sub(r"[^ -~]", " ", text).split())
    return text if re.search(r"\w", text) else ""


class Surface:
    """Runs the mixer from an AlphaTrack: its fader, buttons, knobs, lights and screen."""

    MASTER, MIC = "*master", "*mic"  # no app can have a * in its name

    def __init__(self, app):
        self.app, self.link = app, AlphaTrack()
        self.key = self.before = self.MASTER  # the channel on the fader, and the app before it
        self.session, self.last, self.busy = 0, 0, 0
        self.solo, self.silenced, self.marked = None, [], None
        self.solo_seen = 0  # when the app playing solo was last open
        self.was_muted = False
        self.owed, self.known = set(), set()  # apps to unmute when they return; apps seen so far
        self.sliding, self.fingers = None, set()  # the song being searched on the touch strip
        self.reset()
        self.link.switch(app.prefs["alphatrack"])
        self.tick()

    def reset(self):
        """Forget what the controller shows, so that everything is sent again."""
        self.sent, self.held, self.touched, self.shift = {}, None, False, False
        self.knob, self.knob_until = None, 0
        self.notice, self.notice_until = (), 0
        self.seek, self.seek_song, self.seek_sent, self.seek_until = None, None, True, 0
        self.fingers.clear()
        self.end_slide(False)

    def switch(self, on):
        if not on:
            self.leave()
        self.link.switch(on)

    def leave(self):
        """Leave the controller dark and the mixer as it was before Solo."""
        self.end_solo()
        self.end_slide(False)
        self.mark(None)
        for note in [key for key, on in self.sent.items() if on is True]:
            self.link.send((0x90, note, 0))
        self.link.send(SCREEN + b"\0" + b" " * 32 + b"\xf7")
        self.sent, self.session = {}, 0

    def close(self):
        thread = self.link.thread
        self.switch(False)
        if thread:
            thread.join(0.7)

    def tick(self):
        wait = 1000
        try:
            self.keep_solo()
            if self.link.connected and self.link.orders:
                now = time.monotonic()
                # new, or the PC has been asleep
                if self.link.session != self.session or now - self.last > 5:
                    self.session = self.link.session
                    self.reset()
                self.last = now
                self.read()
                self.show()
                wait = 15 if now - self.busy < 1 else 40
            elif self.session:
                self.leave()
        except Exception as error:
            print("AlphaTrack problem:", error)
        self.app.after(wait, self.tick)

    # --- channels ---
    def channels(self):
        """{key: strip} from left to right."""
        app = self.app
        found = {self.MASTER: app.devices.master_strip}
        if app.prefs["mic"]:
            found[self.MIC] = app.devices.mic_strip
        found.update(
            (name, app.channels.rows[name])
            for name in app.prefs["order"]
            if name in app.channels.rows and name not in app.prefs["hidden"]
        )
        return found

    def shown_apps(self):
        """The apps in view, without Master, the mic and any hidden ones."""
        return [key for key in self.channels() if key not in (self.MASTER, self.MIC)]

    def current(self):
        """(key, strip) on the fader: Master while the chosen app is closed."""
        channels = self.channels()
        key = self.key if self.key in channels else self.MASTER
        return key, channels[key]

    def choose(self, key):
        if key in self.channels():
            self.key = key
            self.reveal(self.current()[1])

    def media_channel(self, listen=False):
        """The app behind the media section. When that isn't playing, whatever else is, even a
        browser tab the section leaves out. With `listen`, also a browser that can be heard."""
        player, rows = self.app.player, self.app.channels.rows
        shown, playing = player.main(), player.main(tabs=True)
        for item in (shown, playing):
            if item and item["playing"]:
                found = player.channel_of(item, rows)
                if found:
                    return found
        if listen:  # some sites play without telling Windows
            loud = {
                name: rows[name].peak()
                for name in rows
                if name in (*BROWSER_APPS, "Firefox", "Opera")
            }
            found = max(loud, default=None, key=loud.get)
            if found and loud[found] > 0.01:
                return found
        return player.channel_of(shown, rows) if shown else None

    def step(self, places):
        keys = list(self.channels())
        self.choose(keys[(keys.index(self.current()[0]) + places) % len(keys)])

    def reveal(self, strip):
        """Scroll the window until the channel is in view."""
        area = self.app.channels.list
        if strip not in self.app.channels.rows.values():
            return
        canvas, across = area._parent_canvas, strip.upright
        start = strip.winfo_x() if across else strip.winfo_y()
        size = strip.winfo_width() if across else strip.winfo_height()
        view = canvas.winfo_width() if across else canvas.winfo_height()
        whole = (area.winfo_width() if across else area.winfo_height()) or 1
        shown = canvas.canvasx(0) if across else canvas.canvasy(0)
        move = canvas.xview_moveto if across else canvas.yview_moveto
        if start < shown:
            move(max(start - 4, 0) / whole)
        elif start + size > shown + view:
            move((start + size + 4 - view) / whole)

    def mark(self, strip):
        """Highlight the channel that is on the fader."""
        if strip is self.marked:
            return
        if self.marked and self.marked.winfo_exists():
            self.marked.highlight(False)
        if strip:
            strip.highlight(True)
        self.marked = strip

    # --- from the controller ---
    def read(self):
        level = place = None
        while self.link.heard:
            message = self.link.heard.popleft()
            kind, number, value = message & 255, message >> 8 & 127, message >> 16 & 127
            self.busy = self.last
            if kind == 0xE0:  # only the newest position matters
                level = (value << 3 | number >> 4) / 1023
                continue
            if kind == 0xE9:
                place = value
                continue
            if level is not None:
                self.slide(level)
                level = None
            if place is not None:
                self.search(place)
                place = None
            if kind == 0x90:
                self.press(number, value > 0)
            elif kind == 0xB0 and 0x10 <= number <= 0x12 and not self.shift:
                self.turn(number - 0x10, -(value & 63) if value & 64 else value)
        if level is not None:
            self.slide(level)
        if place is not None:
            self.search(place)

    def search(self, place):
        """A finger on the touch strip: the strip is the whole song, from left to right."""
        item = self.app.player.main()
        if self.shift or not self.fingers or not item or not item["length"]:
            return
        song = (item["app"], item["title"])
        if self.sliding not in (None, song):
            return  # the next song has started; lift the finger first
        self.sliding = self.seek_song = song
        share = min(max((place - 4) / 119, 0), 1)  # the very ends are hard to touch
        self.seek, self.seek_sent = min(share * item["length"], item["length"] - 1), True
        self.knob, self.knob_until = 2, float("inf")
        self.seek_until = float("inf")
        self.app.panel.seeking = True  # the song's bar in the window follows the finger
        self.app.panel.seek.set(share)

    def end_slide(self, jump):
        """The finger has left the strip: go to that place in the song."""
        if self.sliding:
            self.sliding, self.app.panel.seeking = None, False
            self.seek_sent = not jump
            self.knob_until = self.seek_until = self.last + 1.5 if jump else 0

    def slide(self, level):
        """The fader moved. It counts only under a finger, and only for the channel it was on
        when touched, so a motor or a closing app can't set anything to the wrong volume."""
        key, strip = self.current()
        if self.held == key:
            strip.moved(0 if level < 0.004 else 1 if level > 0.996 else level)
        elif not self.touched and "fader" not in self.sent:
            print("AlphaTrack's fader moved without reporting a touch")

    def press(self, note, down):
        app, (key, strip) = self.app, self.current()
        if note == 0x46:
            # Shift belongs to the controller: Shift + Stop opens its own settings
            self.shift = down
            if not down:
                self.sent = {}  # its settings wrote over the screen
        elif note == 0x68:
            self.touched, self.held = down, key if down else None
            if down:
                self.key = key
            else:
                self.sent.pop("fader", None)  # tell the motor to rest here
        elif note in (0x74, 0x7B):  # one or two fingers on the touch strip
            (self.fingers.add if down else self.fingers.discard)(note)
            if not self.fingers:
                self.end_slide(True)
        elif 0x78 <= note <= 0x7A:
            self.knob = note - 0x78
            self.knob_until = float("inf") if down else self.last + 1
        elif self.shift or not down:
            return
        elif note in (0x57, 0x58):  # Track left and right
            self.step(1 if note == 0x58 else -1)
        elif note == 0x4A:  # Auto: the app that the media section is about
            source = self.media_channel(listen=True)
            if source in self.channels():
                self.choose(source)
            elif source:
                self.tell(app.channels.rows[source].label, "hidden")
            else:
                self.tell("Nothing playing")
        elif note in (0x10, 0x20):  # Mute, or the left knob
            strip.toggle()
        elif note == 0x08:  # Solo
            self.toggle_solo(key)
        elif note in (0x00, 0x5F):  # Rec and the record button
            app.devices.toggle_mic()
        elif note in (0x56, 0x32):  # Loop: to Master and back. Flip: to the mic and back
            there = self.MASTER if note == 0x56 else self.MIC
            channels = self.channels()
            if there not in channels:
                self.tell("Mic channel off")  # in Remixer's settings
            elif key == there:
                self.choose(self.before if self.before in channels else self.MASTER)
            else:
                if key not in (self.MASTER, self.MIC):
                    self.before = key
                self.choose(there)
        elif 0x36 <= note <= 0x39:  # F1 to F4: the first four apps
            apps = self.shown_apps()
            self.choose(next(iter(apps[note - 0x36 :]), None))
        elif note in (0x5B, 0x5C):  # Rewind and forward
            app.panel.media_key(0xB1 if note == 0x5B else 0xB0)
        elif note in (0x5E, 0x22):  # Play, or the right knob
            app.panel.media_key(0xB3)
        elif note == 0x5D:  # Stop
            item = app.player.main()
            if item and item["playing"]:
                app.player.send(item, "try_pause_async")
        elif note == 0x21:  # the middle knob
            app.devices.master_strip.toggle()

    def tell(self, *words):
        """Show a short message on the second line for a moment."""
        self.notice, self.notice_until = words, self.last + 1.5

    def turn(self, knob, ticks):
        """Left: channels. Middle: Master volume. Right: place in the song."""
        self.knob, self.knob_until = knob, max(self.knob_until, self.last + 1.5)
        if knob == 0:
            self.step(ticks)  # one click, one channel
        elif knob == 1:
            master = self.app.devices.master_strip
            master.moved(min(max(master.fader.level + ticks / 100, 0), 1))
        else:
            item = self.app.player.main()
            if item and item["length"]:
                song = (item["app"], item["title"])
                going = self.last < self.seek_until and song == self.seek_song
                place = (self.seek if going else item["position"]) + ticks * 2
                self.seek = min(max(place, 0), item["length"] - 1)
                self.seek_song, self.seek_sent = song, False
                self.seek_until = self.last + 1.5

    def toggle_solo(self, key):
        """Mute every other app. Again, or on another app, puts them back first."""
        before = self.solo
        self.end_solo()
        rows = self.app.channels.rows
        if key == before or key not in rows:  # Master and the mic are not in rows either
            return
        self.solo, self.solo_seen = key, time.monotonic()
        self.was_muted = rows[key].muted
        if self.was_muted:
            rows[key].toggle()
        self.silenced = [name for name, strip in rows.items() if name != key and not strip.muted]
        for name in self.silenced:
            rows[name].toggle()
        rows[key].set_solo(True)

    def end_solo(self):
        for name in self.silenced:
            strip = self.app.channels.rows.get(name)
            if not strip:
                self.owed.add(name)  # closed, but Windows remembers that it was muted
            elif strip.muted:
                strip.toggle()
        strip = self.app.channels.rows.get(self.solo)
        if strip:
            strip.set_solo(False)
            if self.was_muted and not strip.muted:
                strip.toggle()
        self.solo, self.silenced = None, []

    def keep_solo(self):
        """Mute apps that open during Solo, and unmute the ones that closed during it."""
        rows = self.app.channels.rows
        for name in [name for name in self.owed if name in rows]:
            self.owed.discard(name)
            if rows[name].muted:
                rows[name].toggle()
        new, self.known = rows.keys() - self.known, set(rows)
        if self.solo is None:
            return
        if self.solo in rows:
            rows[self.solo].set_solo(True)  # its tile may be a new one
        now = time.monotonic()
        if self.solo in self.app.channels.apps:
            self.solo_seen = now
        elif now - self.solo_seen > 5:  # closed for good: don't leave the rest silent
            self.end_solo()
            return
        for name in new:
            if name != self.solo and name not in self.silenced and not rows[name].muted:
                rows[name].toggle()
                self.silenced.append(name)

    # --- to the controller ---
    def show(self):
        app, (key, strip) = self.app, self.current()
        self.mark(strip)
        if not self.seek_sent and self.last - self.sent.get("seek", 0) > 0.2:
            self.sent["seek"], self.seek_sent = self.last, True
            item = app.player.main()
            if item and (item["app"], item["title"]) == self.seek_song:
                app.player.send(
                    item, "try_change_playback_position_async", int(self.seek * 10_000_000)
                )
        place = round(strip.fader.level * 1023)
        # small differences are only rounding, and would make the motor twitch
        if not self.touched and abs(place - self.sent.get("fader", -99)) > 2:
            self.sent["fader"] = place
            self.link.send((0xE0, (place & 7) << 4, place >> 3))
        live = bool(app.devices.mic) and not app.devices.mic_strip.muted
        lights = {
            0x10: strip.muted,
            0x08: self.solo == key,
            0x73: self.solo is not None,
            0x00: live,
            0x5F: live,
            0x56: key == self.MASTER,
            0x32: key == self.MIC,
            0x4A: key == self.media_channel(),
        }
        apps = self.shown_apps()
        lights.update((0x36 + i, apps[i : i + 1] == [key]) for i in range(4))
        for note, on in lights.items():
            if self.sent.get(note) != on:
                self.sent[note] = on
                self.link.send((0x90, note, 127 if on else 0))
        if self.shift:
            return  # the controller may be showing its own settings
        for row, text in enumerate(self.words(key, strip)):
            if self.sent.get(("row", row)) != text:
                self.sent["row", row] = text
                self.link.send(SCREEN + bytes([row * 16]) + text.encode() + b"\xf7")

    def words(self, key, strip):
        """The two lines of 16 characters."""

        def line(left, right=""):
            room = 16 - len(right) - bool(right)
            return left[:room].ljust(16 - len(right)) + right

        percent = lambda s: f"{round(s.fader.level * 100)}%"
        app = self.app
        top = line(screen_text(strip.label) or "App", percent(strip))
        item = app.player.main()
        if self.last < self.notice_until:
            return top, line(*map(screen_text, self.notice))
        if self.last < self.knob_until:
            if self.knob == 1:
                master = app.devices.master_strip
                return top, line("Master", "Muted" if master.muted else percent(master))
            if self.knob == 2 and item and item["length"]:
                place = self.seek if self.last < self.seek_until else item["position"]
                clock = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"
                return top, line(clock(place), "of " + clock(item["length"]))
        if strip.muted:
            return top, line("Muted")
        if key not in (self.MASTER, self.MIC):
            item = app.player.for_app(key)
        elif key == self.MIC or not (item and item["playing"]):
            return top, line(screen_text(re.sub(r"^\((.*)\)$", r"\1", strip.subtitle.cget("text"))))
        song = screen_text(item["title"]) if item else ""
        apps = self.shown_apps()
        if not song and key in apps:
            song = f"{apps.index(key) + 1} of {len(apps)}"
        return top, line(song)
