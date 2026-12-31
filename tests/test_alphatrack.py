import queue
from collections import deque

import pytest

from remixer.alphatrack.link import SCREEN, TrackLink
from remixer.alphatrack.surface import screen_text

TOUCH, PLAY = 0x68, 0x5E


@pytest.fixture
def link(pc):
    pc.plug_in_alphatrack()
    link = TrackLink("usb", deque(), queue.SimpleQueue())
    link.renew = lambda: None
    return link


def packet(*notes, fader=0, knobs=(0, 0, 0), strip=0, state=1):
    buttons = sum(1 << TrackLink.BUTTONS.index(note) for note in notes)
    place = fader << 6
    return (
        bytes([0, state])
        + buttons.to_bytes(4, "little")
        + bytes([place >> 8, place & 255, *knobs, strip])
    )


def heard(link):
    found = [(m & 255, m >> 8 & 127, m >> 16 & 127) for m in link.heard]
    link.heard.clear()
    return found


def test_a_touch_is_heard_before_the_move(link):
    link.hear(packet())
    heard(link)
    link.hear(packet(TOUCH, fader=1023))
    assert heard(link) == [(0x90, TOUCH, 127), (0xE0, 0x70, 127)]
    link.hear(packet(fader=1023))
    assert heard(link) == [(0x90, TOUCH, 0)]


def test_knobs_turn_both_ways(link):
    link.hear(packet())
    heard(link)
    link.hear(packet(knobs=(2, 0, 255)))
    assert heard(link) == [(0xB0, 0x10, 2), (0xB0, 0x12, 65)]


def test_lights_fader_and_screen(link, pc):
    assert link.write(bytes((0x90, PLAY, 127)))  # it has no light of its own
    assert pc.controller.heard == []
    link.write(bytes((0x90, 0x10, 127)))
    link.write(bytes((0xE0, 0x70, 127)))
    link.write(SCREEN + bytes([16]) + b"Spotify " + b"\xf7")
    assert pc.controller.heard == [
        bytes((0, 0, TrackLink.LIGHTS[0x10], 1)),
        bytes((0, 2, 0xFF, 0xC0)),
        b"\0\1\4Spot",
        b"\0\1\5ify ",
    ]


def test_screen_text():
    assert screen_text("Beyoncé – “Halo”…") == 'Beyonce - "Halo"...'
    assert screen_text("東京") == ""
