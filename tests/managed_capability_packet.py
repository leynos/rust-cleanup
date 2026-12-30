"""Curate and independently validate the capability-only packet, version one.

This separate closed protocol leaves the unmanaged installed packet unchanged.
A publisher cannot convert missing observations or failed retirement to success.
Independent acceptance also needs fresh Actions metadata and committed workflow
bytes; neither a manifest nor a local success flag authenticates those inputs.
"""

import hashlib
import json
import typing as typ

import managed_capability_identity as hosting_identity
from installed_contract import require
from installed_lane_evidence import begin_packet, finish_packet
from installed_lane_output import RECEIPT_LIMIT
from installed_lane_results import small
from managed_capability_contract import result as result

if typ.TYPE_CHECKING:
    from pathlib import Path

NAMES = (
    "context.json",
    "preflight.json",
    "before-head.json",
    "after-head.json",
    "capability-api.json",
    "capability-result.json",
    "scratch.toml",
)


def publish(task: Path) -> bool:
    """Curate only version-one fixed files, retaining partial failures.

    Returns
    -------
    bool
        Local completeness, never independent hosted acceptance.
    """
    destination, context = begin_packet(task, "capability-publish")
    included, missing = _copy(task, destination)
    valid = not missing and _passed(destination, context)
    finish_packet(
        destination,
        included,
        context,
        {"version": 1, "complete_local_packet": valid, "missing": missing},
    )
    return valid


def _copy(task: Path, destination: Path) -> tuple[list[str], list[str]]:
    """Copy bounded fixed members without inventing missing evidence.

    Returns
    -------
    tuple
        Included names and the exact unavailable mandatory names.
    """
    included, missing = [], []
    for name in NAMES:
        try:
            payload = small(task / name, RECEIPT_LIMIT)
        except ValueError:
            missing.append(name)
        else:
            with (destination / name).open("xb") as stream:
                stream.write(payload)
            included.append(name)
    return included, missing


def _passed(directory: Path, context: dict) -> bool:
    """Judge the recorded result without treating malformed evidence as success.

    Returns
    -------
    bool
        False for failed, incomplete or malformed observations.
    """
    try:
        result(
            json.loads(small(directory / "capability-result.json", RECEIPT_LIMIT)),
            context,
        )
    except ValueError, KeyError, TypeError:
        return False
    return True


def verify(directory: Path, expected: dict, metadata: dict, workflow: bytes) -> dict:
    """Verify downloaded bytes against independent Git and Actions observations.

    Returns
    -------
    dict
        The exact capability-only acceptance. The caller pins source/runtime
        from Git and fetches metadata independently of the downloaded packet.
    """
    context = {key: expected[key] for key in ("source", "hosting")}
    require(
        isinstance(expected.get("checkout"), str),
        "missing independently pinned capability checkout",
    )
    records = _records(directory, context)
    _source_records(records, context)
    return _external(records, expected, metadata, workflow)


def _records(directory: Path, context: dict) -> dict:
    """Repeat closed membership, per-file hashes and the bounded byte total.

    Returns
    -------
    dict
        Parsed records only after the original manifest matches every byte.
    """
    names = {*NAMES, "publication.json"}
    require(
        {path.name for path in directory.iterdir()} == names | {"manifest.json"},
        "unexpected capability packet members",
    )
    observed = json.loads(small(directory / "manifest.json", RECEIPT_LIMIT))
    require(
        observed["identity"] == context and set(observed["files"]) == names,
        "different capability packet identity",
    )
    records, total = {}, 0
    for name in names:
        payload = small(directory / name, RECEIPT_LIMIT)
        require(
            observed["files"][name]
            == {"size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()},
            "different capability packet bytes",
        )
        total += len(payload)
        if name.endswith(".json"):
            records[name] = json.loads(payload)
    require(total == observed["total_bytes"], "different capability packet size")
    return records


def _source_records(records: dict, context: dict) -> None:
    """Bind the packet to the original preflight, live candidate and publication."""
    require(records["context.json"] == context, "wrong capability source")
    preflight = records["preflight.json"]
    require(
        (preflight["source"], preflight["hosting"])
        == (context["source"], context["hosting"]),
        "wrong capability source",
    )
    for name in ("before-head.json", "after-head.json"):
        require(
            records[name]
            == {"head": context["source"], "base": context["hosting"]["base"]},
            "changed capability candidate",
        )
    require(
        records["publication.json"]
        == {"version": 1, "complete_local_packet": True, "missing": []},
        "incomplete capability packet",
    )


def _external(records: dict, expected: dict, metadata: dict, workflow: bytes) -> dict:
    """Join independently fetched run/job facts and the exact runtime tree.

    Returns
    -------
    dict
        A fixture-only receipt; native and installed-service gates stay separate.
    """
    context = {key: expected[key] for key in ("source", "hosting")}
    captured = hosting_identity.verify(
        context["source"], context["hosting"], records["capability-api.json"], workflow
    )
    independent = hosting_identity.verify(
        context["source"], context["hosting"], metadata, workflow
    )
    require(captured == independent, "unaccepted capability job")
    require(
        (metadata["run"]["conclusion"], metadata["jobs"]["jobs"][0]["conclusion"])
        == ("success", "success"),
        "unaccepted capability job",
    )
    _steps(metadata["jobs"]["jobs"][0]["steps"])
    result(records["capability-result.json"], context)
    require(
        records["capability-result.json"]["job"] == independent,
        "different capability result job",
    )
    require(
        records["capability-result.json"]["runtime"] == expected["runtime"],
        "different independently pinned capability runtime",
    )
    require(
        records["capability-result.json"]["fixture"]["source"]["checkout"]
        == expected["checkout"],
        "different independently pinned capability checkout",
    )
    return {
        "source": context["source"],
        "runtime": expected["runtime"],
        "hosting": context["hosting"],
        "job": independent["job"],
        "qualified": "compiler-free fixture and retirement only",
    }


def _steps(steps: list[dict]) -> None:
    """Require the actual probe to pass with both native steps skipped."""
    native = {
        step["name"]: step["conclusion"]
        for step in steps
        if step["name"]
        in {"Provision exact toolchains", "Qualify installed candidate serially"}
    }
    require(
        native
        == {
            "Provision exact toolchains": "skipped",
            "Qualify installed candidate serially": "skipped",
        },
        "native continuation in capability attempt",
    )
    probe = [
        step
        for step in steps
        if step["name"] == "Observe and retire compiler-free private fixture"
    ]
    require(
        len(probe) == 1 and probe[0]["conclusion"] == "success",
        "actual capability step did not pass",
    )
