"""The contract harnesses and what each of their claims must come to.

:mod:`scripts.verify_contracts` and :mod:`scripts.spread_contracts` search what
``MANIFEST`` lists; the claims themselves are in ``tests/contracts/``.
"""

from pathlib import Path

from scripts.contract_source import Expect, Harness, Target

ROOT = Path(__file__).resolve().parents[1]
HARNESSES = ROOT / "tests" / "contracts"
_ONE, _TWO, _THREE = ((Expect.CONFIRMED,) * count for count in (1, 2, 3))
MANIFEST = (
    Harness(
        HARNESSES / "control_contracts.py",
        (
            Target("narrow_counterexample", (Expect.REFUTED,)),
            Target("unsatisfiable_precondition", (Expect.UNMET,)),
        ),
    ),
    Harness(
        HARNESSES / "default_table_contracts.py",
        (
            Target("entry_below_80", _ONE),
            Target("entry_from_80_below_95", _ONE),
            Target("entry_from_95", _ONE),
            Target("pressure_below_75", _ONE),
            Target("pressure_from_75_below_95", _ONE),
            Target("pressure_from_95", _ONE),
            Target("critical_from_90", _ONE),
            Target("critical_from_75_below_90", _ONE),
            Target("critical_below_75", _ONE),
        ),
    ),
    Harness(
        HARNESSES / "pressure_contracts.py",
        (
            Target("initial_is_critical_at_watermark", _ONE),
            Target("initial_is_not_critical_between", _ONE),
            Target("initial_is_normal_below", _ONE),
            Target("initial_is_not_normal_at_watermark", _ONE),
            Target("entry_from_normal", _ONE),
            Target("entry_from_pressure", _ONE),
            Target("critical_is_held", _ONE),
            Target("below_both_from_normal", _ONE),
            Target("between_entries_from_normal", _ONE),
            Target("below_entry_from_pressure", _ONE),
            Target("critical_is_dropped", _ONE),
            Target("normal_again_from_pressure", _ONE),
            Target("below_exit_from_critical", _ONE),
            Target("from_exit_up_from_critical", _ONE),
            Target("cutoff_follows_mode", _ONE),
            Target("watermark_follows_mode", _ONE),
        ),
    ),
    Harness(
        HARNESSES / "retention_contracts.py",
        (
            Target("eligibility_of_special_ages", _THREE),
            Target("recovery_needs_a_reading", _ONE),
            Target("older_than_the_cutoff", _ONE),
            Target("not_older_than_the_cutoff", _ONE),
            Target("endless_and_unordered_activity", _ONE),
            Target("endless_and_unordered_cutoffs", _ONE),
        ),
    ),
)
