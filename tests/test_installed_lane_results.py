"""Judge installed acceptance reports against independent receipt fixtures.

The synthetic terminal and observation fixtures feed installed_lane_results
and related negative tests. They require exact identities and outcomes; the
hosted workflow separately supplies actual Cargo observations and teardown.
"""

# Construct/serialize known test documents; all parsing uses defusedxml.
import copy
import json
import os
import typing as typ
from xml.etree.ElementTree import Element, SubElement, tostring  # ruff: ignore[suspicious-xml-etree-import] - construct/serialize only

import installed_lane_results as lane
import pytest
from defusedxml import ElementTree
from hypothesis import given
from hypothesis import strategies as st

if typ.TYPE_CHECKING:
    from pathlib import Path


def _junit() -> Element:
    """Build the separately listed seventeen-row success control.

    Returns
    -------
    xml.etree.ElementTree.Element
        One suite; changing its totals does not change the expected identities.
    """
    root = Element("testsuites")
    suite = SubElement(
        root, "testsuite", tests="17", errors="0", failures="0", skipped="0"
    )
    for profile in ("host", "custom", "triple"):
        for version in ("1.96.0", "1.97.1", "1.98.1", "1.99.1", "1.100.1"):
            SubElement(
                suite,
                "testcase",
                name=f"test_workspace_recovers[{profile}-{version}]",
                classname="tests.test_installed_recovery",
                time="1",
            )
    for version in ("1.99.1", "1.100.1"):
        name = f"test_check_only_recovers_before_conditional_lock_creation[{version}]"
        SubElement(
            suite,
            "testcase",
            name=name,
            classname="tests.test_installed_recovery",
            time="1",
        )
    return root


def test_exact_terminal_rows_have_a_positive_control() -> None:
    """The result gate accepts every required identity once, without omissions."""
    root = _junit()
    assert len(lane.terminals(tostring(root), 0)) == 17, (
        "The result gate accepts every required identity once, without omissions"
    )


@given(
    st.integers(0, 16),
    st.sampled_from(("missing", "duplicate", "skipped", "error", "failure", "foreign")),
)
def test_every_terminal_identity_and_outcome_matters(index: int, defect: str) -> None:
    """A truthful exit status cannot rescue a changed or lost terminal record."""
    root = _junit()
    suite = root[0]
    case = suite[index]
    match defect:
        case "missing":
            suite.remove(case)
        case "duplicate":
            suite.append(copy.deepcopy(case))
        case "foreign":
            case.set("name", "unrelated_test")
        case _:
            SubElement(case, defect)
    with pytest.raises(ValueError, match="terminal"):
        lane.terminals(tostring(root), 0)


@pytest.mark.parametrize("status", [1, 2, 5, True, False])
def test_nonzero_or_boolean_status_never_qualifies(status: int) -> None:
    """Only the real integer zero result belongs to the success protocol."""
    with pytest.raises(ValueError, match="pytest did not succeed"):
        lane.terminals(tostring(_junit()), status)


@pytest.mark.parametrize("value", ["16", "18", "unknown", "-1"])
def test_suite_totals_are_checked_against_actual_case_records(value: str) -> None:
    """Matching names cannot mask missing or malformed aggregate evidence."""
    root = _junit()
    root[0].set("tests", value)
    with pytest.raises(ValueError, match=r"JUnit|terminal totals"):
        lane.terminals(tostring(root), 0)


@pytest.mark.parametrize("raw", [b"", b"<broken", b"<other/>", b"<testsuites/>"])
def test_missing_or_malformed_junit_is_refused(raw: bytes) -> None:
    """No default success is supplied when the result document is unavailable."""
    with pytest.raises(
        (ValueError, ElementTree.ParseError), match=r"JUnit|syntax|no element|unclosed"
    ):
        lane.terminals(raw, 0)


def _provenance(version: str) -> dict:
    """Supply synthetic provenance independently of the native capture helper.

    Returns
    -------
    dict
        A closed metadata fixture; no native tool or mount assertion.
    """
    return {
        "toolchain": {
            "version": version,
            "host": "x86_64-unknown-linux-gnu",
            "root": "/synthetic/toolchain",
            "stdlib": {"libstd-control.rlib": "a" * 64},
        },
        "rustup": {
            "path": "/synthetic/rustup",
            "version": "rustup 1.28.0",
            "sha256": "b" * 64,
        },
        "mount": {
            "id": 28,
            "flags": os.ST_RELATIME,
            "filesystem": "ext4",
            "entry": "28 1 8:1 / / rw,relatime - ext4 /dev/test rw\n",
            "atime_class": "coalesced",
        },
    }


def _observations() -> list[dict]:
    """Supply a valid observation stream for parser mutation controls.

    Returns
    -------
    list[dict]
        Synthetic protocol records, not a native acceptance witness.
    """
    rows = []
    for index, (version, profile) in enumerate(lane.EXPECTED.values()):
        name = f"case-{index}"
        rows.extend((
            {"case": name, "version": version, "vector": profile},
            {"native_provenance": _provenance(version)},
        ))
        rows.extend(_programs(version))
        rows.extend(_workload(version, profile))
        rows.extend((
            {
                "removed": ["debug/owned"],
                "retained": {"debug/kept": "digest"},
                "mount_id": 28,
            },
            {"case": name, "teardown": True},
        ))
    return rows


