"""A pretend Windows, so that Remixer can run and be tested without touching a real one.

`install()` puts stand-ins for the Windows-only modules in place before Remixer is imported.
Everything they pretend is held in `PC`: its speakers, apps, songs, registry, open windows and an
optional AlphaTrack. Tests change `PC` and then look at what Remixer did with it."""

import ctypes
import io
import queue
import sys
import types
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import customtkinter  # noqa: F401  (first, so that it talks to the real Windows)
import psutil
from PIL import Image

TRACK = r"SYSTEM\CurrentControlSet\Enum\USB\VID_165B&PID_FAD1"


class Volume:
    """A volume control, for one sound or for a whole device."""

    def __init__(self, level=1.0, muted=False):
        self.level, self.muted = level, muted

    def GetMasterVolume(self):
        return self.level

    def SetMasterVolume(self, level, _context):
        self.level = level

    def GetMute(self):
        return self.muted

    def SetMute(self, muted, _context):
        self.muted = muted

    GetMasterVolumeLevelScalar = GetMasterVolume
    SetMasterVolumeLevelScalar = SetMasterVolume


class Meter:
    def __init__(self, peak=0.0):
        self.peak = peak

    def GetPeakValue(self):
        return self.peak


class Process:
    """What Remixer asks psutil about a program."""

    def __init__(self, pid, name, path="", parents=(), command=()):
        self.pid, self._name, self._path = pid, name, path
        self._parents, self._command = list(parents), list(command)

    def name(self):
        return self._name

    def exe(self):
        return self._path

    def parents(self):
        return self._parents

    def cmdline(self):
        return self._command


class Sound:
    """One audio session: an app making sound on one output."""

    def __init__(self, process, level=1.0, muted=False, peak=0.0, state=1, label="", icon=""):
        self.Process, self.State, self.DisplayName, self.IconPath = process, state, label, icon
        self.SimpleAudioVolume, self.meter = Volume(level, muted), Meter(peak)
        self.InstanceIdentifier = f"sound-{id(self)}"
        self._ctl = self

    def QueryInterface(self, _kind):
        return self.meter


class Device:
    """A speaker, headphone or microphone."""

    def __init__(self, device_id, name, level=1.0, peak=0.0):
        self.id, self.FriendlyName = device_id, name
        self.EndpointVolume, self.meter, self.sounds = Volume(level), Meter(peak), []
        self._dev = self

    def GetId(self):
        return self.id

    def Activate(self, kind, *_):
        found = self.meter if kind == "meter" else self
        return types.SimpleNamespace(QueryInterface=lambda _kind: found)

    def GetSessionEnumerator(self):
        sounds = list(self.sounds)
        return types.SimpleNamespace(
            GetCount=lambda: len(sounds),
            GetSession=lambda i: types.SimpleNamespace(QueryInterface=lambda _kind: sounds[i]),
        )


class Song:
    """One media session, as Windows describes it."""

    def __init__(self, app, title, artist="", playing=False, position=0, length=0, art=None):
        self.source_app_user_model_id = app
        self.title, self.artist, self.playing = title, artist, playing
        self.position, self.length, self.art = position, length, art
        self.asked = []  # what Remixer told the player to do

    @property
    def thumbnail(self):
        return self if self.art else None

    @property
    def size(self):
        return len(self.art)

    async def open_read_async(self):
        return self

    async def read_async(self, *_):
        return self.art

    async def try_get_media_properties_async(self):
        return self

    def get_playback_info(self):
        return types.SimpleNamespace(playback_status="playing" if self.playing else "paused")

    def get_timeline_properties(self):
        return types.SimpleNamespace(
            start_time=timedelta(),
            end_time=timedelta(seconds=self.length),
            position=timedelta(seconds=self.position),
            last_updated_time=datetime.now(timezone.utc),
        )

    def __getattr__(self, name):
        if not name.startswith("try_"):
            raise AttributeError(name)

        async def act(*args):
            self.asked.append((name, *args))
            if name == "try_toggle_play_pause_async":
                self.playing = not self.playing

        return act


