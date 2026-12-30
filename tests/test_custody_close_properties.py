"""Generated close-failure histories retain every attempt and primary error."""

import typing as typ
from unittest import mock

import hypothesis as hyp
import pytest
from hypothesis import strategies as st

from rust_cleanup import custody_arm

_FAILURES = st.lists(st.booleans(), min_size=0, max_size=8)


def _owned_history(failures: list[bool]) -> tuple[list[int], list[OSError | None]]:
    """Describe distinct synthetic owned rights and independent close outcomes.

    Returns
    -------
    tuple[list[int], list[OSError | None]]
        For example, two failures retain two different exception identities.
    """
    rights = list(range(20, 20 + len(failures)))
    outcomes = [
        OSError(f"owned close {index}") if fails else None
        for index, fails in enumerate(failures)
    ]
    return rights, outcomes


@hyp.given(_FAILURES)
def test_close_history_attempts_every_right_and_retains_first_failure(
    failures: list[bool],
) -> None:
    """No earlier refusal may skip, repeat or reorder a later close attempt."""
    rights, outcomes = _owned_history(failures)
    closer = mock.Mock(side_effect=outcomes)
    with mock.patch.object(custody_arm.os, "close", closer):
        actual = custody_arm._close_rights(rights)
    assert closer.call_args_list == [mock.call(right) for right in rights], (
        "each owned right needs exactly one ordered attempt"
    )
    expected = next((error for error in outcomes if error is not None), None)
    assert actual is expected, "retain the original first cleanup failure"


@hyp.given(_FAILURES)
def test_validation_history_retains_primary_and_bounded_cleanup_context(
    failures: list[bool],
) -> None:
    """Cleanup contributes a note only when it fails, preserving primary identity."""
    rights, outcomes = _owned_history(failures)
    closer = mock.Mock(side_effect=outcomes)
    primary = OSError("owned primary validation failure")
    with (
        mock.patch.object(
            custody_arm, "_receive_arm", return_value=(b"arm", rights, 0)
        ),
        mock.patch.object(custody_arm, "_accept_arm", side_effect=primary),
        mock.patch.object(custody_arm.os, "close", closer),
        pytest.raises(OSError, match="owned primary") as caught,
    ):
        custody_arm.receive_scope_or_close_rights(typ.cast("typ.Any", None))
    assert caught.value is primary, "cleanup cannot replace the validation failure"
    assert closer.call_args_list == [mock.call(right) for right in rights], (
        "validation failure must not hide any owned-right close"
    )
    expected = ["Received custody rights cleanup also failed"] if any(failures) else []
    assert getattr(primary, "__notes__", []) == expected, (
        "cleanup context must be present exactly once on failure and absent otherwise"
    )
