"""Pin the adapter's launch authorization to durable custody.

A real control socket carries the events descriptor and the acknowledgement.
Observe the peer from inside the publication operations so scheduling cannot
hide a premature acknowledgement.
"""

import contextlib
import dataclasses as dc
import os
import select
import socket
import typing as typ

import pytest
from fault_support import fail_with_os_error
from test_lease_custody import _assert_released, _fixture_scope
from test_lease_workflow_support import BARRIER_TIMEOUT

from rust_cleanup import lease_custody
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_process import PROCESS
from rust_cleanup.custody_protocol import offer_kind
from rust_cleanup.lease_launcher import main
from rust_cleanup.lease_preflight import inspect_preflight

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.custody_environment import CustodyEnvironment
    from rust_cleanup.lease_registry import LeaseRegistry


def _observe_publication(
    events: Path,
    peer: socket.socket,
    failure: str | None,
    cleanup: contextlib.ExitStack,
) -> CustodyEnvironment:
    """Observe the wire before each publication step and own the received right.

    Returns
    -------
    CustodyEnvironment
        Real kernel operations with the selected failure at a publication boundary.
    """
    kernel = _fixture_scope(events)

    def link(source: Path, target: Path) -> None:
        """Check the wire before the first link can protect the writer."""
        assert not select.select([peer], [], [], 0)[0], "armed before link"
        if failure == "link":
            fail_with_os_error("fixture link")()
        KERNEL.link(source, target)

    def sync(directory: Path) -> None:
        """Publication is incomplete until the directory is synchronized."""
        assert not select.select([peer], [], [], 0)[0], "armed before sync"
        if failure == "sync":
            fail_with_os_error("fixture sync")()
        KERNEL.sync_directory(directory)

    def readlink(descriptor: int) -> Path:
        """Track the events right transferred to the in-process custodian.

        Returns
        -------
        Path
            The fixture scope path or original lock path.
        """
        if os.path.samestat(os.fstat(descriptor), events.stat()):
            cleanup.callback(os.close, descriptor)
        return kernel.readlink(descriptor)

    return dc.replace(
        kernel,
        link=link,
        sync_directory=sync,
        readlink=readlink,
        sleep=fail_with_os_error("unexpected wait before acknowledgement"),
    )


@pytest.mark.parametrize("failure", [None, "link", "sync"])
def test_arm_requires_a_durable_fence(
    custody_target: tuple[LeaseRegistry, Path], failure: str | None
) -> None:
    """Withhold permission until publication succeeds and unwind every refusal."""
    registry, tree = custody_target
    events = tree.parent / "cgroup.events"
    events.write_bytes(b"populated 1\n")
    messages: list[str] = []
    control, peer = socket.socketpair()

    def report(category: str) -> None:
        """Check the published link while the writer is still live."""
        messages.append(category)
        if category == "armed":
            assert peer.recv(10) == b"armed", "the adapter can now start"
            assert len(list(registry.directory.glob("*.pending"))) == 1, (
                "one pending link must cover the writer at acknowledgement"
            )
            events.write_bytes(b"populated 0\n")

    with peer, contextlib.ExitStack() as cleanup:
        peer.settimeout(BARRIER_TIMEOUT)
        _, lease = registry.acquire_shared(tree)
        assert lease is not None, "the producer must own the lock"
        with lease, control, events.open("rb") as stream:
            socket.send_fds(peer, [b"arm"], [stream.fileno()])

            process = dc.replace(
                PROCESS,
                kernel=_observe_publication(events, peer, failure, cleanup),
                report=report,
            )
            expected = (
                pytest.raises(OSError, match="fixture")
                if failure
                else contextlib.nullcontext()
            )
            with expected:
                lease_custody._watch(
                    control, registry.directory, lease.descriptors, process
                )
        assert peer.recv(10) == b"", "no extra or unauthorized acknowledgement"
    assert ("fence-failed" if failure else "armed") in messages, "report the outcome"
    assert not list(registry.directory.glob("*.pending")), "no abandoned links"
    _assert_released(registry, tree)


def test_unknown_handoff_version_is_a_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Reject an unsupported adapter before workload preparation."""
    with pytest.raises(SystemExit) as caught:
        main(["--lease-handoff", "v2", "--print-units", "--", "cargo", "build"])
    assert caught.value.code == 2, "unsupported versions fail argument parsing"
    assert "v2" in capsys.readouterr().err, "identify the unsupported version"


def test_non_strict_preflight_accepts_fallback() -> None:
    """The ordinary launcher can still opt into unleased fallback."""
    assert (
        inspect_preflight(
            offer_kind({}), marker_collision=False, strict=False, fallback=True
        )
        is None
    ), "only strict handoff forbids fallback on a clean environment"
