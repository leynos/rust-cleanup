"""Worked cases for the combined-cleanup contracts.

The types in :mod:`rust_cleanup.artefact_contracts` are the one representation
of the names, defaults, and bounds. These tests fail when the worked cases
disagree with them. The policy file and design section 11 are checked in
``test_combined_design.py``, and rules over generated inputs are in
``test_combined_properties.py``.
"""

import collections
import dataclasses
import json
import operator
import typing as typ
from pathlib import Path, PurePosixPath

import pytest

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.activity import ActivityInspection, partial_inventory
from rust_cleanup.artefact_contracts import SECONDS_PER_DAY as DAY
from rust_cleanup.config import ConfigError
from rust_cleanup.config_loading import load_config
from rust_cleanup.pressure import FilesystemIdentity
from rust_cleanup.reclaim import TargetCandidate, is_eligible

DOCS = Path(__file__).parents[1] / "docs"
CASES = json.loads((DOCS / "design/combined-sweep-cases.json").read_text("utf-8"))
NOW = CASES["time_model"]["now_seconds"]

FILESYSTEM = FilesystemIdentity(Path("/"), 1)
# How the case file words each strategy's age boundary.
TIME_RULES = {
    "whole_target_eligible_when": "mtime_age > ttl",
    "artefact_eligible_when": "last_use_age >= limit",
}
COMPARISONS = {">": operator.gt, ">=": operator.ge}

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
    "lease-custody-pending",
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


def _group(target: str) -> contracts.ArtefactGroup:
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
        use=contracts.UseEvidence(((0.0, 0.0),)),
    )


def test_case_file_has_exactly_the_known_sections_and_keys() -> None:
    """A renamed, added, or dropped section or key is a failure."""
    assert CASES["schema_version"] == 2, "unexpected schema version"
    top = {"schema_version", "status", "time_model"}
    assert set(CASES) == set(REQUIRED_KEYS) | top, "unknown or missing section"
    for section, required in REQUIRED_KEYS.items():
        optional = OPTIONAL_KEYS.get(section, {})
        assert CASES[section], f"{section}: no cases"
        assert set(optional) <= {case["name"] for case in CASES[section]}, section
        for case in CASES[section]:
            keys = set(required.split()) | set(optional.get(case["name"], "").split())
            assert set(case) == keys, f"{section}: {case['name']}"
    time_model = dict(CASES["time_model"])
    assert time_model.pop("now_seconds") > 0, "captured time"
    assert time_model.pop("day_seconds") == DAY, "day length differs"
    assert time_model == TIME_RULES, "time model keys or comparisons differ"


@pytest.mark.parametrize("past_limit", [-1, 0, 1], ids=["under", "at", "over"])
def test_time_model_comparisons_are_the_ones_the_code_makes(past_limit: int) -> None:
    """Each worded comparison agrees with its strategy around the boundary."""
    holds = {
        key: COMPARISONS[rule.split()[1]]
        for key, rule in CASES["time_model"].items()
        if key in TIME_RULES
    }
    policy = contracts.DEFAULT_ARTEFACT_POLICY
    limit = policy.stale_after_days * DAY
    ttl = CASES["limit_cases"][0]["mode_ttl_seconds"]
    candidate = TargetCandidate(Path("/t"), FILESYSTEM, NOW - (ttl + past_limit))

    last_used = NOW - (limit + past_limit)
    use = contracts.UseEvidence(((last_used, last_used),))
    artefact = contracts.is_artefact_eligible(use, NOW, policy)
    whole = is_eligible(candidate, NOW - ttl)

    expected = holds["artefact_eligible_when"](limit + past_limit, limit)
    assert artefact is expected, "artefact comparison differs"
    expected = holds["whole_target_eligible_when"](ttl + past_limit, ttl)
    assert whole is expected, "whole-target comparison differs"


@pytest.mark.parametrize("case", _cases("limit_cases"))
def test_policy_decides_the_default_and_which_limits_exist(case: dict) -> None:
    """The policy supplies the unset limit and refuses a count of no days."""
    given = [text for text in (case["command_line"], case["file"]) if text]
    days = case["expected_days"]

    if days is not None:
        policy = contracts.ArtefactPolicy(stale_after_days=days)
        assert policy.stale_after_days == days, "days"
        if not given:
            assert policy == contracts.DEFAULT_ARTEFACT_POLICY, "default differs"
        return
    # Units are the parser's to refuse; only a count of days reaches the policy.
    for text in given:
        if text.endswith("d"):
            with pytest.raises(ValueError, match="whole days"):
                contracts.ArtefactPolicy(stale_after_days=int(text[:-1]))


@pytest.mark.parametrize("case", _cases("limit_cases"))
def test_the_loader_resolves_every_limit_case(case: dict, tmp_path: Path) -> None:
    """Each worked precedence and unit case agrees with ``load_config``."""
    path = tmp_path / "config.toml"
    if case["file"]:
        path.write_text(f'[cleanup.artefacts]\nstale_after = "{case["file"]}"\n')
    overrides = {
        f"{case['mode']}_stale_after": case["mode_ttl_seconds"],
        "artefact_stale_after": case["command_line"],
    }

    if case["expected_days"] is None:
        with pytest.raises(ConfigError, match=r"artefact age|must be positive"):
            load_config(path, overrides)
        return
    policy = load_config(path, overrides).artefacts
    assert policy.stale_after_days == case["expected_days"], "resolved age differs"