class Controller:
    """The far end of an AlphaTrack's USB cable."""

    def __init__(self):
        self.said, self.heard = queue.Queue(), []

    def say(self, buttons=0, fader=0, knobs=(0, 0, 0), strip=0, state=1):
        place = fader << 6
        self.said.put(
            bytes([0, state])
            + buttons.to_bytes(4, "little")
            + bytes([place >> 8, place & 255, *knobs, strip])
        )


class PretendPC:
    def __init__(self):
        self.reset()

    def reset(self):
        self.speakers = [Device("spk", "Speakers (Desk DAC)", 0.74, 0.6)]
        self.mics = [Device("mic", "Microphone (2- USB mic)", 0.85, 0.3)]
        self.songs, self.windows, self.front = [], {}, 0
        self.registry = {"user": {}, "machine": {}}
        self.keys_down, self.tray = set(), []
        self.mutexes, self.processes, self.controller = {}, {}, None
        self.message, self.last_error = queue.Queue(), 0

    @property
    def usual(self):
        return self.speakers[0]

    def add_app(self, name, device=0, **options):
        """Start a program that makes sound. Returns its Sound."""
        number = 1000 + len(self.processes)
        process = Process(number, name + ".exe", options.pop("path", f"C:\\{name}\\{name}.exe"))
        self.processes[number] = process
        sound = Sound(process, **options)
        self.speakers[device].sounds.append(sound)
        return sound

    def plug_in_alphatrack(self):
        self.controller = Controller()
        self.registry["machine"].update(
            {
                (TRACK, "port1"): None,
                (TRACK + r"\port1", "Service"): "WINUSB",
                (TRACK + r"\port1\Device Parameters", "DeviceInterfaceGUIDs"): [
                    "{43e4c114-48b8-4126-99a5-4cc4ecb73ee1}"
                ],
            }
        )


PC = PretendPC()


def picture(colour="#ffb37a", size=64):
    """A small PNG to use as cover art."""
    file = io.BytesIO()
    Image.new("RGB", (size, size), colour).save(file, "PNG")
    return file.getvalue()


# --- the modules ---
def _module(name, **contents):
    module = types.ModuleType(name)
    module.__dict__.update(contents)
    sys.modules[name] = module
    return module


def _registry():
    @contextmanager
    def open_key(root, path, *_):
        store = PC.registry[root]
        if root == "machine" and not any(key.startswith(path) for key, _ in store):
            raise FileNotFoundError(path)
        yield store, path

    def query(key, name):
        store, path = key
        if (path, name) not in store:
            raise FileNotFoundError(name)
        return store[path, name], 1

    def inside(key):
        store, path = key
        return [name for place, name in store if place == path]

    def delete(key, name):
        query(key, name)
        del key[0][key[1], name]

    _module(
        "winreg",
        HKEY_CURRENT_USER="user",
        HKEY_LOCAL_MACHINE="machine",
        KEY_SET_VALUE=2,
        REG_SZ=1,
        OpenKey=open_key,
        QueryValueEx=query,
        DeleteValue=delete,
        SetValueEx=lambda key, name, _zero, _kind, value: key[0].update({(key[1], name): value}),
        QueryInfoKey=lambda key: (len(inside(key)), 0, 0),
        EnumKey=lambda key, index: inside(key)[index],
    )


