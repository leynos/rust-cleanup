"""Properties of the unread warning and of refused reads."""

import errno
import functools
import os
import tempfile
from pathlib import Path

import pytest
from ext4_support import requires_git
from fallback_support import build_candidate
from git_repo_support import init_repository
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup import bounded_reads, cargo_artefacts, fallback_survey, holding
from rust_cleanup.holding import MARKER_NAME as _MARKER

_NAMES = ("dep-graph.bin", "query-cache.bin")
_STATES = ("absent", "good", "failing", "failing-then-gone")
type _Questions = list[tuple[int, str, str]]


def _arranged(session: Path, states: tuple[str, str]) -> dict[int, bool]:
    """Put a session's two cache files into the given states.

    Returns
    -------
    dict[int, bool]
        By inode, each file whose reads fail, and whether it then goes.
    """
    failing: dict[int, bool] = {}
    for name, state in zip(_NAMES, states, strict=True):
        cache = session / name
        cache.unlink(missing_ok=True)
        if state != "absent":
            cache.write_bytes(b"RSIC")
        if state.startswith("failing"):
            failing[cache.stat().st_ino] = state == "failing-then-gone"
    return failing


def _expected_unread(questions: _Questions) -> dict[int, set[str]]:
    """Say, apart from the code, which files of each target went unread.

    A session's files are asked about in order until one reads as a cache.

    Returns
    -------
    dict[int, set[str]]
        The names, for each target that has any.
    """
    unread: dict[int, set[str]] = {}
    for target, first, second in questions:
        for name, state in zip(_NAMES, (first, second), strict=True):
            if state == "good":
                break
            if state != "absent":
                unread.setdefault(target, set()).add(name)
    return unread


def _asked(root: Path, questions: _Questions) -> list[str]:
    """Ask about each target's session in turn, and collect the warnings.

    Returns
    -------
    list[str]
        What the sweep would say.
    """
    found = bounded_reads.UnreadEvidence()
    real = os.read
    for target, first, second in questions:
        profile = root / str(target)
        session = profile / "incremental" / "crate" / "s-session"
        session.mkdir(parents=True, exist_ok=True)
        failing = _arranged(session, (first, second))

        def reading(descriptor: int, size: int, failing: dict = failing) -> bytes:
            """Fail the reads of the files arranged to fail.

            Returns
            -------
            bytes
                What the file holds.

            Raises
            ------
            OSError
                For a file arranged to fail.
            """
            inode = os.fstat(descriptor).st_ino
            if inode not in failing:
                return real(descriptor, size)
            if failing[inode]:
                Path(f"/proc/self/fd/{descriptor}").readlink().unlink()
            raise OSError(errno.EIO, "cannot read")

        notices = bounded_reads.ReadNotices(
            bounded_reads.unheeded, functools.partial(found, profile)
        )
        with pytest.MonkeyPatch.context() as patched:
            patched.setattr(os, "read", reading)
            cargo_artefacts.has_incremental_session(profile, notices=notices)
    warnings: list[str] = []
    found.warn_of_unread(warnings.append)
    return warnings


@example(questions=[(0, "absent", "good")])
@example(questions=[(0, "failing-then-gone", "absent")])
@example(questions=[(0, "failing", "failing"), (0, "failing", "failing")])
@example(questions=[(0, "good", "failing"), (1, "absent", "absent")])
@given(
    questions=st.lists(
        st.tuples(
            st.integers(0, 1), st.sampled_from(_STATES), st.sampled_from(_STATES)
        ),
        max_size=5,
    )
)
@settings(max_examples=50)
def test_each_target_is_warned_of_once_for_what_went_unread(
    questions: _Questions,
) -> None:
    """Absent files are never counted; a file that failed and went still is."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        found = _asked(root, questions)

        expected = [
            f"Warning: could not read {len(names)} file(s) of Cargo output "
            f"under {root / str(target)}; they are no evidence"
            for target, names in sorted(_expected_unread(questions).items())
        ]
        assert found == expected, found


_READABLE = (".json", ".rmeta", ".d", ".bin", _MARKER)


def _survey_refusing(
    root: Path, refused: frozenset[str], *, with_metadata: bool
) -> tuple[str | None, set[Path], Path]:
    """Decide one small target while the flag is refused for some of its files.

    Returns
    -------
    tuple[str | None, set[Path], pathlib.Path]
        The decline token, the targets noted, and the target.
    """
    repository = init_repository(root / "repo")
    families = ["fingerprint", "dep-info", "incremental"]
    families += ["metadata"] if with_metadata else []
    candidate = build_candidate(repository, *families)
    left = candidate / "debug" / f"{holding.HOLDING_PREFIX}left"
    left.mkdir()
    (left / _MARKER).write_bytes(holding.marker_text(left))
    opened = os.open

    def refusing(path: Path, flags: int, *rest: int, **named: int) -> int:
        """Refuse the flag for the chosen files, and otherwise open.

        Returns
        -------
        int
            The descriptor.

        Raises
        ------
        OSError
            With ``EPERM``.
        """
        if flags & os.O_NOATIME and str(path).endswith(tuple(refused)):
            raise OSError(errno.EPERM, "refused")
        return opened(path, flags, *rest, **named)

    renewed: set[Path] = set()
    check = fallback_survey.checker_for(
        None, on_normal_read=renewed.add, on_unread_file=lambda *_: None
    )
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(os, "open", refusing)
        return check(candidate), renewed, candidate


@requires_git
@example(refused=frozenset(), with_metadata=True)
@example(refused=frozenset({".json"}), with_metadata=True)
@example(refused=frozenset({".rmeta"}), with_metadata=True)
@example(refused=frozenset({".d"}), with_metadata=True)
@example(refused=frozenset({".d"}), with_metadata=False)
@example(refused=frozenset({".bin"}), with_metadata=True)
@example(refused=frozenset({_MARKER}), with_metadata=True)
@example(refused=frozenset(_READABLE), with_metadata=False)
@given(refused=st.frozensets(st.sampled_from(_READABLE)), with_metadata=st.booleans())
@settings(max_examples=30)
def test_a_refusal_changes_no_decision_and_is_noted_when_it_happens(
    refused: frozenset[str],
    with_metadata: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - pytest
) -> None:
    """Admitted as with no refusal; noted only if a refused file was read."""
    # Dep-info is read only where no rustc metadata has answered first.
    output = ".rmeta" if with_metadata else ".d"
    read = {".json", output, ".bin", _MARKER}

    with tempfile.TemporaryDirectory() as directory:
        declined, noted, candidate = _survey_refusing(
            Path(directory), refused, with_metadata=with_metadata
        )

    assert declined is None, declined
    assert noted == ({candidate} if refused & read else set()), noted
