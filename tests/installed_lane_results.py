"""Judge hosted installed recovery evidence against an independent case set.

The controller uses these checks after pytest; collection cannot define success.
Only this qualification lane reuses them. Actual removal and rebuild assertions
remain in the existing installed BDD harness, rather than a duplicate model.
"""

import collections
import json
import typing as typ

import installed_native_provenance as provenance
from defusedxml import ElementTree
from installed_wheel import require

from rust_cleanup.bounded_reads import DISCARD, read_prefix

if typ.TYPE_CHECKING:
    from pathlib import Path

MIB = 1024**2
LOG_LIMIT = 16 * MIB
XML_LIMIT = 4 * MIB
OBSERVATION_LIMIT = 4000
VERSIONS = ("1.96.0", "1.97.1", "1.98.1", "1.99.1", "1.100.1")
EXPECTED = {
    f"test_workspace_recovers[{vector}-{version}]": (version, vector)
    for vector in ("host", "custom", "triple")
    for version in VERSIONS
} | {
    f"test_check_only_recovers_before_conditional_lock_creation[{version}]": (
        version,
        "check",
    )
    for version in ("1.99.1", "1.100.1")
}
CONTROL_NAMES = frozenset({
    "test_freshness_requires_the_actual_probe",
    "test_an_incomplete_repeat_is_not_fresh",
    "test_exact_deletion_includes_the_complement[missed]",
    "test_exact_deletion_includes_the_complement[excess]",
    "test_recovery_needs_exact_effects_and_a_fresh_repeat",
    "test_dep_info_is_tied_to_the_actual_profile_and_bytes",
    "test_changed_executable_cannot_hide_behind_metadata",
})
CONTROL_SELECTORS = tuple(
    "tests/test_installed_recovery_controls.py::" + name
    for name in sorted({name.partition("[")[0] for name in CONTROL_NAMES})
)


def small(path: Path, limit: int) -> bytes:
    """Reuse the bounded no-follow reader for a complete qualification file.

    Returns
    -------
    bytes
        The entire file; for example, a linked or oversized JUnit is refused.
    """
    data = read_prefix(path, limit + 1, DISCARD)
    require(
        data is not None and len(data) <= limit, f"unavailable or oversized {path.name}"
    )
    return typ.cast("bytes", data)


def terminals(data: bytes, status: int) -> list[str]:
    """Require exactly the independently named successful terminal cases.

    Returns
    -------
    list[str]
        Sorted identities. A zero exit with one skipped case is still refused.
    """
    return _terminals(data, status, frozenset(EXPECTED), "test_installed_recovery")


def semantic_controls(data: bytes, status: int) -> list[str]:
    """Require all named existing corruption controls, without a skipped sibling.

    Returns
    -------
    list[str]
        Seven host-free cases, kept separate from the seventeen native positives.
    """
    return _terminals(data, status, CONTROL_NAMES, "test_installed_recovery_controls")


def _terminals(
    data: bytes, status: int, expected: frozenset[str], module: str
) -> list[str]:
    """Check the fixed caller's suite, terminal identities and successful outcomes.

    Returns
    -------
    list[str]
        Sorted complete identities; callers cannot obtain partial success.
    """
    require(type(status) is int and status == 0, "pytest did not succeed")
    require(len(data) <= XML_LIMIT and b"<!DOCTYPE" not in data, "unsupported JUnit")
    root = ElementTree.fromstring(data)
    require(root.tag in {"testsuite", "testsuites"}, "unexpected JUnit root")
    suites = list(root.iter("testsuite"))
    require(bool(suites), "missing JUnit suite")
    counts = collections.Counter()
    for suite in suites:
        for field in ("tests", "errors", "failures", "skipped"):
            value = suite.get(field)
            require(value is not None and value.isdecimal(), f"invalid JUnit {field}")
            counts[field] += int(typ.cast("str", value))
    require(
        counts == {"tests": len(expected), "errors": 0, "failures": 0, "skipped": 0},
        "incomplete terminal totals",
    )
    cases = list(root.iter("testcase"))
    names = [case.get("name", "") for case in cases]
    require(
        len(names) == len(set(names)) == len(expected),
        "duplicate or missing terminal case",
    )
    require(set(names) == expected, "unexpected terminal identity")
    for case in cases:
        require(
            case.get("classname") in {"tests." + module, module},
            "foreign terminal class",
        )
        require(
            all(case.find(kind) is None for kind in ("failure", "error", "skipped")),
            "unsuccessful terminal case",
        )
    return sorted(names)


