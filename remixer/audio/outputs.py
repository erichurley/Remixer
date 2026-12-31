"""Speakers and headphones, and which of them each app uses."""

import re
import uuid
from ctypes import (
    POINTER,
    WINFUNCTYPE,
    byref,
    c_int,
    c_uint32,
    c_void_p,
    c_wchar_p,
    cast,
    create_string_buffer,
    windll,
)

from comtypes import CLSCTX_ALL
from pycaw.constants import DEVICE_STATE, EDataFlow
from pycaw.pycaw import AudioUtilities, IAudioMeterInformation


def short_device(name):
    """'Speakers (2- SDAC)' -> 'SDAC'."""
    inside = re.search(r"\((.*)\)", name or "")
    text = re.sub(r"^\d+- ", "", inside.group(1) if inside else name or "No device")
    return text if len(text) <= 34 else text[:33] + "…"


def device_controls(device):
    """Volume control and level meter for a whole device."""
    raw = device._dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
    return device.EndpointVolume, raw.QueryInterface(IAudioMeterInformation)


_output_names = {}


def outputs():
    """{id: name} of the speakers and headphones that are plugged in."""
    found = {
        d.id: str(d.FriendlyName)
        for d in AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    }
    _output_names.update(found)
    return found


def output_name(device_id):
    if device_id not in _output_names:
        _output_names[device_id] = ""
        outputs()
    return _output_names[device_id]


class AppOutputs:
    """Tells Windows which output an app should use, as its own Volume mixer page does.

    Microsoft doesn't document this. The numbers are the ones EarTrumpet uses. Windows
    remembers the choice by program, so it stays after Remixer has closed."""

    FACTORY = "Windows.Media.Internal.AudioPolicyConfig"
    KINDS = (
        "ab3d4648-e242-459f-b02f-541c70306324",  # Windows 11
        "2a59116d-6c4f-45e0-a74f-707e3fef9258",
    )  # Windows 10
    SET, GET, CLEAR = 25, 26, 27  # places in the factory's list of functions
    ROLES = 1, 0  # multimedia, console
    KIND = c_uint32, c_int, c_int, c_void_p  # process, playing or recording, role, output
    BEFORE, AFTER = "\\\\?\\SWD#MMDEVAPI#", "#{e6327cad-dcec-4949-ae8a-991e976a79d2}"

    def __init__(self):
        self.factory = None

    @staticmethod
    def check(result):
        if result < 0:
            raise OSError(f"Windows answered {result & 0xFFFFFFFF:#010x}")

    def text(self, words):
        """A string the way this part of Windows wants it. It has to be freed afterwards."""
        made = c_void_p()
        self.check(windll.combase.WindowsCreateString(c_wchar_p(words), len(words), byref(made)))
        return made

    def free(self, text):
        windll.combase.WindowsDeleteString(text)

    def call(self, place, *kinds):
        """One of the factory's functions, ready to call."""
        if not self.factory:
            name, found = self.text(self.FACTORY), c_void_p()
            try:
                for kind in self.KINDS:
                    wanted = create_string_buffer(uuid.UUID(kind).bytes_le, 16)
                    result = windll.combase.RoGetActivationFactory(name, wanted, byref(found))
                    if result >= 0 and found.value:
                        break
                self.check(result)
            finally:
                self.free(name)
            self.factory = found
        table = cast(self.factory, POINTER(POINTER(c_void_p)))[0]
        function = WINFUNCTYPE(c_int, c_void_p, *kinds)(table[place])
        return lambda *values: self.check(function(self.factory, *values))

    def get(self, pid):
        """The output chosen for an app, or "" if it follows the Windows default."""
        found = c_void_p()
        self.call(self.GET, *self.KIND)(pid, 0, self.ROLES[0], byref(found))
        if not found.value:
            return ""
        try:
            read = windll.combase.WindowsGetStringRawBuffer
            read.restype = c_wchar_p
            text = read(found, None) or ""
        finally:
            self.free(found)
        return text.removeprefix(self.BEFORE).removesuffix(self.AFTER)

    def set(self, pids, device_id):
        """Send an app to an output, or back to the Windows default with ""."""
        function, problem, done = self.call(self.SET, *self.KIND), None, False
        name = self.text(self.BEFORE + device_id + self.AFTER) if device_id else c_void_p()
        try:
            for pid in pids:
                try:
                    for role in self.ROLES:
                        function(pid, 0, role, name)
                    done = True
                except OSError as error:  # one of the app's processes may have just closed
                    problem = error
        finally:
            if device_id:
                self.free(name)
        if not done:
            raise problem or OSError("the app has closed")

    def clear(self):
        """Forget the choice for every app, open or not. That includes choices of microphone."""
        self.call(self.CLEAR)()