def _pywin32():
    con = _module(
        "win32con",
        DI_NORMAL=3,
        IMAGE_ICON=1,
        LR_LOADFROMFILE=16,
        MF_SEPARATOR=2048,
        MF_STRING=0,
        SM_CXSMICON=49,
        SW_RESTORE=9,
        TPM_LEFTALIGN=0,
        TPM_RIGHTBUTTON=2,
        WM_CLOSE=16,
        WM_COMMAND=273,
        WM_DESTROY=2,
        WM_LBUTTONUP=514,
        WM_NULL=0,
        WM_RBUTTONUP=517,
    )
    api = MagicMock(name="win32api")
    api.MonitorFromPoint.return_value = 1
    api.GetMonitorInfo.return_value = {"Work": (0, 0, 1600, 1000)}
    api.GetSystemMetrics.return_value = 16
    api.GetLastError.side_effect = lambda: PC.last_error
    sys.modules["win32api"] = api

    def create_mutex(_security, _owned, name):
        PC.last_error = 183 if PC.mutexes.get(name) else 0
        PC.mutexes[name] = PC.mutexes.get(name, 0) + 1

        def close():
            PC.mutexes[name] -= 1

        return types.SimpleNamespace(Close=close)

    _module("win32event", CreateMutex=create_mutex)
    _module("win32process", GetWindowThreadProcessId=lambda window: (0, PC.windows[window]["pid"]))

    # windows, and the messages that the tray icon lives on
    gui = MagicMock(name="win32gui")
    gui.NIF_MESSAGE, gui.NIF_ICON, gui.NIF_TIP = 1, 2, 4
    gui.NIM_ADD, gui.NIM_DELETE = 0, 2
    gui.WNDCLASS = types.SimpleNamespace
    gui.RegisterWindowMessage.return_value = 0xC000
    gui.ExtractIconEx.return_value = ([], [])
    gui.GetCursorPos.return_value = (5, 5)
    gui.SendMessageTimeout.side_effect = OSError("no icon")
    kinds = {}

    def register(kind):
        kinds[kind.lpszClassName] = kind.lpfnWndProc

    def create_window(kind, title, *_):
        PC.windows[77] = {"title": title, "kind": kind, "pid": 0}
        return 77

    def pump():
        handlers = kinds["RemixerTray"]
        while True:
            message, wide, long = PC.message.get()
            if message is None:
                PC.windows.pop(77, None)
                return
            if message == con.WM_CLOSE:
                message = con.WM_DESTROY
            if message in handlers:
                handlers[message](77, message, wide, long)

    gui.RegisterClass.side_effect = register
    gui.CreateWindow.side_effect = create_window
    gui.PumpMessages.side_effect = pump
    gui.PostMessage.side_effect = lambda _w, message, wide, long: PC.message.put(
        (message, wide, long)
    )
    gui.PostQuitMessage.side_effect = lambda _code: PC.message.put((None, 0, 0))
    gui.Shell_NotifyIcon.side_effect = lambda action, _data: PC.tray.append(action)
    gui.GetForegroundWindow.side_effect = lambda: PC.front
    gui.SetForegroundWindow.side_effect = lambda window: setattr(PC, "front", window)
    gui.GetWindowText.side_effect = lambda w: PC.windows.get(w, {}).get("title", "")
    gui.IsWindowVisible.return_value = True
    gui.IsIconic.return_value = False
    gui.EnumWindows.side_effect = lambda check, extra: [check(w, extra) for w in list(PC.windows)]
    gui.EnumChildWindows.side_effect = lambda _w, check, extra: None
    gui.FindWindow.side_effect = lambda kind, title: next(
        (
            w
            for w, about in PC.windows.items()
            if about.get("kind") == kind and title in (None, about["title"])
        ),
        0,
    )
    sys.modules["win32gui"] = gui


def _pycaw():
    def of(flow):
        return PC.mics if flow == 1 else PC.speakers

    def listing():
        return types.SimpleNamespace(
            GetDefaultAudioEndpoint=lambda flow, _role: of(flow)[0],
            EnumAudioEndpoints=lambda flow, _state: types.SimpleNamespace(
                GetCount=lambda: len(of(flow)), Item=lambda i: of(flow)[i]
            ),
        )

    def set_default(device_id, roles):
        for devices in (PC.speakers, PC.mics):
            devices.sort(key=lambda device: device.id != device_id)

    def microphone():
        if not PC.mics:
            raise OSError("no microphone")
        return PC.mics[0]

    kind = types.SimpleNamespace
    _module(
        "pycaw.constants",
        DEVICE_STATE=kind(ACTIVE=kind(value=1)),
        EDataFlow=kind(eRender=kind(value=0), eCapture=kind(value=1)),
        ERole=kind(
            eConsole=kind(value=0), eMultimedia=kind(value=1), eCommunications=kind(value=2)
        ),
    )
    _module(
        "pycaw.pycaw",
        AudioSession=lambda control: control,
        AudioUtilities=kind(
            GetDeviceEnumerator=listing,
            GetSpeakers=lambda: PC.usual,
            GetMicrophone=microphone,
            CreateDevice=lambda device: device,
            GetAllDevices=lambda flow, _state: list(of(flow)),
            SetDefaultDevice=set_default,
        ),
        IAudioMeterInformation=kind(_iid_="meter"),
        IAudioSessionControl2=kind(_iid_="control"),
        IAudioSessionManager2=kind(_iid_="sessions"),
    )
    _module("pycaw")