def observations(text: str) -> dict[str, list[dict]]:
    """Join actual streamed observations to each independently expected row.

    Returns
    -------
    dict
        Per-case records; for example, a missing teardown cannot qualify.
    """
    require(len(text.encode()) <= LOG_LIMIT, "oversized recovery log")
    rows: dict[str, list[dict]] = {}
    labels: dict[tuple[str, str], str] = {}
    active: str | None = None
    count = 0
    for line in text.splitlines():
        if not line.startswith("recovery-receipt "):
            continue
        count += 1
        require(count <= OBSERVATION_LIMIT, "recovery observation overflow")
        row = json.loads(line.removeprefix("recovery-receipt "))
        require(isinstance(row, dict), "invalid recovery observation")
        if {"case", "version", "vector"} <= row.keys():
            label, active = _label(row)
            require(label not in labels, "unexpected or repeated recovery row")
            require(active not in rows, "repeated physical case")
            labels[label] = active
            rows[active] = []
        require(active is not None, "unattributed recovery observation")
        rows[typ.cast("str", active)].append(row)
    require(set(labels) == set(EXPECTED.values()), "missing recovery row")
    for label, case in labels.items():
        _complete(label, case, rows[case])
    _same_inputs(rows)
    return rows


def _same_inputs(rows: dict[str, list[dict]]) -> None:
    """Keep repeated toolchain and Rustup identities stable across complete cases."""
    values = [
        row["native_provenance"]
        for records in rows.values()
        for row in records
        if "native_provenance" in row
    ]
    rustup = values[0]["rustup"]
    known: dict[str, dict] = {}
    for data in values:
        require(data["rustup"] == rustup, "changed Rustup provenance")
        tool = data["toolchain"]
        require(
            known.setdefault(tool["version"], tool) == tool,
            "changed toolchain provenance",
        )


def _label(row: dict) -> tuple[tuple[str, str], str]:
    """Validate the complete case anchor before attributing any observation.

    Returns
    -------
    tuple
        Expected version/profile and a safe physical case basename.
    """
    require(
        all(isinstance(row[key], str) for key in ("case", "version", "vector")),
        "invalid recovery identity",
    )
    label = row["version"], row["vector"]
    require(label in EXPECTED.values(), "unexpected or repeated recovery row")
    require(
        row["case"].startswith("case-") and "/" not in row["case"], "invalid case name"
    )
    return label, row["case"]


def _complete(label: tuple[str, str], name: str, rows: list[dict]) -> None:
    """Require retirement, exact effects and every successful native command."""
    _retired(name, rows)
    _removed(label[1], rows)
    _commands(label, rows)
    _provenance(label[0], rows)


def _provenance(version: str, rows: list[dict]) -> None:
    """Require the actual case's retained toolchain and mount provenance."""
    records = [row["native_provenance"] for row in rows if "native_provenance" in row]
    removed = next(row for row in rows if "removed" in row)
    require(len(records) == 1, "missing native provenance")
    provenance.validate(records[0], version, removed["mount_id"])


def _retired(name: str, rows: list[dict]) -> None:
    """Reject omitted, repeated or premature physical case retirement."""
    ended = [row for row in rows if "teardown" in row]
    require(
        len(ended) == 1
        and ended[0].get("case") == name
        and ended[0]["teardown"] is True,
        "missing case retirement",
    )
    require(rows[-1] == ended[0], "observations after case retirement")


def _removed(vector: str, rows: list[dict]) -> None:
    """Require positive removal and the workspace's preserved-output control."""
    removed = [row for row in rows if "removed" in row and "retained" in row]
    require(
        len(removed) == 1 and bool(removed[0]["removed"]), "missing positive removal"
    )
    require(
        isinstance(removed[0]["retained"], dict), "invalid retained-output evidence"
    )
    if vector != "check":
        require(bool(removed[0]["retained"]), "missing retained-output control")


def _is_cargo(row: dict) -> bool:
    """Validate command evidence before selecting non-version Cargo calls.

    Returns
    -------
    bool
        A real argv labelled Cargo; malformed command records always refuse.
    """
    if "argv" not in row:
        return False
    argv = row["argv"]
    require(
        isinstance(argv, list)
        and bool(argv)
        and all(isinstance(word, str) for word in argv),
        "invalid command evidence",
    )
    return argv[0] == "cargo" and "-vV" not in argv


def _commands(label: tuple[str, str], rows: list[dict]) -> None:
    """Require the case's complete successful build/check/test/clean sequence."""
    commands = [row for row in rows if _is_cargo(row)]
    version, vector = label
    expected = 10
    if vector == "check":
        expected = 3
    elif vector == "host" and version in VERSIONS[-2:]:
        expected = 12
    require(
        len(commands) == expected
        and all(
            type(row.get("status")) is int and row["status"] == 0 for row in commands
        ),
        "incomplete Cargo command evidence",
    )
