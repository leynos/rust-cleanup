"""Exercise the constrained set through the actual CLI, with private state."""

import contextlib
from pathlib import Path, PurePosixPath

import pytest
from matrix_contract import Row, generate
from matrix_subject import Subject
from matrix_trace import Probe
from profile_guard_support import states
from relisting_support import HASH
from test_mixed_policy import Lab

from rust_cleanup.artefact_contracts import GroupCounts
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

ROWS = generate()
_VETO = {
    "protocol": {"absent": "guard-lock-missing", "unlisted": "guard-lock-unlisted"},
    "access": {"disabled": "atime-disabled", "unavailable": "atime-unreadable"},
    "owner": {"active": "active-build", "uncertain": "active-build"},
    "lease": {
        "held": "lease-held",
        "unknown": "lease-unknown",
        "fenced": "lease-custody-pending",
    },
}
_STOP = {
    "outer": {
        "busy": "lease-held",
        "unknown": "lease-unknown",
        "fenced": "lease-custody-pending",
    },
    "guard": {
        "busy": "guard-busy",
        "unknown": "guard-unknown",
        "unsupported": "guard-lock-missing",
    },
    "removal": {"partial": "removal-failed", "refusal": "removal-failed"},
}
_WARNING = "Warning: some artefact members could not be removed."


def _reason(row: Row, reasons: dict[str, dict[str, str]]) -> str | None:
    """Apply the independent ordered reason table to one unit.

    Returns
    -------
    str | None
        The first applicable reason or None.
    """
    for axis, levels in reasons.items():
        value = row[axis]
        if value in levels:
            return levels[value]
    return None


def _assert_plan(probe: Probe) -> bool:
    """Check prior vetoes, the identity of every slot and the whole schedule.

    Returns
    -------
    bool
        Whether the retained unit owns an executable position.
    """
    subject = probe.subject
    trace = subject.trace
    (fixed,) = probe.frozen
    (plan,) = fixed.filesystems
    expected = [subject.whole] if subject.selected else []
    assert [c.path for c in plan.candidates] == expected, plan
    assert tuple(subject.lab.result) == (2, len(expected)), subject.lab.result
    candidate = trace["evidence"] in {"older", "equal"}
    reason = _reason(trace, _VETO) if candidate else None
    assert fixed.preview.preserved == ({reason: 1} if reason else {}), fixed.preview
    unknown = 2 if trace["mode"] is None else int(trace["evidence"] == "unavailable")
    assert fixed.preview.unexamined == (
        {"inventory-unavailable": unknown} if unknown else {}
    ), fixed.preview
    selected = candidate and not reason
    identities = [
        (r.group.target, r.group.profile, r.group.layout, r.group.hash)
        for r in fixed.preview.planned
    ]
    assert identities == (
        [(subject.target, PurePosixPath("debug"), subject.layout, HASH)]
        if selected
        else []
    ), identities
    return selected


def _assert_terminal(probe: Probe) -> None:
    """Match the final disposition to the frozen group and its owned prefix."""
    trace = probe.subject.trace
    records = probe.subject.lab.result.group_records
    expected = probe.subject.expected_members()
    (actual,) = records
    (planned,) = probe.frozen[0].preview.planned
    assert actual.group == planned.group, actual
    why = _reason(trace, _STOP)
    if trace["outer"] is None:
        assert trace["usage"] == "reread_loss", trace
        why = "usage-unavailable"
    assert actual.reason == why, actual
    assert tuple(map(str, actual.completed_members)) == expected, actual
    state = {"success": "completed", "partial": "failed"}.get(
        trace["removal"], "preserved"
    )
    assert actual.state == state, actual


