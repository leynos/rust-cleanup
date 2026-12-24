"""Drift checks for the combined-cleanup contracts.

The types in :mod:`rust_cleanup.artefact_contracts` are the one representation
of the names, defaults, and bounds. These tests fail when the worked cases, the
proposed policy file, or design section 11 disagree with them. Rules over
generated inputs are in ``test_combined_properties.py``.
"""

import collections
import json
import re
import tomllib
import typing as typ
from pathlib import Path, PurePosixPath

import pytest

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.activity import ActivityInspection
from rust_cleanup.artefact_contracts import SECONDS_PER_DAY as DAY
from rust_cleanup.config import ConfigError
from rust_cleanup.config_loading import load_config

DOCS = Path(__file__).parents[1] / "docs"
CASES = json.loads((DOCS / "design/combined-sweep-cases.json").read_text("utf-8"))
POLICY_TEXT = (DOCS / "design/artefact-policy-proposal.toml").read_text("utf-8")
DESIGN = (DOCS / "design-doc.md").read_text("utf-8")
NOW = CASES["time_model"]["now_seconds"]

# Keys every case of a section must have.
REQUIRED_KEYS = {
    "limit_cases": "name mode mode_ttl_seconds command_line file expected_days",
    "age_cases": "name stale_after_days fingerprint_times_seconds "
    "directory_mtimes_seconds expected",
    "lock_cases": "name required conditional present expected",
    "preview_cases": "name eligible_groups unit_state lock_shortfall "
    "lock_shortfall_groups expected_planned expected_preserved",
    "name_cases": "name expected_hash",
    "plan_cases": "name whole_selected target_guard partial_supported old_groups "
    "expected_whole_operations expected_group_operations",
    "pressure_cases": "name exit_percent usage_readings expected_next_action",
    "concurrency_cases": "name expected",
}
# The only keys a case may omit, by the named case that must still carry them.
OPTIONAL_KEYS = {
    "pressure_cases": {"partial-failure-reread": "group_result"},
    "concurrency_cases": {
        "independent-target-progress": "active_targets idle_reclaimable_targets",
        "shared-target-active": "active_targets old_groups_in_shared_target",
        "build-starts-after-planning": "guard_result",
        "unknown-lock-protocol": "guard_result",
        "guard-state-unreadable": "guard_result",
        "same-invocation-lock": "cleaner_invocations",
        "cancelled-batch": "guard_result",
    },
}
# Every reason a preview must be shown to report.
PREVIEW_REASONS = {
    "lease-held",
    "lease-unknown",
    "whole-target-in-unit",
    "batch-group-cap",
    "guard-lock-missing",
    "guard-lock-unlisted",
}


def _cases(section: str) -> list[object]:
    """Return one section of the case file as named pytest parameters.

    Returns
    -------
    list[object]
        One parameter per case, identified by the case name.
    """
    return [pytest.param(case, id=case["name"]) for case in CASES[section]]


def _group(target: str, last_used: float | None = 0.0) -> contracts.ArtefactGroup:
    """Build a memberless group below ``target``.

    Returns
    -------
    contracts.ArtefactGroup
        A per-unit group with a fixed profile and hash.
    """
    return contracts.ArtefactGroup(
        target=Path(target),
        profile=PurePosixPath("debug"),
        hash="0123456789abcdef",
        layout=vocabulary.GroupLayout.PER_UNIT,
        last_used=last_used,
    )


def test_case_file_has_exactly_the_known_sections_and_keys() -> None:
    """A renamed, added, or dropped section or key is a failure."""
    assert CASES["schema_version"] == 2, "unexpected schema version"
    top = {"schema_version", "status", "time_model"}
    assert set(CASES) == set(REQUIRED_KEYS) | top, "unknown or missing section"
    for section, required in REQUIRED_KEYS.items():
        optional = OPTIONAL_KEYS.get(section, {})
        assert set(optional) <= {case["name"] for case in CASES[section]}, section
        for case in CASES[section]:
            keys = set(required.split()) | set(optional.get(case["name"], "").split())
            assert set(case) == keys, f"{section}: {case['name']}"
    assert CASES["time_model"]["day_seconds"] == DAY, "day length differs"