def _winrt():
    async def request():
        songs = list(PC.songs)
        return types.SimpleNamespace(
            get_sessions=lambda: list(PC.songs),
            get_current_session=lambda: next(iter(PC.songs or songs), None),
        )

    for name in ("winrt", "winrt.windows", "winrt.windows.media", "winrt.windows.storage"):
        _module(name)
    _module("winrt.windows.foundation", collections=None)
    _module(
        "winrt.windows.media.control",
        GlobalSystemMediaTransportControlsSessionManager=types.SimpleNamespace(
            request_async=request
        ),
        GlobalSystemMediaTransportControlsSessionPlaybackStatus=types.SimpleNamespace(
            PLAYING="playing"
        ),
    )
    _module(
        "winrt.windows.storage.streams",
        Buffer=lambda size: size,
        InputStreamOptions=types.SimpleNamespace(READ_AHEAD=2),
    )


class _Library:
    """A DLL whose functions exist but do nothing, unless they are given here."""

    def __init__(self, **functions):
        self.__dict__.update(functions)

    def __getattr__(self, name):
        made = MagicMock(name=name, return_value=0)
        self.__dict__[name] = made
        return made


def _function(action):
    return MagicMock(side_effect=action)  # it also takes the argtypes that Remixer sets


def _library(name, **_options):
    if name == "kernel32":
        return _Library(CreateFileW=_function(lambda *_: 5))
    if name == "cfgmgr32":

        def path_size(size, *_):
            size._obj.value = 20
            return 0

        def path(_kind, _where, buffer, *_):
            buffer.value = "usb"
            return 0

        return _Library(
            CM_Locate_DevNodeW=_function(lambda *_: 0 if PC.controller else 13),
            CM_Get_Device_Interface_List_SizeW=_function(path_size),
            CM_Get_Device_Interface_ListW=_function(path),
        )
    if name == "winusb":
        controller = PC.controller

        def read(_port, _pipe, data, _room, size, _overlapped):
            packet = controller.said.get()
            if packet is None:
                return 0
            data[: len(packet)] = packet
            size._obj.value = len(packet)
            return 1

        def write(_port, _pipe, packet, *_):
            controller.heard.append(bytes(packet))
            return 1

        return _Library(
            WinUsb_Initialize=_function(lambda *_: 1),
            WinUsb_ReadPipe=_function(read),
            WinUsb_WritePipe=_function(write),
            WinUsb_AbortPipe=_function(lambda *_: controller.said.put(None)),
        )
    return _Library()


def _windll():
    windll = MagicMock(name="windll")
    windll.user32.GetAsyncKeyState.side_effect = lambda key: 0x8000 if key in PC.keys_down else 0
    windll.combase.WindowsCreateString.return_value = 0
    windll.combase.RoGetActivationFactory.return_value = -1  # no per-app outputs here
    windll.shlwapi.SHLoadIndirectString.return_value = 1
    return windll


def install():
    """Must run before anything of Remixer is imported. Returns a function that gives ctypes back
    to everyone else once Remixer has been imported, which matters on a real Windows."""
    before = {name: getattr(ctypes, name, None) for name in ("windll", "WinDLL", "get_last_error")}
    _registry()
    _pywin32()
    _pycaw()
    _winrt()
    _module("comtypes", CLSCTX_ALL=23)
    sys.modules["sounddevice"] = None  # not installed
    ctypes.WinDLL, ctypes.get_last_error = _library, lambda: 0
    if not hasattr(ctypes, "WINFUNCTYPE"):
        ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE
    ctypes.windll = _windll()
    psutil.Process = lambda pid=None: PC.processes[pid]
    return lambda: ctypes.__dict__.update(before)
