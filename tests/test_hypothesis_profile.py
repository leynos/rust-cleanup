"""The suite's Hypothesis profile: no deadline, and nothing else changed.

The profile removes the per-example deadline and leaves the other settings
alone. ``tests/hypothesis_support.py`` registers and loads it, as a plugin that
``tests/conftest.py`` lists; these tests fail if that line goes. A slow property
is run under the profile, which passes it, and under Hypothesis's own default,
which does not. Both runs name their profile, so they hold when another is
chosen with ``--hypothesis-profile``; only the check that the suite's profile is
the active one is then left out.
"""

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


def test_the_registered_profile_has_no_deadline_and_loses_nothing() -> None:
    """Asked for by name, so it holds whichever profile a run selects."""
    # Named here, not imported: importing the plugin would register the profile
    # and hide that ``conftest.py`` had stopped doing so.
    profile = settings.get_profile("rust-cleanup")

    _slow_once(profile)
    with pytest.raises(errors.FlakyFailure):
        _slow_once(settings.get_profile("default"))
    assert settings(parent=profile, max_examples=7).deadline is None, "not inherited"
    explicit = settings(parent=profile, deadline=500).deadline
    assert explicit is not None, "an explicit deadline is lost"
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # What Hypothesis's "ci" profile sets has to survive the suite's own.
        kept = (profile.derandomize, profile.database)
        assert kept == (True, None), kept


def test_the_suites_profile_is_in_force(request: pytest.FixtureRequest) -> None:
    """Unless a run asks for another with ``--hypothesis-profile``."""
    if request.config.getoption("--hypothesis-profile") is None:
        # ``--hypothesis-verbosity`` derives a longer name from it.
        name = settings.get_current_profile_name()
        assert name.split("-with-")[0] == "rust-cleanup", name
