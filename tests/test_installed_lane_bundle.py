"""Verify downloaded packet scope and semantics using synthetic protocol data.

The independently enumerated JUnit and observation controls are shared with
the parser regressions. They are fixtures, never installed/native receipts.
"""

# Construct/serialize known test documents; all parsing uses defusedxml.
import hashlib
import json
import typing as typ
from xml.etree.ElementTree import Element, SubElement, tostring  # ruff: ignore[suspicious-xml-etree-import] - construct/serialize only

import installed_lane_bundle as bundle
import installed_lane_evidence as evidence
import installed_lane_results as results
import pytest
from defusedxml import ElementTree
from installed_lane_output import manifest, record
from test_installed_lane_results import _junit, _observations, _stream

if typ.TYPE_CHECKING:
    from pathlib import Path

    from syrupy.assertion import SnapshotAssertion

SOURCE = "a" * 40
RUNTIME = "b" * 40
HOSTING = {"run_id": "123", "attempt": "1", "head": SOURCE, "base": "c" * 40}


@pytest.mark.parametrize("name", ["../outside", "unexpected", "publish/child"])
def test_packet_allocation_rejects_unknown_names(tmp_path: Path, name: str) -> None:
    """The common allocator cannot widen either protocol's fixed namespace."""
    task = evidence.ensure_task(tmp_path, SOURCE, HOSTING)
    before = set(task.parent.iterdir())
    with pytest.raises(ValueError, match="packet kind"):
        evidence.begin_packet(task, name)
    assert set(task.parent.iterdir()) == before, (
        "invalid namespace wrote outside its packet"
    )


COMMITTED = {
    name: {"size": 4, "sha256": hashlib.sha256(b"data").hexdigest()}
    for name in ("pyproject.toml", "uv.lock", "README.md", "rust_cleanup/__init__.py")
}


def _controls() -> bytes:
    """Enumerate the seven actual semantic-control identities separately.

    Returns
    -------
    bytes
        Synthetic terminal records; these do not assert the tests executed.
    """
    suite = Element("testsuite", tests="7", errors="0", failures="0", skipped="0")
    names = (
        "test_freshness_requires_the_actual_probe",
        "test_an_incomplete_repeat_is_not_fresh",
        "test_exact_deletion_includes_the_complement[missed]",
        "test_exact_deletion_includes_the_complement[excess]",
        "test_recovery_needs_exact_effects_and_a_fresh_repeat",
        "test_dep_info_is_tied_to_the_actual_profile_and_bytes",
        "test_changed_executable_cannot_hide_behind_metadata",
    )
    for name in names:
        SubElement(
            suite, "testcase", name=name, classname="test_installed_recovery_controls"
        )
    return tostring(suite)


@pytest.fixture
def packet(tmp_path: Path) -> Path:
    """Compose a complete synthetic task through the real publication helper.

    Returns
    -------
    Path
        Closed downloaded packet with passing synthetic protocol evidence.
    """
    task = evidence.ensure_task(tmp_path, SOURCE, HOSTING)
    wheel = b"synthetic wheel bytes"
    subject = {
        "source": SOURCE,
        "runtime": RUNTIME,
        "wheel_sha256": hashlib.sha256(wheel).hexdigest(),
        "wheel_pins": [RUNTIME, "synthetic interpreter"],
        "committed_inputs": COMMITTED,
    }
    records = _records(subject)
    for name in ("preflight.json", "execution-survey.json"):
        records[name] = {"source": SOURCE, "hosting": HOSTING}
    for name in ("before-head.json", "after-head.json"):
        records[name] = {"head": SOURCE, "base": HOSTING["base"]}
    payloads = {
        "native.xml": tostring(_junit()),
        "controls.xml": _controls(),
        "native.log": _stream(_observations()).encode(),
        "candidate.whl": wheel,
    }
    records.update(_completion_records(payloads))
    for name in evidence.FILES:
        path = task / name
        if path.exists():
            continue
        if name in records:
            record(path, records[name])
        elif name.endswith(".json"):
            record(path, {})
        else:
            path.write_bytes(payloads.get(name, b"synthetic test evidence"))
    assert evidence.publish(task), (
        "Compose a complete synthetic task through the real publication helper"
    )
    return task / "publish"


def _completion_records(payloads: dict[str, bytes]) -> dict:
    """Bind synthetic finalization markers to independently constructed XML.

    Returns
    -------
    dict
        Exact byte counts and digests; no actual pytest execution claim.
    """
    records = {}
    for stem, limit in (("native", results.XML_LIMIT), ("controls", results.MIB)):
        data = payloads[stem + ".xml"]
        records[stem + ".xml.complete.json"] = {
            "finalizations": 1,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "limit": limit,
        }
    return records


def _records(subject: dict) -> dict:
    """Enumerate independent synthetic metadata for the packet fixture.

    Returns
    -------
    dict
        Expected refusal rows and before/after pins, not native evidence.
    """
    return {
        "subject.json": subject,
        "after-subject.json": {
            "matches_before": True,
            "source": SOURCE,
            "runtime": RUNTIME,
            "wheel_pins": subject["wheel_pins"],
        },
        "result.json": subject
        | {
            "status": "passed-local",
            "stage_removed": True,
            "pytest_status": 0,
            "terminal_cases": sorted(results.EXPECTED),
        },
        "controls.json": {
            "status": 0,
            "semantic_cases": results.semantic_controls(_controls(), 0),
            "pins": [
                {
                    "control": "wrong-source",
                    "specific_refusal": "wrong source pin",
                    "cases_started": 0,
                },
                {
                    "control": "wrong-runtime",
                    "specific_refusal": "wrong runtime pin",
                    "cases_started": 0,
                },
                {
                    "control": "wrong-wheel",
                    "specific_refusal": "wheel digest mismatch",
                    "cases_started": 0,
                },
            ],
        },
        "protocol-control.json": {
            "control": "missing-actual-terminal",
            "refusal": "duplicate or missing terminal case",
            "removed_name": next(iter(results.EXPECTED)),
        },
    }


