import ast
import pathlib

import pytest

import remixer
from remixer import theme
from remixer.storage import DEFAULTS

LIVE = set(theme.THEMES["Near black"]) | {
    *("ACCENT", "MEDIA", "MEDIA_SOFT", "MEDIA_HOVER", "MEDIA_PRESS", "MASTER", "GREEN", "RED"),
    *("FAMILY", "FONT", "SMALL"),
}


def test_mix():
    assert theme.mix("#ffffff", "#000000", 0.5) == "#808080"
    assert theme.mix("#123456", "#ffffff", 1) == "#123456"


def test_contrast_and_text():
    assert theme.contrast("#000000", "#ffffff") == pytest.approx(21)
    assert theme.text_on("#f2cf63") == "#08090b"
    assert theme.text_on("#1a7b4a") == "#ffffff"


@pytest.mark.parametrize("name", theme.THEMES)
def test_text_can_be_read_in_every_theme(name):
    theme.apply_theme({**DEFAULTS, "theme": name})
    assert theme.contrast(theme.TEXT, theme.BG) > 7
    assert theme.contrast(theme.TEXT, theme.CARD) > 7


def test_an_unknown_theme_falls_back():
    theme.apply_theme({**DEFAULTS, "theme": "Gone"})
    assert theme.BG == theme.THEMES["Near black"]["BG"]


def test_nobody_keeps_a_copy_of_a_live_colour():
    """`from theme import BG` would freeze that colour, and changing the theme would miss it."""
    for path in pathlib.Path(remixer.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("theme"):
                assert not LIVE & {name.name for name in node.names}, path
