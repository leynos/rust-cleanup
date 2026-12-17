"""Generated contracts for record revalidation and its failure reasons.

The revalidation rule is a small total function over four facts: whether a
record exists, whether the path still resolves, whether it is the recorded
path, and whether the live identity equals the recorded identity. A parameter
table would cover the cases an author thought of; this property covers the
whole space and asserts the reason is exactly the first fact that differs,
which is the operator-facing contract.
"""

import typing as typ
from pathlib import Path
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup import provenance
from rust_cleanup.provenance import (
    RECORD_ABSENT,
    RECORD_IDENTITY_CHANGED,
    RECORD_MISSING,
    RECORD_PATH_CHANGED,
    RECORD_UNREADABLE,
    OutputRecord,
    RecordCheck,
    revalidate,
)
from rust_cleanup.provenance_identity import DirectoryIdentity

_RECORD = OutputRecord(path=Path("/work/target"), device=1, inode=2, generation=3)
_OTHER = Path("/work/other")


class Facts(typ.NamedTuple):
    """The live facts a revalidation case presents.

    Attributes
    ----------
    resolves : bool
        Whether the live path resolves.
    same_path : bool
        Whether it resolves to the recorded path.
    readable : bool
        Whether the live identity can be read at all.
    mismatch : str
        Which recorded identity field differs: ``device``, ``inode``,
        ``generation``, or ``none``. Each field is varied independently, so a
        regression that stops comparing one of them is observable.
    """

    resolves: bool
    same_path: bool
    readable: bool
    mismatch: str

    def identity(self) -> DirectoryIdentity | None:
        """Return the live identity this case presents.

        Returns
        -------
        DirectoryIdentity | None
            The live identity with exactly one field changed when ``mismatch``
            names it, the recorded identity when ``mismatch`` is ``none``, or
            ``None`` when the identity cannot be read.
        """
        if not self.readable:
            return None
        recorded = {
            "device": _RECORD.device,
            "inode": _RECORD.inode,
            "generation": _RECORD.generation,
        }
        if self.mismatch in recorded:
            recorded[self.mismatch] += 1
        return DirectoryIdentity(
            recorded["device"], recorded["inode"], recorded["generation"], 1
        )


_MISMATCHES = ("none", "device", "inode", "generation")


@settings(max_examples=200, deadline=None)
@given(
    exists=st.booleans(),
    facts=st.tuples(
        st.booleans(),
        st.booleans(),
        st.booleans(),
        st.sampled_from(_MISMATCHES),
    ).map(lambda values: Facts(*values)),
)
def test_revalidation_reports_the_first_differing_fact(
    *, exists: bool, facts: Facts
) -> None:
    """Revalidation accepts exactly when every recorded fact still holds.

    The reason is the first fact that differs, in the documented order: absent
    record, unresolved path, changed path, unreadable identity, changed
    identity.

    Parameters
    ----------
    exists : bool
        Whether a record exists.
    facts : Facts
        The live facts the case presents.
    """
    record = _RECORD if exists else None
    live_path = _RECORD.path if facts.same_path else _OTHER
    live_identity = facts.identity()

    def scripted_resolve(path: Path) -> Path | None:
        """Resolve the candidate to the scripted path, or report failure.

        Returns
        -------
        Path | None
            The scripted canonical path, or ``None`` when the case does not
            resolve.
        """
        del path
        return live_path if facts.resolves else None

    with (
        mock.patch.object(provenance, "resolve_strict", scripted_resolve),
        mock.patch.object(provenance, "directory_identity", return_value=live_identity),
    ):
        check = revalidate(record, _RECORD.path)

    expected = _expected_reason(exists=exists, facts=facts)
    assert check.reason == expected, f"expected {expected!r}, got {check.reason!r}"
    assert check.matched is (expected is None), "the match flag disagreed"


def _expected_reason(*, exists: bool, facts: Facts) -> str | None:
    """Return the documented reason for the scripted facts.

    Returns
    -------
    str | None
        The fixed reason, or ``None`` when the record must match.
    """
    if not exists:
        return RECORD_ABSENT
    if not facts.resolves:
        return RECORD_MISSING
    if not facts.same_path:
        return RECORD_PATH_CHANGED
    if not facts.readable:
        return RECORD_UNREADABLE
    if facts.mismatch != "none":
        return RECORD_IDENTITY_CHANGED
    return None


def test_the_reason_vocabulary_is_closed() -> None:
    """Every reason revalidation can return is one of the documented tokens."""
    assert {
        RECORD_ABSENT,
        RECORD_MISSING,
        RECORD_PATH_CHANGED,
        RECORD_IDENTITY_CHANGED,
        RECORD_UNREADABLE,
    } == {
        "absent",
        "missing",
        "path-changed",
        "identity-changed",
        "unreadable",
    }, "the revalidation reason vocabulary changed"


def test_a_record_check_carries_a_reason_only_when_unmatched() -> None:
    """A matched check never carries a reason, so callers can read it plainly."""
    assert RecordCheck(matched=True).reason is None, "a match carried a reason"