def _programs(version: str) -> list[dict]:
    """Enumerate independent synthetic programme records.

    Returns
    -------
    list[dict]
        Three correctly shaped records, with no native execution claim.
    """
    records = []
    commits = {
        "1.96.0": "30a34c682",
        "1.97.1": "c980f4866",
        "1.98.1": "797e8a9bc",
        "1.99.1": "5f94df478",
        "1.100.1": "3acc79c0c",
    }
    for program in ("cargo", "rustc", "rustdoc"):
        commit = commits[version].ljust(40, "0") if program == "cargo" else "c" * 40
        records.append({
            "program": program,
            "digest": "d" * 64,
            "version": (
                f"{program} {version} (synthetic)\nrelease: {version}\n"
                f"host: x86_64-unknown-linux-gnu\ncommit-hash: {commit}"
            ),
        })
    return records


def _workload(version: str, vector: str) -> list[dict]:
    """Supply a literal fixture sequence independent from the validator.

    Returns
    -------
    list[dict]
        Fixed protocol rows with no compiler invocation.
    """
    records = []
    # Independent fixture protocol: do not call the production validator's
    # sequence constructor to manufacture its own passing expectation.
    words = [
        "build",
        "check",
        "test",
        "build",
        "build",
        "build",
        "check",
        "test",
        "build",
        "build",
    ]
    if vector == "check":
        words = ["check", "check", "build"]
    elif vector == "host" and version in {"1.99.1", "1.100.1"}:
        words += ["clean", "build"]
    for word in words:
        argv = ["cargo", word]
        if word in {"build", "check"} and vector != "check":
            argv.append("--all-targets")
        match vector:
            case "custom":
                argv += ["--profile", "acceptance"]
            case "triple":
                argv += ["--target", "x86_64-unknown-linux-gnu"]
        argv.append("--offline")
        if word != "clean":
            argv += ["-j1", "--message-format=json"]
        records.append({"argv": argv, "status": 0})
    return records


def _stream(rows: list[dict]) -> str:
    """Encode only the labelled protocol.

    Returns
    -------
    str
        For example, pytest's unrelated output is not a recovery observation.
    """
    return "\n".join("recovery-receipt " + json.dumps(row) for row in rows)


@pytest.mark.parametrize("kind", ["stdlib", "rustup"])
def test_valid_but_changed_input_hashes_cannot_hide_between_cases(kind: str) -> None:
    """Individually complete cases still need stable shared compiler inputs."""
    rows = _observations()
    data = next(row["native_provenance"] for row in rows if "native_provenance" in row)
    if kind == "stdlib":
        data["toolchain"]["stdlib"]["libstd-control.rlib"] = "f" * 64
    else:
        data["rustup"]["sha256"] = "f" * 64
    with pytest.raises(ValueError, match=r"changed (Rustup|toolchain) provenance"):
        lane.observations(_stream(rows))


def test_complete_recovery_stream_has_a_positive_control() -> None:
    """Every synthetic case is attributed and independently requires retirement."""
    assert len(lane.observations(_stream(_observations()))) == 17, (
        "Every synthetic case is attributed and independently requires retirement"
    )


@pytest.mark.parametrize("field", ["teardown", "removed", "argv", "native_provenance"])
def test_a_missing_physical_or_command_observation_is_refused(field: str) -> None:
    """Terminal success alone does not establish actual work or fixture release."""
    rows = _observations()
    rows.pop(next(index for index, row in enumerate(rows) if field in row))
    with pytest.raises(
        ValueError,
        match=r"retirement|removal|command|observation|row|retained|provenance",
    ):
        lane.observations(_stream(rows))


@pytest.mark.parametrize(
    "kind", ["unattributed", "duplicate", "failed", "retained", "late", "empty-argv"]
)
def test_inconsistent_recovery_evidence_cannot_publish(kind: str) -> None:
    """Each corruption starts from the same unmodified passing sibling."""
    rows = _observations()
    match kind:
        case "unattributed":
            rows.insert(0, {"note": "before case"})
        case "duplicate":
            rows.insert(1, rows[0].copy())
        case "late":
            rows.append({"note": "after retirement"})
        case _:
            key = "retained" if kind == "retained" else "argv"
            row = next(row for row in rows if key in row)
            if kind == "failed":
                row["status"] = 1
            else:
                row[key] = {} if kind == "retained" else []
    with pytest.raises(
        ValueError,
        match=r"retirement|removal|command|observation|row|retained|provenance",
    ):
        lane.observations(_stream(rows))


def test_complete_small_files_refuse_links_and_overflow(tmp_path: Path) -> None:
    """Qualification reuses bounded no-follow reads, including the exact limit."""
    path = tmp_path / "receipt"
    path.write_bytes(b"1234")
    assert lane.small(path, 4) == b"1234", (
        "Qualification reuses bounded no-follow reads, including the exact limit"
    )
    with pytest.raises(ValueError, match="oversized"):
        lane.small(path, 3)
    alias = tmp_path / "alias"
    alias.symlink_to(path)
    with pytest.raises(ValueError, match="unavailable"):
        lane.small(alias, 4)
