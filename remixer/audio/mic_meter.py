"""The level of the microphone."""

from array import array

try:
    import sounddevice as sd
except (ImportError, OSError):
    sd = None


class MicMeter:
    """Windows only meters a mic while something is listening, so listen for the level."""

    available = sd is not None

    def __init__(self):
        self.stream, self.device, self.peak = None, None, 0

    def follow(self, device_id, wanted):
        if not sd or (device_id if wanted else None) == self.device:
            return
        if self.stream:
            self.stream.close()
        self.stream, self.peak, self.device = None, 0, device_id if wanted else None
        if not wanted:
            return
        try:
            sd._terminate()  # re-read devices in case the default changed
            sd._initialize()
            self.stream = sd.RawInputStream(
                channels=1,
                dtype="int16",
                callback=self.hear,
                samplerate=sd.query_devices(kind="input")["default_samplerate"],
            )
            self.stream.start()
        except Exception as error:
            print("Mic meter can't open the mic:", error)

    def hear(self, data, *_):
        samples = array("h", bytes(data))
        self.peak = max(map(abs, samples), default=0) / 32768

    def GetPeakValue(self):
        return self.peak
