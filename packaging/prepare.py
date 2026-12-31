"""Make the icon, version details and licence list that the build needs.
build.bat runs this for you."""

import importlib.metadata as metadata
import os
import re
import sys

from PIL import Image

here = os.path.dirname(os.path.abspath(__file__))
made = os.path.join(here, "made")
os.makedirs(made, exist_ok=True)
sys.path.insert(0, os.path.dirname(here))
from remixer import VERSION  # noqa: E402
from remixer.icons import draw_icon, save_icon  # noqa: E402

save_icon(os.path.join(made, "remixer.ico"))
draw_icon(256).save(os.path.join(made, "icon.png"))
for size in (55, 110):
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = round(size * 0.8)  # some space around it, or it touches the window's edge
    tile.alpha_composite(draw_icon(inner), ((size - inner) // 2,) * 2)
    tile.save(os.path.join(made, f"wizard-{size}.png"))

numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)
with open(os.path.join(made, "version.iss"), "w") as file:
    file.write(f'#define AppVersion "{VERSION}"\n')
strings = {
    "FileDescription": "Remixer",
    "FileVersion": VERSION,
    "InternalName": "Remixer",
    "OriginalFilename": "Remixer.exe",
    "ProductName": "Remixer",
    "ProductVersion": VERSION,
}
entries = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in strings.items())
with open(os.path.join(made, "version.txt"), "w") as file:
    file.write(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
        f"StringFileInfo([StringTable('040904B0', [{entries}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n"
    )

PACKAGES = [
    "customtkinter",
    "darkdetect",
    "packaging",
    "pycaw",
    "comtypes",
    "pillow",
    "psutil",
    "pywin32",
    "winrt-runtime",
    "sounddevice",
    "cffi",
    "typing_extensions",
    "pyinstaller",
]
parts = ["Remixer is built with these open source projects. Their licences are below."]
missing = []


def add(title, text):
    parts.append("=" * 78 + "\n" + title + "\n" + "=" * 78 + "\n\n" + text.strip())


root = sys.base_prefix
text = "See https://docs.python.org/3/license.html"
for name in ("LICENSE.txt", "LICENSE_PYTHON.txt"):  # python.org's name for it, then conda's
    if os.path.exists(os.path.join(root, name)):
        with open(os.path.join(root, name), encoding="utf-8") as file:
            text = file.read()
        break
add("Python " + sys.version.split()[0], text)
for name in PACKAGES:
    package = metadata.distribution(name)
    files = [
        f
        for f in package.files or []
        if re.search(r"(licen[cs]e|copying|notice)[^/\\]*$", str(f), re.I)
    ]
    text = "\n\n".join(f.locate().read_text(encoding="utf-8", errors="replace") for f in files)
    if not text:
        missing.append(name)
        text = "Licence: " + str(
            package.metadata.get("License-Expression") or package.metadata.get("License")
        )
    add(f"{package.metadata['Name']} {package.version}", text)
for extra in sorted(os.listdir(os.path.join(here, "licences"))):
    with open(os.path.join(here, "licences", extra), encoding="utf-8") as file:
        add(os.path.splitext(extra)[0], file.read())
with open(os.path.join(made, "LICENCES.txt"), "w", encoding="utf-8") as file:
    file.write("\n\n\n".join(parts) + "\n")
print("Ready:", VERSION, "| no licence file found for:", missing or "none")
