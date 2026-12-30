"""Challenge version-one capability packets independently of their publisher.

Invented inputs are labelled synthetic in the fixture directory. Mutations
rehash a closed packet when needed so semantic failures cannot hide behind
a checksum failure. No fixture here claims actual hosted qualification.
"""

import base64
import hashlib
import json
from pathlib import Path

import installed_lane_evidence as evidence
import managed_capability_packet as packet
import pytest
from installed_lane_output import record
from installed_stubs import change_field

FIXTURES = Path(__file__).parent / "fixtures/managed-capability"


def test_external_runtime_pin_cannot_be_replaced(
    published: tuple[Path, dict, dict, bytes],
) -> None:
    """The declared runtime must equal the independent Git tree."""
    directory, expected, metadata, workflow = published
    with pytest.raises(ValueError, match="independently pinned capability runtime"):
        packet.verify(directory, expected | {"runtime": "f" * 40}, metadata, workflow)


@pytest.fixture
def observations() -> tuple[dict, dict]:
    """Load independently mutable positive synthetic observations.

    Returns
    -------
    tuple
        Context and raw result, not real account or cgroup observations.
    """
    return (
        json.loads((FIXTURES / "context.json").read_text(encoding="utf-8")),
        json.loads((FIXTURES / "result.json").read_text(encoding="utf-8")),
    )


@pytest.fixture
def published(
    tmp_path: Path, observations: tuple[dict, dict]
) -> tuple[Path, dict, dict, bytes]:
    """Compose the actual bounded publisher around synthetic input records.

    Returns
    -------
    tuple
        Packet directory and independent acceptance inputs.
    """
    context, result = observations
    metadata = json.loads((FIXTURES / "metadata.json").read_text(encoding="utf-8"))
    task = evidence.ensure_task(tmp_path, context["source"], context["hosting"])
    for name, value in {
        "preflight.json": context,
        "before-head.json": {
            "head": context["source"],
            "base": context["hosting"]["base"],
        },
        "after-head.json": {
            "head": context["source"],
            "base": context["hosting"]["base"],
        },
        "capability-api.json": metadata,
        "capability-result.json": result,
    }.items():
        record(task / name, value)
    assert packet.publish(task), "positive synthetic packet failed publication"
    return (
        task / "capability-publish",
        context
        | {"runtime": "d" * 40, "checkout": result["fixture"]["source"]["checkout"]},
        metadata,
        base64.b64decode(metadata["workflow"]["content"]),
    )


def test_closed_positive_packet_verifies(
    published: tuple[Path, dict, dict, bytes],
) -> None:
    """A complete packet joins the external job without claiming native work."""
    observed = packet.verify(*published)
    assert observed["job"] == 456, "independent job identity was lost"
    assert observed["qualified"] == "compiler-free fixture and retirement only", (
        "capability overclaimed native or installed-service acceptance"
    )


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("status",), "failed"),
        (("version",), 1),
        (("mode",), "unmanaged"),
        (("context", "source"), "f" * 40),
        (("account", "uid"), 1001),
        (("account", "home"), "/home/foreign"),
        (("manager", "pidfd_checks", 1, "events"), []),
        (("service", "raw_status"), "Uid:\t0\t0\t0\t0\n"),
        (("service", "raw_stat"), "102 (other) S 0\n"),
        (("service", "raw_cgroup"), ["0::/foreign"]),
        (("service", "unit", "InvocationID"), "unknown"),
        (("scopes", 0, "checks", 1), {"raw": "populated 1\n", "population": "empty"}),
        (("scopes", 1, "checks", 2), {"errno": 5, "population": "empty"}),
        (
            ("scopes", 2, "name_checks", 1),
            {"device": 1, "inode": 99, "directory": True},
        ),
        (("retirement", "linger_absent"), False),
        (("commands", 0, "status"), "unknown"),
        (("commands", 0, "diagnostic"), {"version": 1, "binding": "unknown"}),
        (("commands", 0, "stdout"), ""),
        (("commands", 0, "output"), "captured"),
        (("commands", 3, "output"), "discarded"),
        (("commands", 3, "stdout"), None),
        (("commands", 3, "stderr"), "x" * (4096 + 1)),
        (("commands", 4, "argv"), ["/usr/bin/cargo", "build"]),
        (
            ("commands", 11, "stdout"),
            "MainPID=101\nActiveState=active\nInvocationID=\nControlGroup=\n",
        ),
        (("resources", "home", "facts", "free"), 0),
    ],
)
def test_raw_or_summary_corruption_refuses(
    observations: tuple[dict, dict], path: tuple, value: object
) -> None:
    """Passing summaries cannot conceal each independent defective observation."""
    context, result = observations
    change_field(result, path, value)
    with pytest.raises(ValueError, match=r"\S"):
        packet.result(result, context)


