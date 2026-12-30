"""Require the original worker handles even after same-number replacement."""

import contextlib
import os
import signal
import typing as typ
from unittest import mock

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


@pytest.mark.parametrize("condition", ["release", "cancel", "retire"])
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
            ticket = peers._ticket(operation, condition)
            channel, child = connect_probe(stack, ticket, condition)
            pilot, population = peers._bind(stack, group, child.pid, condition)
            if slot == "process":
                original = pilot.pidfd
                other = os.pidfd_open(pilot.process["pid"])
                stack.callback(os.close, other)
            else:
                original = pilot.boundaries[int(slot == "companion")][0]
                other = os.eventfd(0)
                stack.callback(os.close, other)
            retained = os.dup(original)
            stack.callback(os.close, retained)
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
            if condition == "release":
                peers._release(pilot, operation, (channel, child), "ok")
                assert not operation.observed, "released after losing a handle"
            return peers._OBSERVATION

        with pytest.raises(ValueError, match="lost pilot handle"):
            chain.advance("inputs", run)
        send.assert_not_called()
        assert chain.spent, "lost handle permitted reuse"
        assert not chain.history, "replacement earned a receipt"
        assert chain.held.pending() == (chain.attempt,), "lost pending responsibility"
