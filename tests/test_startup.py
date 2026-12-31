import os
import sys

import pytest

from remixer import paths, startup

KEY = startup.RUN_KEY


def test_switching_it_on_and_off(pc):
    assert not startup.starts_with_windows()
    startup.start_with_windows(True)
    assert startup.startup_command().endswith(f'"{paths.LAUNCHER}"')
    startup.start_with_windows(False)
    assert not startup.starts_with_windows()


def test_it_opens_a_file_that_exists():
    assert os.path.isfile(paths.LAUNCHER)


def test_a_working_command_is_left_alone(pc):
    command = f'"{sys.executable}" "{__file__}"'
    pc.registry["user"][KEY, "Remixer"] = command
    startup.update_startup()
    assert startup.startup_command() == command


@pytest.mark.parametrize("script", ["mixer_wide.pyw", "gone.pyw"])
def test_an_outdated_command_is_repaired(pc, tmp_path, script):
    if script == "mixer_wide.pyw":  # still there, but this version replaces it
        (tmp_path / script).touch()
    pc.registry["user"][KEY, "Remixer"] = f'"{sys.executable}" "{tmp_path / script}"'
    startup.update_startup()
    assert paths.LAUNCHER in startup.startup_command()


def test_the_entry_with_the_old_name_is_replaced(pc):
    pc.registry["user"][KEY, "Mixer"] = f'"{sys.executable}"'
    startup.update_startup()
    assert list(pc.registry["user"]) == [(KEY, "Remixer")]


def test_it_stays_off(pc):
    startup.update_startup()
    assert not pc.registry["user"]
