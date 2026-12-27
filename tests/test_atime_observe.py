"""An observation is judged against the time it is given, not the clock."""

import os
import typing as typ

import atime_support as atime

from rust_cleanup import artefact_contracts as contracts

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_recency_is_judged_from_the_given_time(tmp_path: Path) -> None:
    """A file read a day before ``now`` is recent, however long ago that was."""
    now = 1_000_000_000.0
    day = contracts.SECONDS_PER_DAY
    unit = tmp_path / "debug/.fingerprint/probe-0123456789abcdef"
    unit.mkdir(parents=True)
    for name in ("lib-probe", "lib-probe.json", "dep-lib-probe"):
        (unit / name).write_bytes(b"x")
        os.utime(unit / name, (now - 10 * day, now - 10 * day))
    os.utime(unit, (now - 10 * day, now - 10 * day))
    os.utime(unit / "lib-probe", (now - day, now - 10 * day))

    seen = atime.observe(tmp_path, now)

    assert seen["atime"] == ["debug/lib-probe/lib-probe"], seen
    assert seen["mtime"] == [], seen
    assert seen["upstream_keeps"], seen
    assert seen["ours_keeps"], seen
