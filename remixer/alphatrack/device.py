"""Finding an AlphaTrack and staying connected to it."""

import os
import queue
import threading
import uuid
import winreg
from collections import deque
from ctypes import (
    WinDLL,
    byref,
    c_uint32,
    c_wchar_p,
    create_string_buffer,
    create_unicode_buffer,
    windll,
)

from .link import TrackLink


class AlphaTrack:
    """Finds a Frontier Design AlphaTrack, a desk controller with one motorised fader, and passes
    messages to and from it.

    Windows 11 blocks Frontier's own driver, so it is used through WinUSB, which is part of
    Windows. A small thread looks for it and does all the sending, so a slow or unplugged
    controller can't hold up the mixer."""

    USB = r"SYSTEM\CurrentControlSet\Enum\USB\VID_165B&PID_FAD1"
    # the name Remixer finds it by, then ones that Windows may have given it already
    NAME = "{43e4c114-48b8-4126-99a5-4cc4ecb73ee1}"
    NAMES = (
        NAME,
        "{dee824ef-729b-4a0e-9c14-b7117d33a817}",
        "{a5dcbf10-6530-11d2-901f-00c04fb951ed}",
    )

    def __init__(self):
        self.heard, self.orders, self.thread = deque(), None, None
        self.connected, self.session, self.status = False, 0, ""
        self.need, self.lost = "", False  # the button to show in Settings, if any

    def switch(self, on):
        if on and not self.orders:
            self.orders, self.status = queue.SimpleQueue(), "Looking for it…"
            self.thread = threading.Thread(target=self.run, args=(self.orders,), daemon=True)
            self.thread.start()
        elif not on and self.orders:
            self.orders.put(None)
            self.orders, self.status, self.need = None, "", ""

    def send(self, message):
        if self.connected and self.orders:
            self.orders.put(bytes(message))

    def set_up(self):
        """The one-time steps in Settings. Windows asks before anything changes."""
        if self.need == "Device Manager":
            os.startfile("devmgmt.msc")
            return
        device = self.device()
        if device and '"' not in device["id"]:
            key = rf"HKLM\SYSTEM\CurrentControlSet\Enum\{device['id']}\Device Parameters"
            windll.shell32.ShellExecuteW(
                None,
                "runas",
                os.path.expandvars(r"%SystemRoot%\System32\reg.exe"),
                f'add "{key}" /v DeviceInterfaceGUIDs /t REG_MULTI_SZ /d {self.NAME} /f',
                None,
                0,
            )

    # --- everything below runs in the thread ---
    def run(self, orders):
        try:
            while self.serve(orders):
                pass
        except Exception as error:
            self.connected, self.status = False, "Something went wrong with it"
            print("AlphaTrack stopped:", error)

    def serve(self, orders):
        """Connect if it's there, then pass messages on. False when switched off."""
        link = None if self.lost else self.open(orders)
        self.lost = False
        try:
            while True:
                try:
                    order = orders.get(timeout=None if link else 2)
                except queue.Empty:
                    return True  # look again
                if order is None:
                    return False
                if link and not link.write(order):
                    print("AlphaTrack stopped answering")
                    self.lost, self.status = True, "Looking for it…"  # rest before trying again
                    return True
        finally:
            if link:
                self.connected = False
                link.close()

    def open(self, orders):
        """A link to it, or None, with the reason in `status`."""
        device, self.need = self.device(), ""
        if not device:
            self.status = "Not plugged in"
            return None
        if device["service"].lower() != "winusb" or device["problem"]:
            self.status = "Needs the WinUsb Device driver"
            if device["problem"] not in (0, 28):  # 28 = no driver yet
                self.status += f" (Windows says code {device['problem']})"
            self.need = "Device Manager"
            return None
        manager, error = WinDLL("cfgmgr32"), 0
        for name in dict.fromkeys([*device["names"], *self.NAMES]):
            try:
                kind = create_string_buffer(uuid.UUID(name).bytes_le, 16)
            except ValueError:
                continue
            size, where = c_uint32(), c_wchar_p(device["id"])
            if manager.CM_Get_Device_Interface_List_SizeW(byref(size), kind, where, 0):
                continue
            path = create_unicode_buffer(size.value + 1)
            if manager.CM_Get_Device_Interface_ListW(kind, where, path, size, 0) or not path.value:
                continue
            try:
                link = TrackLink(path.value, self.heard, orders)
            except OSError as problem:
                print("AlphaTrack:", problem)
                error = error or problem.errno
                continue
            self.heard.clear()
            self.session += 1
            link.renew = self.renew
            link.reader.start()
            self.connected, self.status = True, "Connected"
            print("AlphaTrack connected")
            return link
        if self.NAME not in device["names"]:
            self.status, self.need = "One step left", "Finish setup"
        elif error == 5:
            self.status = "Another program is using it"
        elif error:
            self.status = f"Windows couldn't open it (error {error})"
        else:
            self.status = "Now unplug it and plug it back in"
        return None

    def renew(self):
        """It has just woken up, so everything has to be sent again."""
        self.session += 1

    def device(self):
        """What Windows knows about the AlphaTrack that is plugged in now, or None."""
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.USB) as key:
                ports = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
        except OSError:
            return None  # never plugged into this PC
        manager = WinDLL("cfgmgr32")
        for port in ports:
            place = self.USB.split("Enum\\")[1] + "\\" + port
            node, state, problem = c_uint32(), c_uint32(), c_uint32()
            if manager.CM_Locate_DevNodeW(byref(node), c_wchar_p(place), 0):
                continue  # it was in this USB port once, but isn't now
            manager.CM_Get_DevNode_Status(byref(state), byref(problem), node, 0)
            names = self.look_up(port + r"\Device Parameters", "DeviceInterfaceGUIDs") or []
            return dict(
                id=place,
                problem=problem.value,
                service=self.look_up(port, "Service") or "",
                names=[name.lower() for name in names],
            )
        return None

    def look_up(self, key, value):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.USB + "\\" + key) as found:
                return winreg.QueryValueEx(found, value)[0]
        except OSError:
            return None
