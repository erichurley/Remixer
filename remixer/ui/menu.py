"""Right-click menus."""

import tkinter as tk

from .. import theme
from ..theme import text_on


def popup(window, entries, event):
    """Open a menu where the mouse is."""
    make_menu(window, entries).tk_popup(event.x_root, event.y_root)


def make_menu(parent, entries):
    """Entries are (label, action); a list of entries as the action opens beside it."""
    menu = tk.Menu(
        parent,
        tearoff=0,
        bg=theme.CARD,
        fg=theme.TEXT,
        activebackground=theme.ACCENT,
        activeforeground=text_on(theme.ACCENT),
    )
    for label, action in entries:
        if not label:
            menu.add_separator()
        elif isinstance(action, list):
            menu.add_cascade(label=label, menu=make_menu(menu, action))
        else:
            menu.add_command(label=label, command=action)
    return menu
