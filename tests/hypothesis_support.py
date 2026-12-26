"""Run every property test without Hypothesis's per-example deadline.

Hypothesis fails an example that takes more than 200 ms, which on a loaded
machine measures the load and not the code. ``conftest.py`` lists this module
as a plugin, so the profile is in force before any test module applies
``@settings``. pytest's time limit still stops an example that hangs.
"""

from hypothesis import settings

PROFILE = "rust-cleanup"

# With no parent named, a profile takes its other settings from the one in
# force, which keeps what Hypothesis's own "ci" profile sets on a CI host.
settings.register_profile(PROFILE, deadline=None)
settings.load_profile(PROFILE)
