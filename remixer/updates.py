"""Looking for a newer release on GitHub, and installing it."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import webbrowser

from . import NAME, REPO, VERSION
from .paths import DATA, FROZEN, HERE


def fetch(address):
    """(status, contents) of a web address. It goes through Windows, which looks after the
    certificates, so the packaged app doesn't have to carry its own."""
    import pythoncom
    from win32com.client import dynamic

    pythoncom.CoInitialize()
    try:
        request = dynamic.Dispatch("WinHttp.WinHttpRequest.5.1")
        request.SetTimeouts(5000, 5000, 10000, 30000)
        request.Open("GET", address, False)
        request.SetRequestHeader("User-Agent", NAME)
        request.Send()
        return request.Status, bytes(request.ResponseBody or b"")
    finally:
        request = None
        pythoncom.CoUninitialize()


class Updates:
    """Looks for a newer release on GitHub. The work happens on threads of its own, and the
    window reads `busy`, `status` and `version` to see how it went."""

    FOLDER = os.path.join(DATA, "update")

    def __init__(self):
        self.busy, self.status = False, ""
        self.version = self.digest = ""  # the newer version, and the checksum of its installer
        self.setup = None  # the downloaded installer, once it can be run

    @property
    def page(self):
        """The release with its patch notes."""
        return f"https://github.com/{REPO}/releases/tag/v{self.version}"

    @property
    def automatic(self):
        """Only an installed copy can replace itself; the others get the download page."""
        return bool(FROZEN and self.digest and os.path.exists(os.path.join(HERE, "unins000.exe")))

    def start(self, job, status):
        self.busy, self.status = True, status

        def work():
            try:
                self.status = job()
            except Exception as error:  # no internet, or GitHub is having a bad day
                print("Update problem:", error)
                self.status = "Couldn't reach GitHub. Try again later."
            self.busy = False

        threading.Thread(target=work, daemon=True).start()

    def check(self):
        if REPO:
            self.start(self.look, "Checking…")
        else:
            self.status = f"{NAME} isn't on GitHub yet."

    def look(self):
        shutil.rmtree(self.FOLDER, ignore_errors=True)  # the installer of the last update
        status, found = fetch(f"https://api.github.com/repos/{REPO}/releases/latest")
        if status == 404:
            return "No releases yet."
        if status != 200:
            raise OSError(f"GitHub answered {status}")
        release = json.loads(found)
        tag = re.fullmatch(r"v(\d+\.\d+\.\d+)", release["tag_name"])
        if not tag:
            raise ValueError("unexpected release name")
        new, own = ([int(n) for n in v.split(".")] for v in (tag[1], VERSION))
        self.version = self.digest = ""
        if new <= own:
            return "You have the latest version."
        for file in release.get("assets", ()):
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", file.get("digest") or "")
            if file["name"] == self.file_name(tag[1]) and digest:
                self.digest = digest[1]
        self.version = tag[1]
        return f"Version {self.version} is available."

    @staticmethod
    def file_name(version):
        return f"{NAME}-{version}-Setup.exe"

    def download(self):
        self.start(self.get_setup, "Downloading…")

    def get_setup(self):
        name = self.file_name(self.version)
        status, setup = fetch(f"https://github.com/{REPO}/releases/download/v{self.version}/{name}")
        if status != 200:
            raise OSError(f"GitHub answered {status}")
        if hashlib.sha256(setup).hexdigest() != self.digest:
            print("The update didn't match its checksum")
            return "The download was damaged, so it wasn't used."
        os.makedirs(self.FOLDER, exist_ok=True)
        path = os.path.join(self.FOLDER, name)
        with open(path, "wb") as file:
            file.write(setup)
        self.setup = path
        return "Installing…"

    def install(self):
        """The last thing Remixer does. The installer waits for it to close, then reopens it."""
        # the new Remixer must not take these for its own
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
        try:
            subprocess.Popen([self.setup, "/SILENT", "/NORESTART", "/reopen=1"], env=clean)
        except OSError as error:  # blocked by Windows, for example
            print("Could not start the update:", error)
            webbrowser.open(self.page)
