"""Where Remixer lives and where it saves things."""

import glob
import os
import sys

from . import NAME

LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DATA = os.path.join(LOCAL, NAME)
SETTINGS = os.path.join(DATA, "settings.json")
BACKUP = os.path.join(DATA, "settings.backup.json")
ICON_DIR = os.path.join(DATA, "icons")
FROZEN = getattr(sys, "frozen", False)  # True inside a packaged .exe
# the folder of Remixer.exe, or the one that holds remixer.pyw and this package
HERE = os.path.dirname(
    os.path.abspath(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
)
LAUNCHER = os.path.join(HERE, "remixer.pyw")
# Python from the Microsoft Store quietly keeps its AppData files in here instead
STORE_DATA = os.path.join(
    glob.escape(LOCAL), "Packages", "PythonSoftwareFoundation.Python.*", "LocalCache", "Local"
)


def packed_file(name):
    """The place of a file that the packaged app carries. The script has these next to it, if at
    all."""
    return os.path.join(getattr(sys, "_MEIPASS", HERE), name)
