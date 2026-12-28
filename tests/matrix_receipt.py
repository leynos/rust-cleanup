"""Optional serial pytest receipt for the complete matrix and directed cases.

Pass -p matrix_receipt --matrix-receipt=<fresh directory>. The plugin rejects
a partial collection, xdist, skip, xfail, retried phase or missing teardown.
The collector uses pytest reports, never an input status supplied by a row.
A passing session stages pending. Only the calling process can link receipt.json
after it observes successful process termination and verifies the context.
"""

import dataclasses
import hashlib
import importlib.metadata
import json
import os
import platform
import typing as typ
from pathlib import Path

import pytest
from matrix_contract import Manifest, digest, generate, require
from matrix_pairs import verify

import rust_cleanup

DIRECTED = "8b84571b618d18d10ae5cd66c17cc0722208bf227e9482e562db01b7fa51df9a"
EXPECTED_DIRECTED = 57
PHASES = ("setup", "call", "teardown")


if typ.TYPE_CHECKING:
    import collections.abc as cabc


def expected_nodes() -> set[str]:
    """Bind each accepted node to both its module path and parametrization.

    Returns
    -------
    set[str]
        The reviewed serial collection.
    """
    source = Path(__file__).with_name("matrix-nodes.txt").read_bytes()
    require(
        hashlib.sha256(source).hexdigest() == DIRECTED, "changed expected collection"
    )
    nodes = source.decode().splitlines()
    require(
        len(nodes) == len(set(nodes)) == EXPECTED_DIRECTED, "duplicate directed node"
    )
    return set(nodes) | {
        f"test_combined_matrix.py::test_combined_matrix[{key}]" for key in generate()
    }


def validate_nodes(
    collected: list[str], count: int, reports: cabc.Iterable[str]
) -> None:
    """Exclude duplicate, missing and substituted paths before publication."""
    expected = expected_nodes()
    require(
        len(collected) == count == len(expected),
        ("wrong collected count", count, len(expected)),
    )
    require(set(collected) == expected, ("wrong collection", set(collected) ^ expected))
    require(set(reports) == expected, ("wrong reports", set(reports) ^ expected))


def valid_report(report: pytest.TestReport) -> bool:
    """Require an ordinary pass even in setup and teardown.

    Returns
    -------
    bool
        Whether the phase may contribute evidence.
    """
    return report.passed and not hasattr(report, "wasxfail")


def origin(axis: str, value: str | None) -> str:
    """Distinguish script inputs from real leases and policy classifications.

    Returns
    -------
    str
        Origin of this observation, including absent stages.
    """
    match axis, value:
        case _, None:
            return "unreached"
        case (("access" | "owner" | "usage" | "initial"), _):
            return "injected"
        case (
            ("evidence", "unavailable")
            | ("removal", "partial" | "refusal")
            | (_, "unknown")
        ):
            return "injected"
        case (("lease" | "outer" | "guard" | "protocol" | "layout" | "removal"), _):
            return "real"
        case _:
            return "derived"


def _files(directory: Path) -> str:
    """Hash source bytes and relative names, excluding generated caches.

    Returns
    -------
    str
        A deterministic digest independent of the checkout path.
    """
    return digest([
        (
            item.relative_to(directory).as_posix(),
            hashlib.sha256(item.read_bytes()).hexdigest(),
        )
        for item in sorted(directory.rglob("*"))
        if item.suffix in {".py", ".feature"}
    ])


def _context() -> dict[str, str]:
    """Bind a receipt to the runtime and helper files actually on disk.

    Returns
    -------
    dict[str, str]
        The source fingerprints and interpreter version.
    """
    runtime = Path(rust_cleanup.__file__).resolve().parent
    return {
        "runtime": _files(runtime),
        "tests": _files(runtime.parent / "tests"),
        "harness": _files(Path(__file__).parent),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "source_receipt_sha256": hashlib.sha256(
            Path(os.environ["MATRIX_SOURCE"]).read_bytes()
        ).hexdigest(),
        **{
            p: importlib.metadata.version(p)
            for p in ("pytest", "pytest-bdd", "pytest-xdist", "hypothesis")
        },
    }


