"""Challenge the coverage oracle with complete stage histories and lifecycle faults."""

import itertools
import typing as typ

import pytest
from matrix_contract import AXES
from matrix_pairs import universe
from matrix_receipt import Run, expected_nodes, valid_report, validate_nodes
from test_artefact_preview import make_group
from test_group_pressure_faults import _output
from test_mixed_policy import DAY, NOW, Lab

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from matrix_contract import Levels, Pair

_KEEP = {
    "prior": AXES["prior"],
    "whole_ttl": AXES["whole_ttl"],
    "group_ttl": AXES["group_ttl"],
}
_BUSY = (
    {"owner": ("active", "uncertain")},
    {"owner": ("free",), "lease": ("held", "unknown", "fenced")},
)
_FREE = {"owner": ("free",), "lease": ("free",)}
_OLD = {"layout": AXES["layout"], "evidence": ("equal", "older")}
_PROTOCOL = _OLD | {"protocol": ("present",)}
_KEPT = (
    {"evidence": ("unavailable",)},
    {"evidence": ("recent", "future"), "layout": AXES["layout"]},
    _OLD | {"protocol": ("absent", "unlisted")},
    _PROTOCOL | {"access": ("disabled", "unavailable")},
)
_READY = _PROTOCOL | {"access": ("strict", "coalesced")}
_CLAIM = {"outer": ("acquired",)}
_HELD = _CLAIM | {"guard": ("acquired",), "removal": AXES["removal"]}


def _histories() -> cabc.Iterator[Levels]:
    """Enumerate terminal paths directly without projection or pair predicates.

    Yields
    ------
    dict
        Rectangles of co-observable levels for one terminal path.
    """
    yield _KEEP | {"run": AXES["run"], "usage": ("initial_loss",)}
    measured = _KEEP | {
        "mode": AXES["mode"],
        "activity": AXES["activity"],
        "usage": ("known",),
    }
    pressure = measured | {
        "mode": ("pressure", "critical"),
        "run": ("real",),
        "usage": ("reread_loss",),
    }
    for writer, age in itertools.product((*_BUSY, _FREE), (*_KEPT, _READY)):
        plan = writer | age
        yield measured | plan | {"run": ("dry",)}
        yield pressure | plan | {"activity": ("stale",)}
        if writer != _FREE or age != _READY:
            yield measured | plan | {"run": ("real",)}
    dispatch = measured | _FREE | _READY | {"run": ("real",)}
    yield dispatch | {"outer": ("busy", "unknown", "fenced")}
    yield dispatch | _CLAIM | {"guard": ("busy", "unsupported", "unknown")}
    yield dispatch | _HELD
    yield dispatch | _HELD | {"usage": ("reread_loss",)}


def _check(history: set[Pair], denominator: dict[Pair, str | None]) -> None:
    """Check the exact partition, including the identities of excluded pairs."""
    legal = {p for p, r in denominator.items() if r is None}
    assert history == legal, history ^ legal
    assert len(denominator) == 1311, "unexpected feasible universe size"
    assert all(reason for pair, reason in denominator.items() if pair not in history), (
        "unclassified unreachable pair"
    )


def _feasible() -> set[Pair]:
    """Expand each complete history without using the denominator's predicates.

    Returns
    -------
    set[Pair]
        The distinct pairs witnessed together on at least one terminal path.
    """
    history = set()
    for path in _histories():
        for left, right in itertools.combinations(sorted(path), 2):
            history.update(
                ((left, a), (right, b))
                for a, b in itertools.product(path[left], path[right])
            )
    return history


def test_oracle() -> None:
    """Deleting or inventing an exclusion must change the exact feasible set."""
    history = _feasible()
    denominator = universe(AXES, execution=True)
    _check(history, denominator)
    failures = [
        p for p, reason in denominator.items() if reason == "one group after whole"
    ]
    assert len(failures) == 6, failures
    for pair in failures:
        with pytest.raises(AssertionError):
            _check(history, denominator | {pair: None})
    with pytest.raises(AssertionError):
        _check(history, denominator | {min(history): "invented veto"})


def test_lifecycle() -> None:
    """Reject missing directed evidence even with every matrix node present."""
    expected = sorted(expected_nodes())
    directed = next(node for node in expected if "test_dry_loss[" in node)
    remaining = [n for n in expected if n != directed]
    validate_nodes(expected, len(expected), expected)
    for replacement in ([], [expected[0]], ["other/" + directed]):
        changed = remaining + replacement
        with pytest.raises(AssertionError):
            validate_nodes(changed, len(changed), changed)
    with pytest.raises(AssertionError):
        validate_nodes(expected, len(expected), remaining)
    run = Run()
    run.record(directed, "setup", None)
    run.record(directed, "call", None)
    with pytest.raises(AssertionError, match="incomplete phases"):
        run.finish()
    run.record(directed, "teardown", None)
    with pytest.raises(AssertionError, match="wrong phase"):
        run.record(directed, "teardown", None)
    for outcome in ("failed", "skipped", "passed"):
        report = pytest.TestReport(
            directed, ("test", 1, "test"), {}, outcome, None, "setup"
        )
        if outcome == "passed":
            report.wasxfail = "unexpected pass"
        assert not valid_report(report), report


@pytest.mark.usefixtures("isolate_xdg")
def test_consent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A default age or explicit duration alone never grants mutation consent."""
    for name, flags in (
        ("default", ()),
        ("duration", ("--artefact-stale-after", "1d")),
    ):
        lab = Lab(tmp_path / name, capsys)
        held = lab.target("retained")
        make_group(held, "a", NOW - 4 * DAY)
        lab.command({"a": (82,)}, *flags, status=3)
        assert lab.result.artefact_report is None, lab.errors
        assert _output(held, "a").exists(), held
        assert not lab.leased, lab.leased
