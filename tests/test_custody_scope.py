"""Generate scope histories at the custody release boundary.

Only a normal return from the wait loop permits the custodian to remove
pending links. A failed read must unwind before that removal.
"""

import dataclasses as dc
import errno

import hypothesis as hyp
import pytest
from hypothesis import strategies as st

from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_scope import _wait_for_empty


@hyp.given(
    st.lists(st.sampled_from([b"populated 1\n", b"unknown\n", None]), max_size=32),
    st.sampled_from([b"populated 0\n", b"removed"]),
)
def test_only_empty_scope_permits_release(
    history: list[bytes | None], empty: bytes
) -> None:
    """Require verified emptiness or propagate the first kernel read failure."""
    observations = iter([*history, empty])
    waits: list[float] = []
    reports: list[str] = []

    def read_events(descriptor: int) -> bytes:
        """Read the next observation through the original scope handle.

        Returns
        -------
        bytes
            The next readable cgroup record.

        Raises
        ------
        OSError
            On a simulated read failure or removal of the scope.
        """
        assert descriptor == 31, "poll the original scope handle"
        record = next(observations)
        if record is None:
            raise OSError(errno.EIO, "read failed")
        if record == b"removed":
            raise OSError(errno.ENODEV, "original cgroup removed")
        return record

    kernel = dc.replace(
        KERNEL, read_events=read_events, sleep=waits.append, report=reports.append
    )
    if None in history:
        with pytest.raises(OSError, match="read failed"):
            _wait_for_empty(31, kernel)
        live = history[: history.index(None)]
        assert list(observations) == [*history[len(live) + 1 :], empty], (
            "failed reads must not consume later evidence of emptiness"
        )
    else:
        _wait_for_empty(31, kernel)
        live = history
        assert not list(observations), "release requires an empty observation"
    assert len(waits) == len(live), "retain custody for every non-empty observation"
    assert reports == (["scope-unknown"] if b"unknown\n" in live else []), (
        "report uncertainty once per wait"
    )
