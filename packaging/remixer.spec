# PyInstaller recipe. Run through build.bat, which makes the files it needs in packaging/made.
import os
from PyInstaller.utils.hooks import collect_all

here = SPECPATH
made = os.path.join(here, "made")
datas, binaries, hidden = collect_all("winrt")  # song info; loaded by name, so list it all
hidden += ["win32timezone", "pythoncom", "win32com.client.dynamic"]
a = Analysis(
    [os.path.join(here, "..", "remixer.pyw")],
    pathex=[os.path.dirname(here)],  # where the remixer package is
    binaries=binaries, hiddenimports=hidden,
    datas=datas + [(os.path.join(made, "remixer.ico"), "."),
                   (os.path.join(made, "LICENCES.txt"), ".")],
    # parts of the libraries that the app never uses
    excludes=["ssl", "_ssl", "_hashlib", "sqlite3", "unittest", "pydoc", "doctest", "numpy",
              "setuptools", "pip", "PIL._avif", "PIL._imagingcms", "PIL.ImageQt", "win32ui",
              "pythonwin", "lib2to3", "xmlrpc", "test"])


def wanted(entry):
    name = entry[0].replace("\\", "/").lower()
    return not ("libcrypto" in name or "libssl" in name
                or "tcl/tzdata" in name or "/demos/" in name or "tcl/msgs" in name
                or name.endswith((".pyi", ".dylib"))
                or "libportaudio" in name and "64bit.dll" not in name)


a.binaries = [entry for entry in a.binaries if wanted(entry)]
a.datas = [entry for entry in a.datas if wanted(entry)]
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Remixer", console=False, upx=False,
          icon=os.path.join(made, "remixer.ico"), version=os.path.join(made, "version.txt"))
COLLECT(exe, a.binaries, a.datas, name="Remixer", upx=False)