@pytest.mark.parametrize("case", _cases("limit_cases"))
def test_limit_cases_follow_precedence_and_whole_days(case: dict) -> None:
    """Command line beats file beats default, and only whole days are accepted."""
    default = f"{contracts.DEFAULT_ARTEFACT_POLICY.stale_after_days}d"
    text = case["command_line"] or case["file"] or default
    match = re.fullmatch(r"([1-9][0-9]*)d", text)

    expected = int(match[1]) if match else None
    assert case["expected_days"] == expected, "precedence or unit rule differs"
    if match:
        policy = contracts.ArtefactPolicy(stale_after_days=case["expected_days"])
        assert policy.stale_after_days == case["expected_days"], "days"


@pytest.mark.parametrize("days", [0, -1, 1.5, True])
def test_policy_cannot_hold_anything_but_positive_whole_days(days: object) -> None:
    """A sub-day or non-positive limit is unrepresentable."""
    with pytest.raises(ConfigError, match="whole days"):
        contracts.ArtefactPolicy(stale_after_days=typ.cast("int", days))


@pytest.mark.parametrize("case", _cases("age_cases"))
def test_age_cases(case: dict) -> None:
    """Every worked age case agrees with the eligibility rule."""
    policy = contracts.ArtefactPolicy(stale_after_days=case["stale_after_days"])
    last_used = contracts.group_last_used(
        tuple((atime, mtime) for atime, mtime in case["fingerprint_times_seconds"]),
        tuple(case["directory_mtimes_seconds"]),
    )
    result = contracts.is_artefact_eligible(last_used, NOW, policy)

    verdict = {True: "eligible", False: "keep", None: "unknown"}[result]
    assert verdict == case["expected"], "age rule differs from the case"


@pytest.mark.parametrize("case", _cases("lock_cases"))
def test_lock_cases(case: dict) -> None:
    """A missing required or unlisted lock is the only visible shortfall."""
    locks = vocabulary.LockSet(
        frozenset(case["required"]), frozenset(case["conditional"])
    )

    shortfall = vocabulary.lock_file_shortfall(frozenset(case["present"]), locks)

    assert shortfall == case["expected"], "lock rule differs from the case"


@pytest.mark.parametrize(
    ("required", "conditional"), [((), ()), (("a",), ("a",))], ids=["empty", "both"]
)
def test_lock_set_rejects_meaningless_sets(
    required: tuple[str, ...], conditional: tuple[str, ...]
) -> None:
    """A lock set needs a required name, and a name has one role."""
    with pytest.raises(ValueError, match="lock"):
        vocabulary.LockSet(frozenset(required), frozenset(conditional))


@pytest.mark.parametrize("case", _cases("plan_cases"))
def test_selected_whole_targets_expect_no_groups(case: dict) -> None:
    """A selected parent, even one invalidated later, has no group operations."""
    if case["whole_selected"]:
        assert case["expected_group_operations"] == 0, "descendant planned"


def test_legacy_activity_supplies_no_partial_candidates() -> None:
    """An injected activity adapter alone cannot authorize group pruning."""
    activity = ActivityInspection(1.0, uncertain=False)
    inventory = contracts.TargetInventory.from_activity(Path("/t"), activity)

    reason = vocabulary.PreservationReason.INVENTORY_UNAVAILABLE
    assert (inventory.activity, inventory.groups) == (activity, ()), "candidates"
    assert inventory.unavailable is reason, "missing reason for no evidence"
    with pytest.raises(ValueError, match="unavailable"):
        contracts.TargetInventory(
            Path("/t"),
            activity,
            groups=(_group("/t"),),
            unavailable=inventory.unavailable,
        )


@pytest.mark.parametrize(
    ("state", "reason", "members"),
    [
        ("preserved", None, 0),
        ("completed", "guard-busy", 0),
        ("planned", None, 1),
    ],
)
def test_disposition_rejects_contradictions(
    state: str, reason: str | None, members: int
) -> None:
    """Only preserved groups carry a reason; only attempts remove members."""
    with pytest.raises(ValueError, match="disposition"):
        contracts.GroupDisposition(
            _group("/t"),
            vocabulary.GroupState(state),
            reason=vocabulary.PreservationReason(reason) if reason else None,
            completed_members=(PurePosixPath("out"),) * members,
        )