@dataclasses.dataclass(slots=True)
class Run:
    """Only a complete ordered sequence of phase reports may admit a witness."""

    phases: dict[str, list[str]] = dataclasses.field(default_factory=dict)
    observed: Manifest = dataclasses.field(default_factory=dict)
    directed: list[str] = dataclasses.field(default_factory=list)
    evidence: dict[str, dict] = dataclasses.field(default_factory=dict)

    def record(self, node: str, phase: str, observation: dict | None) -> None:
        """Reject missing and repeated phases before admitting any row."""
        phases = self.phases.setdefault(node, [])
        require(
            len(phases) < len(PHASES) and PHASES[len(phases)] == phase,
            ("wrong phase", node, phase),
        )
        phases.append(phase)
        if phase != "call":
            return
        test = node.rsplit("::", 1)[-1]
        if observation is None:
            require(
                not test.startswith("test_combined_matrix["),
                ("missing matrix observation", node),
            )
            require(
                Path(node.split("::")[0]).name
                in {
                    "test_combined_matrix.py",
                    "test_matrix_review.py",
                    "test_combined_sequences.py",
                    "test_custody_sequences.py",
                    "test_combined_limits.py",
                    "test_combined_forests.py",
                },
                ("missing evidence", node),
            )
            self.directed.append(node)
            return
        name = observation["name"]
        require(test == f"test_combined_matrix[{name}]", ("wrong row", test, name))
        require(name not in self.observed, ("duplicate ID", name))
        self.observed[name] = {view: observation[view] for view in ("setup", "trace")}
        self.evidence[name] = {
            k: observation[k]
            for k in ("status", "reads", "confirmed", "policy", "guards", "terminal")
        }

    def finish(self) -> dict:
        """Check collected evidence against the independent finite universe.

        Returns
        -------
        dict
            A full report whose rows all have a passing teardown.
        """
        for node, phases in self.phases.items():
            require(tuple(phases) == PHASES, ("incomplete phases", node, phases))
        require(
            set(self.directed)
            == expected_nodes()
            - {
                f"test_combined_matrix.py::test_combined_matrix[{key}]"
                for key in self.observed
            },
            "wrong directed IDs",
        )
        coverage = verify(generate(), self.observed)
        return {
            "coverage": coverage,
            "schema": 2,
            "origins": {
                key: {
                    view: {axis: origin(axis, value) for axis, value in row.items()}
                    for view, row in views.items()
                }
                for key, views in self.observed.items()
            },
            "phase_counts": {phase: len(self.phases) for phase in PHASES},
            "expected": sorted(expected_nodes()),
            "consent": "Explicit opt-in. Defaults tested separately.",
            "injections": [
                "time",
                "usage",
                "filesystem identity",
                "process availability",
            ],
            "directed": sorted(self.directed),
            "rows": self.observed,
            "evidence": self.evidence,
        }


class Collector:
    """One process, one fresh output directory and one attempt."""

    def __init__(self, output: Path) -> None:
        """Create exclusively so stale evidence cannot satisfy this request."""
        output.mkdir(mode=0o700)
        self.output = output
        self.context = _context()
        self.run = Run()
        self.invalid = False
        self.collected: list[str] = []

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Bind final node identities independently of the passing reports."""
        self.collected = [item.nodeid for item in session.items]

    def pytest_deselected(self, items: list[pytest.Item]) -> None:
        """Reject a filtered invocation even if every selected item passes."""
        self.invalid |= bool(items)

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Read all three phases, including skips before the test body."""
        if not valid_report(report):
            self.invalid = True
        if self.invalid:
            return
        try:
            self._record(report)
        except (AssertionError, KeyError, TypeError) as error:
            self.invalid = True
            print(f"Invalid matrix evidence {error!s}")

    def _record(self, report: pytest.TestReport) -> None:
        """Separate malformed test evidence from failures of pytest itself."""
        rows = [v for k, v in report.user_properties if k == "matrix"]
        require(len(rows) <= 1, ("duplicate evidence", report.nodeid))
        value = rows[0] if rows else None
        if report.when is None:
            self.invalid = True
            return
        if value is not None and not isinstance(value, dict):
            self.invalid = True
            return
        self.run.record(report.nodeid, report.when, value)

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        """Stage privately because a later hook can still change the process exit."""
        if exitstatus or session.testsfailed:
            return
        if self.invalid or self.context != _context():
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
            return
        try:
            validate_nodes(self.collected, session.testscollected, self.run.phases)
            receipt = self.run.finish()
            receipt["collected"] = self.collected
        except AssertionError as error:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
            print(f"Incomplete matrix receipt {error!s}")
            return
        receipt["context"] = self.context
        body = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
        pending = self.output / "pending"
        with pending.open("x", encoding="utf-8") as stream:
            stream.write(body)


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add an explicit selector for this standalone serial lane."""
    parser.addoption("--matrix-receipt", type=Path, default=None)


def _validate_paths(output: Path) -> None:
    """Require fresh storage and an existing provenance record before collection.

    Raises
    ------
    pytest.UsageError
        For stale output or a missing source record.
    """
    if output.exists() or output.is_symlink():
        msg = "the receipt directory must be fresh"
        raise pytest.UsageError(msg)
    source = os.environ.get("MATRIX_SOURCE")
    if not source or not Path(source).is_file():
        msg = "MATRIX_SOURCE must name the provenance file"
        raise pytest.UsageError(msg)


def pytest_configure(config: pytest.Config) -> None:
    """Do not allow optimized Python, distributed collection or a reused path.

    Raises
    ------
    pytest.UsageError
        For a reused output directory or a non-serial invocation.
    """
    output = config.getoption("--matrix-receipt")
    if output is None:
        return
    inactive = not __debug__ or config.option.collectonly
    if inactive or config.getoption("numprocesses", default=0):
        msg = "a receipt requires serial execution with assertions enabled"
        raise pytest.UsageError(msg)
    _validate_paths(output)
    config.pluginmanager.register(Collector(output), "matrix_recorder")
