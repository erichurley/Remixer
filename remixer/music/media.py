"""The songs that Windows has media controls for."""

import asyncio
import re
import threading
from datetime import datetime, timezone

from .youtube_music import music_window

try:
    from winrt.windows.foundation import collections as _collections  # noqa: F401
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    )
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Playback,
    )
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
except ImportError:
    MediaManager = Playback = None


def plain(text):
    """'Apple Music' and 'AppleInc.AppleMusicWin' become comparable."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


FIREFOX = "308046b0af4a39cb"  # what Firefox calls itself to Windows


def is_browser_tab(app):
    """True for a browser's own player, False for web apps and other players."""
    return "_crx_" not in app and any(
        name in app
        for name in ("brave", "chrome", "msedge", "firefox", "opera", "vivaldi", FIREFOX)
    )


async def read_art(thumbnail):
    """The cover picture's raw bytes, or None if the player doesn't supply one."""
    try:
        stream = await thumbnail.open_read_async()
        result = await stream.read_async(
            Buffer(stream.size), stream.size, InputStreamOptions.READ_AHEAD
        )
        return bytes(memoryview(result))
    except Exception as error:
        print("Cover art failed:", error)
        return None


# Music apps to look for, in the order Automatic prefers them
PLAYERS = (
    "Spotify",
    "YouTube Music",
    "Apple Music",
    "TIDAL",
    "Deezer",
    "Amazon Music",
    "Qobuz",
    "Plexamp",
    "MusicBee",
    "foobar2000",
    "AIMP",
    "Winamp",
    "iTunes",
    "VLC media player",
)


class Media:
    """A list of everything Windows has media controls for, refreshed each second."""

    def __init__(self):
        self.items, self.covers = [], {}
        self.preferred, self.tabs = "", False  # set from the settings
        self.loop = asyncio.new_event_loop()
        if MediaManager:
            threading.Thread(
                target=self.loop.run_until_complete, args=(self.poll(),), daemon=True
            ).start()

    async def poll(self):
        manager = None
        while True:
            try:
                manager = manager or await MediaManager.request_async()
                current = manager.get_current_session()
                current_id = current.source_app_user_model_id if current else None
                items, window = [], music_window()
                for session in manager.get_sessions():
                    try:
                        info = await session.try_get_media_properties_async()
                        app = session.source_app_user_model_id.lower()
                        yt = (
                            "mixermusic" in app
                            or "_crx_cinhi" in app
                            or "youtubemusic" in plain(app)
                            or bool(
                                window and info.title and info.title.lower() in window[1].lower()
                            )
                        )
                        tab = not yt and is_browser_tab(app)
                        art = None
                        if (self.tabs or not tab) and info.thumbnail:
                            art = await self.cover(app, info)
                        playing = session.get_playback_info().playback_status == Playback.PLAYING
                        position = length = 0
                        try:
                            line = session.get_timeline_properties()
                            length = (line.end_time - line.start_time).total_seconds()
                            position = line.position.total_seconds()
                            if playing:  # Windows only updates this now and then
                                position += (
                                    datetime.now(timezone.utc) - line.last_updated_time
                                ).total_seconds()
                            position = min(max(position, 0), length)
                        except Exception:
                            pass
                        items.append(
                            {
                                "position": position,
                                "length": length,
                                "session": session,
                                "app": app,
                                "title": info.title,
                                "artist": info.artist,
                                "art": art,
                                "yt": yt,
                                "tab": tab,
                                "playing": playing,
                                "current": session.source_app_user_model_id == current_id,
                            }
                        )
                    except Exception:
                        pass  # that player just closed
                if {m["app"] for m in items} != {m["app"] for m in self.items}:
                    print("Media players:", [m["app"] for m in items])
                self.items = items
            except Exception as error:
                print("Media check failed:", error)
            await asyncio.sleep(1)

    async def cover(self, app, info):
        """A new song's cover can arrive late, so look a few times and then stop."""
        song = (info.title, info.artist)
        known, art, looks = self.covers.get(app, (None, None, 0))
        if known != song:
            art, looks = None, 0
        if looks < 4:
            art = await read_art(info.thumbnail) or art
            self.covers[app] = (song, art, looks + 1)
        return art

    def main(self, tabs=None):
        """The player to show: your chosen one first, and browser tabs only if allowed."""
        tabs = self.tabs if tabs is None else tabs

        def rank(item):
            app = plain(item["app"])
            chosen = (
                item["yt"]
                if self.preferred == "YouTube Music"
                else bool(self.preferred) and plain(self.preferred) in app
            )
            known = item["yt"] or any(plain(name) in app for name in PLAYERS)
            return item["playing"], chosen, not item["tab"], known, item["current"]

        return max((m for m in self.items if tabs or not m["tab"]), default=None, key=rank)

    def for_app(self, name):
        """The player belonging to one channel."""
        if name == "YouTube Music":
            found = [m for m in self.items if m["yt"]]
        else:
            wanted = plain(name)
            found = [
                m
                for m in self.items
                if not m["yt"]
                and "_crx_" not in m["app"]
                and wanted
                and (wanted in plain(m["app"]) or wanted == "firefox" and FIREFOX in m["app"])
            ]
        return max(found, default=None, key=lambda m: m["playing"])

    def channel_of(self, item, names):
        """Which of these channels the player's sound comes out of, or None."""
        app = plain(item["app"])
        if item["yt"] and "YouTube Music" in names:
            return "YouTube Music"
        # a web app, such as Plex installed from Chrome, sounds through its browser
        found = [
            name
            for name in names
            if plain(name) and (plain(name) in app or name == "Firefox" and FIREFOX in app)
        ]
        return max(found, default=None, key=len)

    def send(self, item, action, *args):
        async def run():
            await getattr(item["session"], action)(*args)

        asyncio.run_coroutine_threadsafe(run(), self.loop)
