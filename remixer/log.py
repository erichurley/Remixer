"""The log file of the packaged app."""

from datetime import datetime


class Log:
    """The packaged app has no console, so messages go to a small file, without repeats."""

    def __init__(self, path):
        self.file = open(path, "w", encoding="utf-8", buffering=1)
        self.seen, self.part = set(), ""

    def write(self, text):
        *lines, self.part = (self.part + text).split("\n")
        for line in lines:
            if line.strip() and line not in self.seen and len(self.seen) < 500:
                self.seen.add(line)
                self.file.write(f"{datetime.now():%H:%M:%S}  {line}\n")
        return len(text)

    def flush(self):
        pass