@pytest.mark.parametrize("case", _cases("preview_cases"))
def test_preview_cases_respect_reasons_and_bounds(case: dict) -> None:
    """Ineligible profiles use no slot; unit vetoes and the cap preserve."""
    expected: collections.Counter[str] = collections.Counter()
    if case["lock_shortfall"]:
        expected[case["lock_shortfall"]] = case["lock_shortfall_groups"]
    planned = case["eligible_groups"]
    if case["unit_state"] != "free":
        expected[case["unit_state"]] += planned
        planned = 0
    elif planned > contracts.BATCH_MAX_GROUPS:
        expected["batch-group-cap"] = planned - contracts.BATCH_MAX_GROUPS
        planned = contracts.BATCH_MAX_GROUPS

    actual = (case["expected_planned"], case["expected_preserved"])

    assert actual == (planned, expected), "preview differs from the rules"
    assert all(vocabulary.PreservationReason(reason) for reason in expected), "code"


def test_preview_cases_cover_every_preview_reason() -> None:
    """Dropping the only case for a reason is a failure."""
    shown = {
        reason
        for case in CASES["preview_cases"]
        for reason in case["expected_preserved"]
    }

    assert shown == PREVIEW_REASONS, "preview reasons differ"


def test_concurrency_cases_cover_every_guard_result() -> None:
    """The case file names each guard result and no other."""
    named = {
        case["guard_result"]
        for case in CASES["concurrency_cases"]
        if "guard_result" in case
    }

    results = {result.value for result in vocabulary.GuardResult}
    assert named == results, "guard results differ"


def test_policy_file_shows_the_contract_defaults(tmp_path: Path) -> None:
    """The proposed settings match the types and are still not accepted."""
    policy = contracts.DEFAULT_ARTEFACT_POLICY
    table = tomllib.loads(POLICY_TEXT)["cleanup"]["artefacts"]
    default_line = f'# stale_after = "{policy.stale_after_days}d"'
    snippet = DESIGN.split("### 11.3.")[1].split("```toml\n")[1].split("```")[0]

    assert table == {"enabled": policy.enabled}, "policy file differs"
    assert default_line in POLICY_TEXT, "policy file shows another default"
    assert default_line in snippet, "design shows another default"
    assert tomllib.loads(snippet)["cleanup"]["artefacts"] == table, "snippet"
    config = tmp_path / "config.toml"
    config.write_text(POLICY_TEXT, "utf-8")
    with pytest.raises(ConfigError):
        load_config(config)


def _codes(text: str) -> set[str]:
    """Return the backticked words of ``text``.

    Returns
    -------
    set[str]
        The codes the passage names.
    """
    return set(re.findall(r"`([^`]+)`", text))


def _passage(start: str, end: str) -> str:
    """Return the design section 11 text between two markers, on one line.

    Returns
    -------
    str
        The passage after ``start`` and before ``end``.
    """
    section = DESIGN.split("\n## 11.")[1].split("\n## 12.")[0]
    flat = " ".join(section.split())
    return flat.split(start, 1)[1].split(end, 1)[0]


def test_design_defines_the_same_guard_results_and_atime_classes() -> None:
    """The defining passages and the enums name the same tokens."""
    results = _passage("Introduce an explicit", "profile guard result")
    classes = _passage("The result is:", "Human-readable output")
    listed = set(re.findall(r"- `([a-z]+)` (?:when|otherwise|\()", classes))

    assert _codes(results) == {result.value for result in vocabulary.GuardResult}, (
        "guard results differ"
    )
    assert listed == {item.value for item in vocabulary.AtimeClass}, "atime classes"


def test_design_defines_the_same_preservation_reasons() -> None:
    """A code in either the design's lists or the enum alone is a failure."""
    atime = _passage("The reason codes are", "`nodiratime`")
    others = _passage("the reasons are:", "Retain the current exit-status")
    enum = {reason.value for reason in vocabulary.PreservationReason}

    assert _codes(atime) | _codes(others) == enum, "preservation reasons differ"


def test_design_states_the_batch_bounds() -> None:
    """Design section 11 states both batch bounds."""
    section = " ".join(DESIGN.split("\n## 11.")[1].split("\n## 12.")[0].split())

    assert f"{contracts.BATCH_MAX_GROUPS} groups" in section, "group bound"
    assert f"{contracts.BATCH_MAX_HOLD_SECONDS:g} seconds" in section, "time bound"