@pytest.mark.parametrize("days", [0, -1, 1.5, True])
def test_policy_cannot_hold_anything_but_positive_whole_days(days: object) -> None:
    """A sub-day or non-positive limit is unrepresentable."""
    with pytest.raises(ValueError, match="whole days"):
        contracts.ArtefactPolicy(stale_after_days=typ.cast("int", days))


@pytest.mark.parametrize("enabled", [0, 1, "false", None])
def test_policy_switch_can_only_be_a_boolean(enabled: object) -> None:
    """A value that only reads as on or off is unrepresentable."""
    with pytest.raises(ValueError, match="true or false"):
        contracts.ArtefactPolicy(enabled=typ.cast("bool", enabled))


@pytest.mark.parametrize("case", _cases("age_cases"))
def test_age_cases(case: dict) -> None:
    """Every worked age case agrees with the eligibility rule."""
    policy = contracts.ArtefactPolicy(stale_after_days=case["stale_after_days"])
    use = contracts.UseEvidence(
        tuple((atime, mtime) for atime, mtime in case["fingerprint_times_seconds"]),
        tuple(case["directory_mtimes_seconds"]),
    )
    result = contracts.is_artefact_eligible(use, NOW, policy)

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
def test_plan_cases_describe_plans_that_can_be_built(case: dict) -> None:
    """The expected counts make a plan, which takes no group below a whole one."""
    whole = contracts.WholeTargetOperation(Path("/t"))

    plan = contracts.OperationPlan(
        FILESYSTEM,
        whole=(whole,) * case["expected_whole_operations"],
        groups=(_group("/t"),) * case["expected_group_operations"],
    )

    if plan.whole:
        with pytest.raises(ValueError, match="whole-target"):
            dataclasses.replace(plan, groups=(_group("/t/below"),))


@pytest.mark.parametrize("case", _cases("plan_cases"))
def test_plan_case_data_gives_a_selected_target_no_groups(case: dict) -> None:
    """Check the data only where no plan can: an invalidated whole operation.

    Such a case expects no operation at all, so the contract has nothing to
    refuse; not falling back to groups is the planner's rule.
    """
    if case["whole_selected"]:
        assert case["expected_group_operations"] == 0, "descendant planned"


@pytest.mark.parametrize(
    ("inspection", "carried"),
    [
        (ActivityInspection(1.0, uncertain=False), 1.0),
        (ActivityInspection(float("-inf"), uncertain=False), float("-inf")),
        (ActivityInspection(None, uncertain=True), None),
        (ActivityInspection(1.0, uncertain=True), None),
    ],
    ids=["established", "empty", "uncertain", "uncertain-with-a-value"],
)
def test_partial_inventory_supplies_no_partial_candidates(
    inspection: ActivityInspection, carried: float | None
) -> None:
    """An activity adapter alone cannot authorize group pruning."""
    inventory = partial_inventory(Path("/t"), inspection)

    reason = vocabulary.PreservationReason.INVENTORY_UNAVAILABLE
    assert (inventory.newest_mtime, inventory.groups) == (carried, ()), "candidates"
    assert inventory.unavailable is reason, "missing reason for no evidence"


def test_inventory_without_evidence_takes_no_groups() -> None:
    """Unavailable partial evidence and candidates contradict each other."""
    with pytest.raises(ValueError, match="unavailable"):
        contracts.TargetInventory(
            Path("/t"),
            1.0,
            groups=(_group("/t"),),
            unavailable=vocabulary.PreservationReason.INVENTORY_UNAVAILABLE,
        )


def _member(path: str) -> contracts.Member:
    """Build one member of a group.

    Returns
    -------
    contracts.Member
        A member with a fixed identity.
    """
    return contracts.Member(PurePosixPath(path), device=1, inode=2, size=3, mtime_ns=4)


@pytest.mark.parametrize(
    "paths", [("b", "a"), ("a", "a")], ids=["out-of-order", "repeated"]
)
def test_group_refuses_a_manifest_that_is_not_in_path_order(
    paths: tuple[str, str],
) -> None:
    """Revalidation compares manifests, so one tree must have one manifest."""
    manifest = tuple(_member(path) for path in paths)
    ordered = (_member("a"), _member("a/b"), _member("b"))

    with pytest.raises(ValueError, match="path order"):
        dataclasses.replace(_group("/t"), manifest=manifest)
    assert dataclasses.replace(_group("/t"), manifest=ordered).manifest == ordered, (
        "an ordered manifest was changed"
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
def test_preview_case_data_is_consistent_with_the_bounds(case: dict) -> None:
    """Check the data only: nothing renders a preview until roadmap 2.1.

    In the data, ineligible profiles use no slot, and unit states and the group
    cap preserve.
    """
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
