"""Require the original worker handles even after same-number replacement."""

import contextlib
import errno
import os
import signal
import typing as typ
from unittest import mock

import managed_capability_fixture as fixture
import managed_podman_limits as limits
import managed_podman_worker as worker
import pytest
import test_managed_podman_worker as peers
from test_managed_podman import intent as intent
from test_managed_podman import task as task
from test_managed_podman_channel import connect_probe
from test_managed_podman_inventory import roster as roster
from test_managed_podman_limits import admitted as admitted
from test_managed_podman_limits import hierarchy as hierarchy
from test_managed_podman_limits import release_limits as release_limits
from test_managed_podman_session import checkout as checkout

from rust_cleanup.custody_policy import ScopePopulation

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def transition(release_limits: tuple[str, Path], slot: str) -> tuple[str, Path, str]:
    """Combine the intervention point and the handle under observation.

    Returns
    -------
    tuple
        Transition, synthetic scope and slot.
    """
    return *release_limits, slot


def _replacement_slots(
    stack: contextlib.ExitStack, pilot: worker.Worker, slot: str
) -> tuple[int, int, int]:
    """Retain the original description independently of the slot under test.

    Returns
    -------
    tuple
        Original slot, replacement and saved description for restoration.
    """
    if slot == "process":
        original = pilot.pidfd
        other = os.pidfd_open(pilot.process["pid"])
    else:
        original = pilot.boundaries[int(slot == "companion")][0]
        other = os.eventfd(0)
    stack.callback(os.close, other)
    retained = os.dup(original)
    stack.callback(os.close, retained)
    return original, other, retained


@pytest.mark.parametrize("condition", ["release", "cancel", "retire", "verify"])
@pytest.mark.parametrize("slot", ["process", "primary", "companion"])
def test_reused_number(
    checkout: Path,
    roster: tuple[Path, Path, dict],
    intent: dict,
    transition: tuple[str, Path, str],
) -> None:
    """A fresh description of even the same child cannot replace the original."""
    condition, group, slot = transition
    with (
        contextlib.ExitStack() as replacement,
        peers._attempt(checkout, roster, intent) as (case, chain),
        mock.patch.object(limits, "capacity"),
        mock.patch.object(signal, "pidfd_send_signal") as send,
        contextlib.ExitStack() as stack,
    ):

        def run() -> str:
            """Change only the original description at one transition.

            Returns
            -------
            str
                A test digest if the wrong handle is mistakenly accepted.
            """
            operation = worker.Admission(case, chain, intent["source"], "inputs")
            operation.begin()
            ticket = peers._ticket(operation, condition)
            channel, child = connect_probe(stack, ticket, condition)
            pilot, population = peers._bind(stack, group, child.pid, condition)
            original, other, retained = _replacement_slots(stack, pilot, slot)
            if condition == "retire":
                peers._release(pilot, operation, (channel, child), "ok")
                population.configure_mock(return_value=ScopePopulation.EMPTY)
            os.dup2(other, original, inheritable=False)
            replacement.callback(os.close, original)
            replacement.callback(os.fstat, original)

            def restored() -> None:
                """Restoration after detected loss cannot revive this worker."""
                os.dup2(retained, original, inheritable=False)
                try:
                    with pytest.raises(ValueError, match="lost pilot handle"):
                        pilot.cancel()
                    with pytest.raises(ValueError, match="lost pilot handle"):
                        pilot.retired()
                    send.assert_not_called()
                finally:
                    os.dup2(other, original, inheritable=False)

            stack.callback(restored)
            if condition == "cancel":
                pilot.cancel()
                send.assert_not_called()
            if condition == "verify":
                with pytest.raises(ValueError, match="lost pilot handle"):
                    pilot.verify()
                os.dup2(retained, original, inheritable=False)
            if condition in {"release", "verify"}:
                peers._release(pilot, operation, (channel, child), "ok")
                assert not operation.observed, "released after losing a handle"
            return peers._OBSERVATION

        with pytest.raises(ValueError, match="lost pilot handle"):
            chain.advance("inputs", run)
        send.assert_not_called()
        assert chain.spent, "lost handle permitted reuse"
        assert not chain.history, "replacement earned a receipt"
        assert chain.held.pending() == (chain.attempt,), "lost pending responsibility"


@pytest.mark.parametrize("present", [True, False])
def test_scope_directory_lifetime(tmp_path: Path, *, present: bool) -> None:
    """Reusing the acquisition slot must not transfer ownership of a new file."""
    group = tmp_path / "unit"
    group.mkdir()
    if present:
        (group / "cgroup.events").touch()

    with (tmp_path / "replacement").open("xb") as other:
        with (
            contextlib.ExitStack() as stack,
            mock.patch.object(fixture, "Path", return_value=tmp_path),
            mock.patch.object(os, "open", wraps=os.open) as opened,
            mock.patch.object(
                fixture, "_population", return_value=ScopePopulation.POPULATED
            ),
        ):

            def retain(descriptor: int) -> None:
                """Model transfer of the original events slot only."""
                stack.callback(os.close, descriptor)

            if present:
                events, _ = fixture._scope(stack, "/unit", retain=retain)
                assert os.fstat(events).st_size == 0, "lost original event file"
            else:
                with pytest.raises(FileNotFoundError):
                    fixture._scope(stack, "/unit", retain=retain)
            directory = opened.call_args.kwargs["dir_fd"]
            try:
                os.fstat(directory)
            except OSError as error:
                closed = error.errno == errno.EBADF
            else:
                closed = False
            os.dup2(other.fileno(), directory, inheritable=False)
        with os.fdopen(directory, "wb") as reused:
            assert os.path.sameopenfile(reused.fileno(), other.fileno()), (
                "lost substitute"
            )
        assert closed, "directory outlived acquisition"
        if present:
            with pytest.raises(OSError, check=lambda error: error.errno == errno.EBADF):
                os.fstat(events)


def test_refused_dispatch_stays_spent(
    checkout: Path, roster: tuple[Path, Path, dict], intent: dict
) -> None:
    """A capacity recovery cannot revive either the request or the dispatch."""
    with (
        peers._attempt(checkout, roster, intent) as (case, chain),
        mock.patch.object(limits, "capacity") as capacity,
    ):

        def retry() -> str:
            """Catch a failed admission and offer an unearned observation.

            Returns
            -------
            str
                A correctly shaped digest with no supporting worker.
            """
            first = worker.Admission(case, chain, intent["source"], "inputs")
            assert chain.dispatching == "inputs", "construction spent the dispatch"
            assert chain.current_worker is None, "construction bound a worker"
            capacity.configure_mock(side_effect=ValueError("shortfall"))
            with pytest.raises(ValueError, match="shortfall"):
                first.begin()
            capacity.configure_mock(side_effect=None)
            with pytest.raises(ValueError, match="expired worker dispatch"):
                first.verify()
            second = worker.Admission(case, chain, intent["source"], "inputs")
            for request in (first, second):
                with pytest.raises(ValueError, match="outside worker dispatch"):
                    request.begin()
            return peers._OBSERVATION

        with pytest.raises(ValueError, match="missing pilot admission"):
            chain.advance("inputs", retry)
        assert chain.spent, "phase survived refused admission"
        assert chain.held.pending() == (chain.attempt,), "lost pending intent"
        assert not list(chain.root.iterdir()), "refusal earned a receipt"
