"""The USB connection to an AlphaTrack."""

import threading
from ctypes import (
    WinDLL,
    byref,
    c_uint8,
    c_uint32,
    c_void_p,
    c_wchar_p,
    create_string_buffer,
    get_last_error,
)

SCREEN = bytes.fromhex("f0 00 01 40 20 00")  # how a message for the screen starts


class TrackLink:
    """Talks to the AlphaTrack straight over USB, through WinUSB.

    The rest of Remixer uses the messages in Frontier's "AlphaTrack Native Mode MIDI Interface
    Description", and they are translated here to what goes down the cable. To it go
    [0, 0, light, on], [0, 1, part of the screen, 4 letters] and [0, 2, fader high, low]. From it
    come 12 bytes: 0, state, 4 of buttons, fader high, low, 3 knobs and the touch strip."""

    HEAR, SPEAK = 0x81, 0x02
    # the note for each button, in the order of their bits
    BUTTONS = bytes.fromhex("5b5f5c5e5d46325756581039363837084a2a2b2900222c2120747b78797a6867")
    LIGHTS = {
        0x2C: 0,
        0x58: 1,
        0x37: 2,
        0x29: 3,
        0x57: 4,
        0x36: 5,
        0x2A: 6,
        0x46: 9,
        0x10: 10,
        0x08: 11,
        0x00: 12,
        0x4E: 13,
        0x4B: 14,
        0x73: 15,
        0x4A: 16,
        0x39: 17,
        0x5F: 18,
        0x32: 19,
        0x2B: 20,
        0x38: 21,
        0x56: 22,
    }

    def __init__(self, path, heard, orders):
        self.heard, self.orders, self.gone, self.closing = heard, orders, False, False
        self.awake, self.state = True, None
        self.buttons, self.place, self.strip = 0, None, None
        self.letters = bytearray(b" " * 32)
        self.system = WinDLL("kernel32", use_last_error=True)
        self.system.CreateFileW.argtypes = [
            c_wchar_p,
            c_uint32,
            c_uint32,
            c_void_p,
            c_uint32,
            c_uint32,
            c_void_p,
        ]
        self.system.CreateFileW.restype = c_void_p
        self.system.CloseHandle.argtypes = [c_void_p]
        self.usb = usb = WinDLL("winusb", use_last_error=True)
        usb.WinUsb_Initialize.argtypes = [c_void_p, c_void_p]
        usb.WinUsb_Free.argtypes = [c_void_p]
        usb.WinUsb_AbortPipe.argtypes = [c_void_p, c_uint8]
        usb.WinUsb_SetPipePolicy.argtypes = [c_void_p, c_uint8, c_uint32, c_uint32, c_void_p]
        usb.WinUsb_ReadPipe.argtypes = usb.WinUsb_WritePipe.argtypes = [
            c_void_p,
            c_uint8,
            c_void_p,
            c_uint32,
            c_void_p,
            c_void_p,
        ]
        # read and write, shared, must exist already, able to do both at once
        self.file = self.system.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000080, None)
        if self.file in (None, c_void_p(-1).value):
            raise OSError(get_last_error(), "could not open it")
        self.port = c_void_p()
        if not usb.WinUsb_Initialize(self.file, byref(self.port)):
            error = get_last_error()
            self.system.CloseHandle(self.file)
            raise OSError(error, "WinUSB could not open it")
        # 3 = give up on sending after this many milliseconds
        usb.WinUsb_SetPipePolicy(self.port, self.SPEAK, 3, 4, byref(c_uint32(400)))
        self.reader = threading.Thread(target=self.listen, daemon=True)

    def listen(self):
        """Its own thread, asleep until the controller has something to say."""
        data, size = create_string_buffer(64), c_uint32()
        while not self.closing and self.usb.WinUsb_ReadPipe(
            self.port, self.HEAR, data, 64, byref(size), None
        ):
            if size.value >= 12:
                self.hear(data.raw[:12])
        if not self.closing:
            self.gone = True
            self.orders.put(b"")

    def hear(self, packet):
        state, before, self.state = packet[1], self.state, packet[1]
        if state == 0xFF:  # not ready, or busy with its own settings
            self.awake = False
            return
        if not self.awake or (state == 1 and before != 1):
            self.awake = True
            self.renew()
        say = lambda a, b, c: self.heard.append(a | b << 8 | c << 16)
        buttons = int.from_bytes(packet[2:6], "little")
        changed, self.buttons = buttons ^ self.buttons, buttons
        # a touch comes before the fader's move and letting go after it
        for down in (True, False):
            for bit, note in enumerate(self.BUTTONS):
                if changed >> bit & 1 and bool(buttons >> bit & 1) == down:
                    say(0x90, note, 127 if down else 0)
            place = (packet[6] << 8 | packet[7]) >> 6
            if down and place != self.place:
                self.place = place
                say(0xE0, (place & 7) << 4, place >> 3)
            # without a finger on it (bits 25 and 26), the strip's place means nothing
            strip = packet[11] >> 1 if buttons >> 25 & 3 else None
            if down and strip != self.strip:
                self.strip = strip
                if strip is not None:
                    say(0xE9, 0, strip)
        for knob, ticks in enumerate(packet[8:11]):
            if ticks:
                say(0xB0, 0x10 + knob, min(ticks, 63) if ticks < 128 else 64 | min(256 - ticks, 63))

    def write(self, message):
        """False when it has gone."""
        for packet in self.translate(message) if message else ():
            if not self.awake or self.gone:
                break
            size = c_uint32()
            if not self.usb.WinUsb_WritePipe(
                self.port, self.SPEAK, packet, len(packet), byref(size), None
            ):
                if get_last_error() != 121:
                    return False
                self.awake = False  # too slow: wait until it says something
        return not self.gone

    def translate(self, message):
        kind, one, two = message[:3]
        if kind == 0x90 and one in self.LIGHTS:
            return [bytes((0, 0, self.LIGHTS[one], two > 0))]
        if kind == 0xE0:
            place = (two << 3 | one >> 4) << 6
            return [bytes((0, 2, place >> 8, place & 255))]
        if message.startswith(SCREEN):
            start, text = message[6], message[7:-1]
            self.letters[start : start + len(text)] = text
            return [
                bytes((0, 1, part)) + self.letters[part * 4 : part * 4 + 4]
                for part in range(start // 4, (start + len(text) + 3) // 4)
            ]
        return []

    def close(self):
        self.closing = True
        for _ in range(20):
            if not self.reader.is_alive():
                break
            self.usb.WinUsb_AbortPipe(self.port, self.HEAR)
            self.reader.join(0.02)
        self.usb.WinUsb_Free(self.port)
        self.system.CloseHandle(self.file)