def _rehash(packet: Path) -> None:
    """Simulate a self-consistent corrupt upload, beyond simple hash mismatch."""
    for stem, limit in (("native", results.XML_LIMIT), ("controls", results.MIB)):
        data = (packet / (stem + ".xml")).read_bytes()
        marker = packet / (stem + ".xml.complete.json")
        marker.unlink()
        record(
            marker,
            {
                "finalizations": 1,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "limit": limit,
            },
        )
    (packet / "manifest.json").unlink()
    manifest(
        packet,
        (*evidence.FILES, "publication.json"),
        {"source": SOURCE, "hosting": HOSTING},
    )


def test_complete_download_checks_cases_controls_and_independent_inputs(
    packet: Path,
) -> None:
    """A complete synthetic positive exercises the same closed verifier as M2."""
    result = bundle.verify(
        packet, {"source": SOURCE, "runtime": RUNTIME, "hosting": HOSTING}, COMMITTED
    )
    assert result["bundle_verified"] is True, (
        "A complete synthetic positive exercises the same closed verifier as M2"
    )
    assert len(result["terminal_cases"]) == result["observed_cases"] == 17, (
        "A complete synthetic positive exercises the same closed verifier as M2"
    )
    assert len(result["semantic_controls"]) == 7, (
        "A complete synthetic positive exercises the same closed verifier as M2"
    )


@pytest.mark.parametrize("changed", ["extra", "bytes", "attempt", "inputs", "runtime"])
def test_scope_hash_and_external_identity_changes_are_refused(
    packet: Path, changed: str
) -> None:
    """Listed hashes do not authorize another run, input set or extra member."""
    hosting = HOSTING.copy()
    committed = COMMITTED.copy()
    runtime = RUNTIME
    match changed:
        case "extra":
            (packet / "unrelated").write_text("excluded")
        case "bytes":
            (packet / "native.log").write_text("changed")
        case "attempt":
            hosting["attempt"] = "2"
        case "inputs":
            committed["README.md"] = {"size": 0, "sha256": "0" * 64}
        case _:
            runtime = "0" * 40
    with pytest.raises(
        ValueError, match=r"downloaded|candidate|subject|controls|terminal"
    ):
        bundle.verify(
            packet,
            {"source": SOURCE, "runtime": runtime, "hosting": hosting},
            committed,
        )


@pytest.mark.parametrize(
    ("name", "field", "value"),
    [
        ("after-head.json", "head", "0" * 40),
        ("result.json", "stage_removed", False),
        ("controls.json", "pins", []),
        ("after-subject.json", "matches_before", False),
        ("protocol-control.json", "removed_name", "foreign"),
        ("publication.json", "missing_or_excluded", ["native.log"]),
    ],
)
def test_consistent_hashes_cannot_rescue_false_semantic_receipts(
    packet: Path, name: str, field: str, value: object
) -> None:
    """Re-hashed metadata must still meet the independent acceptance contract."""
    path = packet / name
    data = json.loads(path.read_bytes())
    data[field] = value
    path.write_text(json.dumps(data))
    _rehash(packet)
    with pytest.raises(
        ValueError, match=r"downloaded|candidate|subject|controls|terminal"
    ):
        bundle.verify(
            packet,
            {"source": SOURCE, "runtime": RUNTIME, "hosting": HOSTING},
            COMMITTED,
        )


@pytest.mark.parametrize("native", [False, True])
def test_rehashed_skipped_cases_fail_both_required_lanes(
    packet: Path, *, native: bool
) -> None:
    """The seventeen positives and seven controls each reject a skipped sibling."""
    path = packet / ("native.xml" if native else "controls.xml")
    root = ElementTree.fromstring(path.read_bytes())
    SubElement(next(root.iter("testcase")), "skipped")
    path.write_bytes(tostring(root))
    _rehash(packet)
    with pytest.raises(ValueError, match="unsuccessful terminal"):
        bundle.verify(
            packet,
            {"source": SOURCE, "runtime": RUNTIME, "hosting": HOSTING},
            COMMITTED,
        )


@pytest.mark.parametrize("complete", [False, True])
def test_curated_publication_status_is_stable(
    packet: Path, snapshot: SnapshotAssertion, *, complete: bool
) -> None:
    """Publication snapshots retain only the stable local evidence boundary."""
    task = packet.parent
    if not complete:
        packet.rename(task / "original-packet")
        (task / "native.xml").unlink()
        assert evidence.publish(task) is False, (
            "Publication snapshots retain only the stable local evidence boundary"
        )
    publication = json.loads((task / "publish/publication.json").read_bytes())
    assert publication["complete_local_packet"] is complete, (
        "Publication snapshots retain only the stable local evidence boundary"
    )
    assert publication["remote_readback"] == "not established by publication", (
        "Publication snapshots retain only the stable local evidence boundary"
    )
    assert publication == snapshot, (
        "Publication snapshots retain only the stable local evidence boundary"
    )
