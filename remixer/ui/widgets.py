"""Small parts that the windows share."""

import tkinter as tk

import customtkinter as ctk

from .. import theme
from ..desktop import work_area
from ..icons import use_icon


def shorten(text, limit):
    return text if len(text) <= limit else text[: max(limit - 1, 1)].rstrip() + "…"


def symbol_button(parent, symbol, action, width=46, height=38, size=18, **colours):
    options = {
        "fg_color": theme.TRACK,
        "hover_color": theme.HOVER,
        "text_color": theme.TEXT,
        **colours,
    }
    return ctk.CTkButton(
        parent,
        text=symbol,
        width=width,
        height=height,
        command=action,
        font=("Segoe MDL2 Assets", size),
        **options,
    )


class Tip:
    """A small label that appears after resting the mouse on a button."""

    def __init__(self, widget, text):
        self.widget, self.text = widget, text  # text can be a function, for labels that change
        self.root, self.window, self.waiting = widget.winfo_toplevel(), None, None
        widget.bind("<Enter>", lambda e: self.plan(500, self.show), add=True)
        # crossing from a button's edge to its symbol also counts as leaving, so wait a moment
        widget.bind("<Leave>", lambda e: self.plan(60, self.hide), add=True)
        widget.bind("<Button-1>", lambda e: self.hide(), add=True)
        widget.bind("<Destroy>", lambda e: self.hide(), add=True)

    def plan(self, delay, action):
        if self.waiting:
            self.root.after_cancel(self.waiting)
        self.waiting = self.root.after(delay, action)

    def hide(self):
        if self.waiting:
            self.root.after_cancel(self.waiting)
        if self.window:
            self.window.destroy()
        self.waiting = self.window = None

    def show(self):
        self.waiting = None
        if self.window or not self.widget.winfo_exists():
            return
        scale = self.widget.winfo_fpixels("1i") / 96
        self.window = tip = tk.Toplevel(
            self.root, bg=theme.HOVER
        )  # the edge shows as a thin border
        tip.withdraw()
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tk.Label(
            tip,
            text=self.text() if callable(self.text) else self.text,
            bg=theme.CARD,
            fg=theme.TEXT,
            font=(theme.FAMILY, 9),
            padx=int(8 * scale),
            pady=int(4 * scale),
        ).pack(padx=1, pady=1)
        tip.update_idletasks()
        width, height, gap = tip.winfo_reqwidth(), tip.winfo_reqheight(), int(6 * scale)
        left, top, right, _ = work_area(self.root)
        x = self.widget.winfo_rootx() + (self.widget.winfo_width() - width) // 2
        y = self.widget.winfo_rooty() - height - gap
        if y < top:  # no room above
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + gap
        tip.geometry(f"+{max(min(x, right - width - 4), left + 4)}+{y}")
        tip.deiconify()


def ask_name(name):
    """The new name, "" to go back to the original, or None if cancelled."""
    dialog = ctk.CTkInputDialog(title="Rename", text=f"New name for {name}\n(leave empty to reset)")
    use_icon(dialog)
    text = dialog.get_input()
    return text if text is None else text.strip()