def _assert_records(probe: Probe, *, selected: bool) -> None:
    """Distinguish planning, execution refusal and confirmed removal."""
    subject = probe.subject
    trace = subject.trace
    report = subject.lab.result.artefact_report
    assert report is not None, subject.lab.result
    assert report.initially_planned == int(selected), report
    records = subject.lab.result.group_records
    executed = selected and not subject.dry
    assert len(records) == int(executed), records
    expected = subject.expected_members()
    if executed:
        _assert_terminal(probe)
    preview = int(selected and subject.dry)
    complete = int(trace["removal"] == "success")
    partial = int(trace["removal"] == "partial")
    assert report.counts == GroupCounts(
        preview,
        complete,
        partial,
        int(executed) - complete - partial,
        len(expected),
        int(bool(preview or expected)),
    ), report
    assert subject.lab.errors.count(_WARNING) == int(
        trace["removal"] in {"refusal", "partial"}
    ), subject.lab.errors


def _assert_boundaries(probe: Probe) -> None:
    """Confirm lease and mount questions, including skipped suffixes."""
    subject = probe.subject
    trace = subject.trace
    attempted = []
    if subject.selected and not subject.dry:
        attempted.append(subject.whole)
    if trace["outer"] is not None:
        attempted.append(subject.target)
    assert probe.attempted == attempted, probe.attempted
    assert probe.guards == ([trace["guard"]] if trace["guard"] else []), probe.guards
    assert probe.mutations == ([HASH] if trace["removal"] else []), probe.mutations
    assert probe.mount_checks == ([trace["access"]] if trace["guard"] else []), (
        probe.mount_checks
    )
    assert (
        not subject.lab.events("artefact_inventory")
        if subject.dry
        else len(subject.lab.events("artefact_inventory")) == 1
    ), subject.lab.errors
    if subject.dry:
        assert not subject.lab.events("artefact_deletion"), subject.lab.errors
    assert set(states(subject.profile).values()) == {"free"}, subject.profile
    status, lease = LeaseRegistry(subject.lab.home / "leases").try_exclusive(
        subject.target
    )
    if lease:
        lease.release()
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, subject.target


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize("name", sorted(ROWS))
def test_combined_matrix(
    name: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    request: pytest.FixtureRequest,
) -> None:
    """Require setup and reached evidence from the same command and subject."""
    row = ROWS[name]
    subject = Subject(Lab(tmp_path, capsys), row["setup"], row["trace"])
    with contextlib.ExitStack() as release:
        probe = Probe(subject, release)
        status = probe.execute()
    assert probe.setup == row["setup"], name
    assert probe.seen == row["trace"], name
    subject.check_disk()
    _assert_records(probe, selected=_assert_plan(probe))
    _assert_boundaries(probe)
    # Only the serial collector consumes rich event objects. Sending them
    # from xdist workers would require a second serialization protocol.
    if not request.config.pluginmanager.hasplugin("matrix_recorder"):
        return
    request.node.user_properties.append((
        "matrix",
        {
            "name": name,
            "setup": probe.setup,
            "trace": probe.seen,
            "status": status,
            "policy": probe.details,
            "guards": probe.guards,
            "terminal": [
                (r.state, r.reason, list(map(str, r.completed_members)))
                for r in subject.lab.result.group_records
            ],
            "reads": [v for _, v in subject.lab.history.reads],
            "confirmed": sum(
                len(r.completed_members) for r in subject.lab.result.group_records
            ),
        },
    ))


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize("prior", ["normal", "pressure", "critical"])
def test_dry_loss(
    prior: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Require the three initial-loss triples absent from the pairwise rows."""
    template = ROWS["80eebe7c8df1"]
    setup = template["setup"] | {"prior": prior}
    trace = template["trace"] | {"prior": prior}
    subject = Subject(Lab(tmp_path, capsys), setup, trace)
    with contextlib.ExitStack() as release:
        probe = Probe(subject, release)
        assert probe.execute() == 0, "dry reading failure must not mutate"
    assert probe.setup == setup, probe.setup
    assert probe.seen == trace, probe.seen
    subject.check_disk()
    _assert_records(probe, selected=_assert_plan(probe))
    _assert_boundaries(probe)
