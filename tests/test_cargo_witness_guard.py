"""Real Cargo waits for the production profile guard."""

from pathlib import PurePosixPath

import cargo_witness_support as support
import pytest
from cargo_witness_profile import snapshot

from rust_cleanup.profile_guard import profile_guard

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]


@support.ROWS
def test_a_build_waits_while_the_guard_is_held(row: dict) -> None:
    """It writes nothing until the block ends, and then builds."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        crate.edit()
        profile = crate.profile()
        before = snapshot(profile)

        with profile_guard(crate.path / "target", PurePosixPath("debug")) as outcome:
            assert outcome.held is not None, outcome.reason
            process = crate.start(["build"])
            try:
                waited, output = support.read_until_waiting(process)
                during = snapshot(profile)
                current = outcome.held.current()
            except BaseException:
                support._stop(process)
                raise
        try:
            output += process.communicate(timeout=support.DEADLINE_SECONDS)[0]
        finally:
            support._stop(process)

        assert waited, output
        assert during == before, support.advice(row["cargo"])
        assert current, "a waiting build changed the lock set"
        assert process.returncode == 0, output
        assert snapshot(profile) != before, "the build wrote nothing afterwards"
