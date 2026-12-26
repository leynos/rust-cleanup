"""The suite's Hypothesis profile: no deadline, and nothing else changed."""

import os
import time

import pytest
from hypothesis import errors, given, settings
from hypothesis import strategies as st


def _slow_once(parent: settings | None) -> None:
    """Run a property whose first call sleeps past the 200 ms default."""
    calls: list[None] = []

    @settings(parent=parent, max_examples=1, database=None)
    @given(st.none())
    def check(_: None) -> None:
        """Sleep the first time only."""
        if not calls:
            time.sleep(0.3)
        calls.append(None)

    check()


def test_one_slow_call_fails_only_without_the_profile() -> None:
    """A loaded machine no longer fails a property."""
    _slow_once(None)
    with pytest.raises(errors.FlakyFailure):
        _slow_once(settings.get_profile("default"))


def test_the_profile_is_in_force_and_explicit_settings_still_win() -> None:
    """An option such as ``--hypothesis-verbosity`` derives a name from it."""
    name = settings.get_current_profile_name()

    # Named here, not imported: importing the plugin would load the profile and
    # hide that ``conftest.py`` had stopped doing so.
    assert name.split("-with-")[0] == "rust-cleanup", name
    assert settings(max_examples=7).deadline is None, "the profile is not inherited"
    assert settings(deadline=500).deadline is not None, "an explicit deadline is lost"
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # What Hypothesis's "ci" profile sets has to survive the suite's own.
        kept = (settings().derandomize, settings().database)
        assert kept == (True, None), kept
