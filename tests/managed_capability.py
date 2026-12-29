"""Drive only the explicitly selected compiler-free hosted capability phase.

The existing Cyclopts entry point and hosted survey own admission. This module
composes their task, clean source, fixed fixture and separate packet helpers.
It never chooses a native selector or publishes an installed recovery result.
"""

import json
import os
import time
import typing as typ
from pathlib import Path

import installed_lane_admission as admission
import installed_lane_evidence as evidence
import installed_wheel as wheel
import managed_capability_identity as hosting_identity
import managed_capability_lifetime as lifetime
import managed_capability_packet as packet
from installed_contract import require
from installed_lane_output import RECEIPT_LIMIT, record
from installed_lane_results import small
from managed_capability_budget import observe
from managed_capability_commands import Commands, bounded_execution

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ROOT = Path(__file__).resolve().parents[1]


def execute(
    source: str,
    environment: cabc.Mapping[str, str],
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> Path:
    """Run the fixed fixture only after authenticating its selected VM context.

    Returns
    -------
    Path
        The leased task. Any incomplete step records failure and raises;
        for example, an unreadable parent memory limit starts no service.
    """
    task, surveyed = _task(source, environment, clock)
    require(
        not os.path.lexists(task / "capability-result.json"),
        "capability already attempted",
    )
    context = {"source": source, "hosting": surveyed["hosting"]}
    commands = Commands(
        ROOT, context["hosting"]["run_id"], context["hosting"]["attempt"]
    )
    receipt = {
        "version": 2,
        "mode": "capability",
        "context": context,
        "status": "failed",
        "commands": commands.observations,
    }
    try:
        receipt["runtime"] = wheel._revision(source)
        metadata = json.loads(small(task / "capability-api.json", RECEIPT_LIMIT))
        workflow = small(ROOT / hosting_identity.WORKFLOW, RECEIPT_LIMIT)
        receipt["job"] = hosting_identity.verify(
            source, context["hosting"], metadata, workflow
        )
        before = json.loads(small(task / "before-head.json", RECEIPT_LIMIT))
        require(
            before == {"head": source, "base": context["hosting"]["base"]},
            "changed capability candidate",
        )
        receipt["resources"] = {"task": observe(task), "home": observe(Path("/home"))}
        receipt["controller_uid"] = os.getuid()
        receipt["controller_cgroup"] = small(Path("/proc/self/cgroup"), 65536).decode(
            "ascii"
        )
        commands.execution = bounded_execution
        try:
            lifetime.execute(commands, receipt)
        finally:
            commands.execution = None
        require(
            wheel._revision(source) == receipt["runtime"], "capability source changed"
        )
        receipt["status"] = "passed-local"
        packet.result(receipt, context)
    except BaseException as error:
        receipt["status"] = "failed"
        receipt["failure"] = type(error).__name__
        raise
    finally:
        record(task / "capability-result.json", receipt)
    return task


def publish(
    source: str,
    environment: cabc.Mapping[str, str],
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> Path:
    """Curate only the selected capability attempt's separate closed packet.

    Returns
    -------
    Path
        The packet location. Missing or failed evidence remains a failed step.
    """
    task, _ = _task(source, environment, clock)
    require(packet.publish(task), "incomplete capability packet")
    return task / "capability-publish"


def _task(
    source: str, environment: cabc.Mapping[str, str], clock: cabc.Callable[[], float]
) -> tuple[Path, dict]:
    """Resurvey each selected phase before rejoining its original leased task.

    Returns
    -------
    tuple
        The exact task and fresh survey; no prior observation is cached.
    """
    require(
        environment.get("QUALIFICATION_MODE") == "capability", "capability not selected"
    )
    surveyed = admission.survey(ROOT, environment, source, clock=clock)
    return evidence.ensure_task(
        ROOT, source, surveyed["hosting"], clock=clock
    ), surveyed
