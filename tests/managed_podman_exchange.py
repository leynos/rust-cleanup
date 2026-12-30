"""Observe a released synthetic child without conferring engine authority."""

import os
import typing as typ

import managed_capability_fixture as fixture
import managed_podman_inspection as inspection
import managed_podman_phases as phases
import managed_podman_worker as worker
from installed_contract import require

if typ.TYPE_CHECKING:
    import socket


def receive(
    pilot: worker.Worker,
    channel: socket.socket,
    operation: worker.Admission,
    facts: dict | inspection.Query,
) -> str:
    """Read the report from the same connection as the one-shot release.

    Returns
    -------
    str
        Hash of the verified phase packet. The admission still requires
        positive retirement of every original boundary before publication.
    """
    chain = operation.chain
    ticket = worker.Ticket(
        operation.source,
        chain.attempt,
        chain.digest,
        operation.phase,
        pilot.process["unit"]["InvocationID"],
    )
    previous = next(reversed(chain.history.values()), chain.digest)
    phase = inspection.Phase(ticket, previous)
    with channel.dup() as report:
        turn = pilot.release(channel, operation)
        # The handshake alone cannot survive a swallowed report failure.
        operation.observed = None
        if isinstance(facts, inspection.Query):
            require(
                facts.ticket == ticket and facts.previous == previous,
                "stale pilot inspection",
            )
            facts.compare(report, pilot.process["pid"], turn)
            result = facts.container
        else:
            result = phase.compare(report, pilot.process["pid"], facts, turn)
            if operation.phase == "created":
                operation.creation = phases.Creation(facts["container"], result)
    pilot._check_handles()
    require(fixture._poll(pilot.pidfd, 5000), "pilot child still running")
    # This synthetic lane owns the direct child. An unrelated manager's
    # process cannot satisfy this wait, even if its numeric PID is reused.
    pilot._check_handles()
    status = os.waitid(os.P_PIDFD, pilot.pidfd, os.WEXITED | os.WNOWAIT)
    require(
        status is not None
        and status.si_pid == pilot.process["pid"]
        and status.si_code == os.CLD_EXITED
        and status.si_status == 0,
        "failed pilot child",
    )
    pilot._check_handles()
    operation.observed = pilot
    return result
