"""The fader."""

import tkinter as tk

from .. import theme
from ..theme import mix


class Fader(tk.Canvas):
    """A fader with a level meter beside it, upright or lying down."""

    meters_on = True
    style = "Desk"

    def __init__(self, parent, colour, on_change, upright=True):
        scale = parent.winfo_fpixels("1i") / 96  # Windows display scaling
        self.k, self.upright = scale * (1 if upright else 0.75), upright
        size = (84, 150) if upright else (80, 46)
        super().__init__(
            parent,
            width=int(size[0] * scale),
            height=int(size[1] * scale),
            bg=theme.CARD,
            highlightthickness=0,
            cursor="hand2",
        )
        self.colour, self.on_change = colour, on_change
        self.level, self.shown, self.muted = 0, 0, False
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self.drag)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<MouseWheel>", self.wheel)

    def spot(self, level):
        """Where a level from 0 to 1 sits along the fader."""
        margin = 24 * self.k
        if self.upright:
            return self.winfo_height() - margin - (self.winfo_height() - 2 * margin) * level
        return margin + (self.winfo_width() - 2 * margin) * level

    def box(self, along1, across1, along2, across2):
        """Canvas coordinates; `across` is measured from the middle of the groove."""
        middle = (self.winfo_width() if self.upright else self.winfo_height()) / 2 - 7 * self.k
        along = sorted((along1, along2))
        across = sorted((middle + across1 * self.k, middle + across2 * self.k))
        if self.upright:
            return across[0], along[0], across[1], along[1]
        return along[0], across[0], along[1], across[1]

    def rounded(self, along1, across1, along2, across2, radius, **options):
        x1, y1, x2, y2 = self.box(along1, across1, along2, across2)
        r = min(radius * self.k, (x2 - x1) / 2, (y2 - y1) / 2)
        self.create_polygon(
            (
                x1 + r,
                y1,
                x2 - r,
                y1,
                x2,
                y1,
                x2,
                y1 + r,
                x2,
                y2 - r,
                x2,
                y2,
                x2 - r,
                y2,
                x1 + r,
                y2,
                x1,
                y2,
                x1,
                y2 - r,
                x1,
                y1 + r,
                x1,
                y1,
            ),
            smooth=True,
            **options,
        )

    def drag(self, event):
        start, end = self.spot(0), self.spot(1)
        place = event.y if self.upright else event.x
        self.change((place - start) / ((end - start) or 1))

    def wheel(self, event):
        self.change(self.level + event.delta / 6000)
        return "break"  # don't scroll the list of channels as well

    def change(self, level):
        self.on_change(min(max(level, 0), 1))

    def set_level(self, level, muted):
        if (level, muted) != (self.level, self.muted):
            self.level, self.muted = level, muted
            self.redraw()

    def redraw(self):
        self.delete("all")
        k, low, high, at = self.k, self.spot(0), self.spot(1), self.spot(self.level)
        colour = theme.DIM if self.muted else self.colour
        if Fader.style == "Slim":
            self.rounded(low, -2.5, high, 2.5, 2.5, fill=theme.TRACK)
            self.rounded(low, -2.5, at, 2.5, 2.5, fill=colour)
            self.rounded(at - 9 * k, -14, at + 9 * k, 14, 9, fill=self["bg"])
            self.rounded(at - 6 * k, -11, at + 6 * k, 11, 6, fill=colour)
        elif Fader.style == "Block":
            self.rounded(low, -14, high, 14, 7, fill=theme.TRACK)
            self.rounded(low, -14, at, 14, 7, fill=mix(colour, self["bg"], 0.45))
            self.rounded(at - 3 * k, -16, at + 3 * k, 16, 3, fill=colour)
        else:
            for step in range(11):  # scale marks every 10%
                place = self.spot(step / 10)
                self.create_line(
                    *self.box(place, -23 if step % 5 == 0 else -19, place, -14), fill=theme.HOVER
                )
            self.create_rectangle(*self.box(low, -3, high, 3), fill=theme.SLOT, outline=theme.TRACK)
            self.rounded(at - 18 * k, -15, at + 22 * k, 17, 11, fill=theme.SHADOW)
            self.rounded(
                at - 21 * k, -17, at + 19 * k, 15, 11, fill=theme.CAP, outline=theme.CAP_EDGE
            )
            for offset in (-13, -8, 7, 12):
                place = at + offset * k
                self.create_line(
                    *self.box(place, -9, place, 7),
                    fill=theme.CAP_LINE,
                    width=2 * k,
                    capstyle="round",
                )
            self.rounded(at - 3 * k, -17, at + 2 * k, 15, 2, fill=colour)
        self.create_rectangle(
            *self.box(low, 30, high, 37),
            fill=theme.SLOT,
            outline="",
            state="normal" if Fader.meters_on else "hidden",
        )
        self.create_rectangle(0, 0, 0, 0, outline="", tags="meter")
        self.paint_meter()

    def draw_meter(self, peak):
        before = self.shown
        self.shown = max(0 if self.muted else peak**0.5, self.shown * 0.82)
        if self.shown < 0.04:
            self.shown = 0
        if self.shown != before:
            self.paint_meter()

    def paint_meter(self):
        self.coords("meter", *self.box(self.spot(0), 30, self.spot(min(self.shown, 1)), 37))
        self.itemconfigure(
            "meter",
            fill=theme.RED if self.shown > 0.92 else theme.GREEN,
            state="normal" if self.shown and Fader.meters_on else "hidden",
        )
