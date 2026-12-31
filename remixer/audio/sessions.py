"""The apps that make sound, on every output."""

from comtypes import CLSCTX_ALL
from pycaw.constants import DEVICE_STATE, EDataFlow, ERole
from pycaw.pycaw import (
    AudioSession,
    AudioUtilities,
    IAudioMeterInformation,
    IAudioSessionControl2,
    IAudioSessionManager2,
)

from ..desktop import session_label
from .programs import program


class App:
    """One app and all its sounds. The lists run side by side, one entry for each sound."""

    def __init__(self, path):
        self.path, self.found, self.pids = path, [], set()

    def settle(self, default, before):
        """Decide which output the app is on, and put its sounds there first."""
        places = [place for place, *_ in self.found]
        playing = [place for place, active, *_ in self.found if active]
        # an app that moved can leave a silent sound behind on its old output
        choices = playing or places
        self.device = next((place for place in (before, default) if place in choices), choices[0])
        self.found.sort(key=lambda sound: sound[0] != self.device)
        self.devices, _, self.volumes, self.meters, self.keys = map(list, zip(*self.found))


def sounds():
    """Yields (output id, sound) for every output that is plugged in, the usual one first."""
    listing = AudioUtilities.GetDeviceEnumerator()
    usual = listing.GetDefaultAudioEndpoint(EDataFlow.eRender.value, ERole.eMultimedia.value)
    usual_id = usual.GetId()
    found = listing.EnumAudioEndpoints(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    others = [found.Item(i) for i in range(found.GetCount())]
    for device in [usual, *(d for d in others if d.GetId() != usual_id)]:
        try:
            place = device.GetId()
            manager = device.Activate(IAudioSessionManager2._iid_, CLSCTX_ALL, None)
            listed = manager.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            controls = [listed.GetSession(i) for i in range(listed.GetCount())]
        except Exception as error:  # unplugged while we were reading it
            print("Could not read an output:", error)
            continue
        for control in controls:
            try:
                yield place, AudioSession(control.QueryInterface(IAudioSessionControl2))
            except Exception:
                pass  # the app has just closed


def app_sessions(default, before):
    """{name: App}. `default` is the usual output, `before` where each app was last time."""
    apps = {}
    for place, session in sounds():
        try:
            state = session.State
            if state == 2:  # expired
                continue
            process, name, path = session.Process, "System sounds", None
            if process:
                name, path = program(process)
                if name == "Svchost":
                    name = session_label(session.DisplayName) or "Device playthrough"
                    path, process = session.IconPath or None, None
            label = (session.DisplayName or "").lower()
            if not session.Process or name == "Taskhostw" or label.endswith("audiosrv.dll,-202"):
                name, path, process = "System sounds", session.IconPath or None, None
            if not process and place != default:
                continue  # Windows keeps its own sounds on every output; one set is enough
            meter = session._ctl.QueryInterface(IAudioMeterInformation)
            sound = (
                place,
                state == 1,
                session.SimpleAudioVolume,
                meter,
                session.InstanceIdentifier,
            )
            app = apps.setdefault(name, App(path))
            app.found.append(sound)
            if process:
                app.pids.add(process.pid)
        except Exception:
            pass  # the app closed while we were reading it
    for name, app in apps.items():
        app.settle(default, before.get(name))
    return apps
