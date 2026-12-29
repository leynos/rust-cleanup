"""Keep qualification evidence in a leased sidecar and curate its upload.

Build stages stay in the worktree. This module neither deletes evidence nor
widens the upload beyond fixed filenames. A complete local packet still needs
independent Actions metadata and downloaded-file verification before acceptance.
"""

import datetime as dt
import json
import os
import re
import time
import typing as typ

from installed_lane_output import BUNDLE_LIMIT, RECEIPT_LIMIT, manifest, record
from installed_lane_results import MIB, small
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

FILES = {
    "context.json": RECEIPT_LIMIT,
    "preflight.json": RECEIPT_LIMIT,
    "execution-survey.json": RECEIPT_LIMIT,
    "before-head.json": RECEIPT_LIMIT,
    "after-head.json": RECEIPT_LIMIT,
    "stage.json": RECEIPT_LIMIT,
    "subject.json": RECEIPT_LIMIT,
    "after-subject.json": RECEIPT_LIMIT,
    "controls.json": RECEIPT_LIMIT,
    "result.json": RECEIPT_LIMIT,
    "protocol-control.json": RECEIPT_LIMIT,
    "prepare.log": 4 * MIB,
    "controls.log": 4 * MIB,
    "native.log": 8 * MIB,
    "controls.xml": MIB,
    "controls.xml.complete.json": RECEIPT_LIMIT,
    "native.xml.complete.json": RECEIPT_LIMIT,
    "native.xml": 4 * MIB,
    "candidate.whl": 16 * MIB,
    "runtime.requirements.txt": 64 * 1024,
    "scratch.toml": 16 * 1024,
}
OPTIONAL = {"failure.json": RECEIPT_LIMIT}


def ensure_task(
    root: Path,
    source: str,
    hosting: dict,
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> Path:
    """Create or rejoin only this run attempt's original scratch task.

    Returns
    -------
    Path
        A private task. A different source cannot reuse the same attempt.
    """
    run = hosting.get("run_id", "")
    attempt = hosting.get("attempt", "")
    require(
        all(isinstance(value, str) and value.isdecimal() for value in (run, attempt))
        and re.fullmatch(r"[0-9a-f]{40}", source) is not None,
        "invalid evidence task identity",
    )
    sidecar = root.with_name(root.name + ".scratch")
    paths = (
        sidecar,
        sidecar / "evidence",
        sidecar / "evidence" / f"installed-cargo-{run}-{attempt}",
    )
    for path in paths:
        path.mkdir(mode=0o700, exist_ok=True)
        identity(path, private=True)
    task = paths[-1]
    expected = {"source": source, "hosting": hosting}
    if os.path.lexists(task / "context.json"):
        require(
            json.loads(small(task / "context.json", RECEIPT_LIMIT)) == expected,
            "different qualification attempt already owns evidence",
        )
    else:
        require(not tuple(task.iterdir()), "unclassified qualification evidence exists")
        now = dt.datetime.fromtimestamp(clock(), dt.UTC)
        fields = {
            "schema_version": 1,
            "owner": f"GitHub Actions {run}/{attempt}",
            "purpose": (
                "Isolated installed Cargo qualification; expiry is review, "
                "not deletion permission"
            ),
            "source_repository": str(root),
            "created_at": now.isoformat(),
            "expires_at": (now + dt.timedelta(hours=48)).isoformat(),
            "retention": "evidence",
            "reproducible": False,
        }
        text = (
            "\n".join(key + " = " + json.dumps(value) for key, value in fields.items())
            + "\n"
        )
        with (task / "scratch.toml").open("x", encoding="utf-8") as stream:
            stream.write(text)
        record(task / "context.json", expected)
    return task


def publish(task: Path) -> bool:
    """Curate fixed bounded files, recording absent evidence without inventing it.

    Returns
    -------
    bool
        Whether all local files and the successful local result were available.
        This does not assert that upload or independent readback succeeded.
    """
    destination, context = begin_packet(task, "publish")
    names, missing = _copy(task, destination)
    result = _result(destination) if "result.json" in names else {}
    complete = (
        not missing
        and "failure.json" not in names
        and result.get("status") == "passed-local"
        and result.get("stage_removed") is True
    )
    publication = {
        "complete_local_packet": complete,
        "missing_or_excluded": missing,
        "remote_readback": "not established by publication",
        "result_status": result.get("status", "unavailable"),
    }
    finish_packet(destination, names, context, publication)
    return complete


def begin_packet(task: Path, name: str) -> tuple[Path, dict]:
    """Allocate one fresh destination for a fixed qualification packet kind.

    Returns
    -------
    tuple
        Its private destination and original context; unknown names refuse.
    """
    require(
        name in {"publish", "capability-publish"}, "unknown qualification packet kind"
    )
    identity(task, private=True)
    context = json.loads(small(task / "context.json", RECEIPT_LIMIT))
    destination = task / name
    destination.mkdir(mode=0o700)
    return destination, context


def finish_packet(
    destination: Path, names: list[str], context: dict, publication: dict
) -> None:
    """Write a bounded publication and manifest without deciding its semantics.

    For example, failed evidence remains failed even when finalization succeeds.
    """
    record(destination / "publication.json", publication)
    manifest(destination, (*names, "publication.json"), context)


def _copy(task: Path, destination: Path) -> tuple[list[str], list[str]]:
    """Copy only bounded, explicitly named evidence into a fresh packet.

    Returns
    -------
    tuple
        Included names and mandatory files that were unavailable or oversized.
    """
    names = []
    missing = []
    total = 0
    for name, limit in (FILES | OPTIONAL).items():
        try:
            data = small(task / name, limit)
        except ValueError:
            if name in FILES:
                missing.append(name)
            continue
        if total + len(data) > BUNDLE_LIMIT - 2 * RECEIPT_LIMIT:
            missing.append(name)
            continue
        with (destination / name).open("xb") as stream:
            stream.write(data)
        total += len(data)
        names.append(name)
    return names, missing


def _result(destination: Path) -> dict:
    """Read a bounded optional result without turning malformed JSON into success.

    Returns
    -------
    dict
        An empty result for unreadable or non-object evidence.
    """
    result = {}
    try:
        candidate = json.loads(small(destination / "result.json", RECEIPT_LIMIT))
    except ValueError:
        candidate = None
    if isinstance(candidate, dict):
        result = candidate
    return result
