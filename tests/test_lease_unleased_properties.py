"""Properties of the locks an unleased start takes.

For any set of output directories, holders and waiting choice, a start either
holds only shared locks on the trees it reaches or keeps nothing, and leaves no
descriptor behind.
"""

import contextlib
import datetime as dt
import fcntl
import os
import tempfile
from pathlib import Path
from unittest import mock

from fault_support import open_descriptors
from hypothesis import given, settings
from hypothesis import strategies as st
from lease_arrangement import exclusive_is_refused

from rust_cleanup import lease_unleased
from rust_cleanup.lease_lock_targets import Workload, lock_targets
from rust_cleanup.lease_refusal import RefusalClass
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.lease_unleased import UnleasedStart
from rust_cleanup.lease_unleased_locks import hold_reachable_locks
from rust_cleanup.reclaim import LeaseStatus

_HOLDERS = st.sampled_from([None, fcntl.LOCK_SH, fcntl.LOCK_EX])
_NAMES = st.sampled_from(["a", "b", "a/nested", "c"])


@st.composite
def _commands(draw: st.DrawFn) -> list[str]:
    """Draw a command naming some output directories, possibly unresolvably.

    Returns
    -------
    list[str]
        Command words.
    """
    words = ["cargo", "build"]
    words.extend(
        f"{option}={draw(_NAMES)}"
        for option in ("--target-dir", "--build-dir")
        if draw(st.booleans())
    )
    if draw(st.booleans()):
        words += ["--config", "a=b"]
    return words


def _hold(lock: Path, operation: int) -> int:
    """Hold ``operation`` on ``lock`` through an independent descriptor.

    Returns
    -------
    int
        The holding descriptor.
    """
    descriptor = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(descriptor, operation)
    return descriptor


def _assert_never_started(root: Path, registry: Path, workload: Workload) -> None:
    """Check that a busy tree stops the start before the workload."""
    start = UnleasedStart(
        journal=root / "log",
        workload=workload,
        registry_directory=registry,
        wait=False,
        now=lambda: dt.datetime.now(dt.UTC),
    )
    with (
        contextlib.chdir(root),
        mock.patch.object(lease_unleased, "start_workload") as started,
    ):
        status = lease_unleased.start_unleased(
            start, RefusalClass.UNRESOLVED, "why", refused_status=2
        )

    assert status == 2, "a busy tree did not refuse"
    started.assert_not_called()
    assert not start.journal.exists(), "a refused start was journalled"


# Each example does real file work, so wall-clock deadlines would only flake.
@settings(deadline=None, max_examples=60)
@given(command=_commands(), data=st.data(), wait=st.booleans())
def test_a_start_holds_shared_locks_or_nothing(
    command: list[str], data: st.DataObject, *, wait: bool
) -> None:
    """``BUSY`` keeps nothing; ``ACQUIRED`` holds every reachable tree shared."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        registry = root / "registry"
        registry.mkdir(mode=0o700)
        workload = Workload(command, {}, root)
        with contextlib.chdir(root):
            locks = [registry / f"{digest(p)}.lock" for p in lock_targets(workload)]
            # A waiting caller would block on an exclusive holder for ever.
            holders = [
                data.draw(_HOLDERS.filter(lambda h: not (wait and h == fcntl.LOCK_EX)))
                for _ in locks
            ]
            foreign = [
                _hold(lock, operation)
                for lock, operation in zip(locks, holders, strict=True)
                if operation is not None
            ]
            before = open_descriptors()
            held = hold_reachable_locks(registry, workload, wait=wait)

        try:
            if fcntl.LOCK_EX in holders:
                assert held.status is LeaseStatus.BUSY, "a held tree was passed over"
                assert not held.descriptors, "a busy result kept a lock"
                assert open_descriptors() == before, "a descriptor leaked"
                _assert_never_started(root, registry, workload)
            else:
                assert held.status is LeaseStatus.ACQUIRED, held.reason
                assert len(held.descriptors) == len(locks), "a tree is not held"
                assert all(map(exclusive_is_refused, locks)), "a tree is unlocked"
        finally:
            for descriptor in (*held.descriptors, *foreign):
                os.close(descriptor)

        assert not any(map(exclusive_is_refused, locks)), "a lock was left behind"
