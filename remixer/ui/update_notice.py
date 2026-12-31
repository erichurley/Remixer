"""The window that offers a new version."""

import webbrowser

import customtkinter as ctk

from .. import NAME, VERSION, theme
from ..desktop import paint_title_bar, work_area
from ..icons import draw_icon, use_icon
from ..theme import mix, text_on


class UpdateNotice(ctk.CTkToplevel):
    """The small window that says there is a new version."""

    WIDTH, HEIGHT = 400, 168
    _deactivate_windows_window_header_manipulation = True  # see Settings

    def __init__(self, app):
        super().__init__(app, fg_color=theme.BG)
        self.app = app
        self.title(NAME + " update")
        use_icon(self)
        self.transient(app)
        self.attributes("-topmost", app.on_top)
        self.resizable(False, False)
        scale = ctk.ScalingTracker.get_window_scaling(self)
        left, top, right, bottom = work_area(app)
        width, height = self.WIDTH * scale, (self.HEIGHT + 40) * scale
        x = app.winfo_rootx() + (app.winfo_width() - width) / 2
        y = app.winfo_rooty() + (app.winfo_height() - height) / 2
        self.geometry(
            f"{self.WIDTH}x{self.HEIGHT}+{int(max(min(x, right - width), left))}"
            f"+{int(max(min(y, bottom - height), top))}"
        )
        self.build()

    def build(self):
        for part in self.winfo_children():
            part.destroy()
        updates = self.app.updates
        self.configure(fg_color=theme.BG)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(18, 0))
        picture = draw_icon(96)
        ctk.CTkLabel(top, text="", image=ctk.CTkImage(picture, picture, size=(48, 48))).pack(
            side="left", padx=(0, 14), anchor="n"
        )
        words = ctk.CTkFrame(top, fg_color="transparent")
        words.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            words,
            text=f"{NAME} {updates.version} is available",
            text_color=theme.TEXT,
            font=(theme.FAMILY, 16, "bold"),
            height=24,
            anchor="w",
        ).pack(fill="x")
        self.words = ctk.CTkLabel(
            words,
            text="",
            font=theme.SMALL,
            text_color=theme.DIM,
            height=36,
            wraplength=290,
            justify="left",
            anchor="nw",
        )
        self.words.pack(fill="x")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=18, pady=(0, 16))
        look = dict(
            height=32,
            font=theme.SMALL,
            fg_color=theme.TRACK,
            hover_color=theme.HOVER,
            text_color=theme.TEXT,
        )
        ctk.CTkButton(
            row, text="What's new", width=100, **look, command=lambda: webbrowser.open(updates.page)
        ).pack(side="left")
        self.go = ctk.CTkButton(
            row,
            text="Update" if updates.automatic else "Download",
            width=100,
            command=self.accept,
            **{
                **look,
                "fg_color": theme.ACCENT,
                "hover_color": mix(theme.ACCENT, theme.TEXT, 0.85),
                "text_color": text_on(theme.ACCENT),
                "text_color_disabled": text_on(theme.ACCENT),
            },
        )
        self.go.pack(side="right")
        self.later = ctk.CTkButton(row, text="Later", width=80, command=self.destroy, **look)
        self.later.pack(side="right", padx=8)
        self.show()
        self.after(300, lambda: paint_title_bar(self))

    def show(self):
        """Say what will happen, or how the download is going."""
        updates = self.app.updates
        text = f"You have {VERSION}. " + (
            f"{NAME} will close, update and open again. Your settings are kept."
            if updates.automatic
            else "The download page opens in your browser."
        )
        if updates.busy or updates.setup or not updates.status.startswith("Version"):
            text = updates.status
        self.words.configure(text=text)
        self.go.configure(state="disabled" if updates.busy or updates.setup else "normal")

    def accept(self):
        if self.app.updates.automatic:
            self.app.install_update()
        else:
            webbrowser.open(self.app.updates.page)
            self.destroy()