@pytest.mark.parametrize(
    ("step", "conclusion", "reason"),
    [
        (0, "success", "native continuation"),
        (-1, "skipped", "actual capability step did not pass"),
    ],
)
def test_actual_job_steps_enforce_capability_only(
    published: tuple[Path, dict, dict, bytes],
    step: int,
    conclusion: str,
    reason: str,
) -> None:
    """Require both native exclusions and execution of the actual fixture probe."""
    directory, expected, metadata, workflow = published
    metadata["jobs"]["jobs"][0]["steps"][step]["conclusion"] = conclusion
    with pytest.raises(ValueError, match=reason):
        packet.verify(directory, expected, metadata, workflow)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("retirement", "pidfd did not retire"),
        ("diagnostic", "unknown capability command output fields"),
        ("skeleton-command", "unexpected capability command"),
        ("missing-marker", "missing copied fixture marker"),
        ("checkout", "independently pinned capability checkout"),
        ("watcher", "unknown creation child watcher"),
        ("hooks", "unknown account-creation hooks"),
    ],
)
def test_rehashed_defective_observation_still_refuses(
    published: tuple[Path, dict, dict, bytes], fault: str, reason: str
) -> None:
    """A valid checksum cannot turn absent retirement or diagnostics into proof."""
    directory, context, metadata, workflow = published
    path = directory / "capability-result.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    _corrupt_capability_observation(value, fault)
    original_size = path.stat().st_size
    path.write_text(json.dumps(value))
    digest_path = directory / "manifest.json"
    digest = json.loads(digest_path.read_text(encoding="utf-8"))
    payload = path.read_bytes()
    digest["files"][path.name] = {
        "size": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    digest["total_bytes"] += len(payload) - original_size
    digest_path.write_text(json.dumps(digest))
    with pytest.raises(ValueError, match=reason):
        packet.verify(directory, context, metadata, workflow)


def test_missing_input_publishes_failure_without_inventing_result(
    tmp_path: Path,
) -> None:
    """Partial evidence remains uploadable but cannot be called a complete probe."""
    context = json.loads((FIXTURES / "context.json").read_text(encoding="utf-8"))
    task = evidence.ensure_task(tmp_path, context["source"], context["hosting"])
    assert not packet.publish(task), "missing probe became successful"
    result = json.loads(
        (task / "capability-publish/publication.json").read_text(encoding="utf-8")
    )
    assert "capability-result.json" in result["missing"], (
        "missing original evidence was hidden"
    )
    assert not (task / "capability-result.json").exists(), (
        "publisher manufactured a result"
    )


def _corrupt_capability_observation(value: dict, fault: str) -> None:
    """Apply one named wire fault without changing the publisher or its hashes."""
    changes = {
        "retirement": (("service", "pidfd_checks", 1, "events"), []),
        "diagnostic": (
            ("commands", 0, "diagnostic"),
            {"version": 1, "binding": "unknown"},
        ),
        "missing-marker": (("account", "home_identity", "skeleton"), None),
        "watcher": (("commands", 0, "preconditions", "watcher"), "threaded"),
        "hooks": (
            ("fixture", "audit", "hooks", "/etc/shadow-maint/useradd-pre.d"),
            "unexpected",
        ),
    }
    if fault in changes:
        fields, replacement = changes[fault]
        change_field(value, fields, replacement)
    else:
        first = value["commands"][0]["argv"]
        index = first.index("--skel") + 1
        if fault == "checkout":
            bound = value["fixture"]["source"]
            bound["checkout"] += "/foreign"
            bound["skeleton"] = (
                bound["checkout"] + "/tests/fixtures/managed-capability/home-skeleton"
            )
            first[index] = bound["skeleton"]
        else:
            first[index] = "/foreign-skeleton"


def test_independent_checkout_pin_is_required(
    published: tuple[Path, dict, dict, bytes],
) -> None:
    """The verifier cannot learn its independent checkout pin from the packet."""
    directory, expected, metadata, workflow = published
    missing = expected.copy()
    missing.pop("checkout")
    with pytest.raises(
        ValueError, match="missing independently pinned capability checkout"
    ):
        packet.verify(directory, missing, metadata, workflow)


def test_complete_failed_attribute_input_publishes_no_positive_qualification(
    tmp_path: Path,
    published: tuple[Path, dict, dict, bytes],
) -> None:
    """Actual publication remains false after a diagnostic-only account refusal."""
    original, expected, metadata, workflow = published
    task = evidence.ensure_task(
        tmp_path / "failed", expected["source"], expected["hosting"]
    )
    for name in (
        "preflight.json",
        "before-head.json",
        "after-head.json",
        "capability-api.json",
    ):
        record(task / name, json.loads((original / name).read_text()))
    failed = json.loads((original / "capability-result.json").read_text())
    failed.update(status="failed", failure="ValueError")
    failed.pop("account")
    failed.pop("retirement")
    failed["commands"] = failed["commands"][:1]
    record(task / "capability-result.json", failed)
    assert not packet.publish(task), "a complete failed observation became qualified"
    directory = task / "capability-publish"
    publication = json.loads((directory / "publication.json").read_text())
    assert publication["missing"] == [], "the control failed for missing inputs"
    assert publication["complete_local_packet"] is False, (
        "failure became a positive flag"
    )
    with pytest.raises(ValueError, match="incomplete capability packet"):
        packet.verify(directory, expected, metadata, workflow)
