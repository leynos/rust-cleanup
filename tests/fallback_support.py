"""Builders shared by the fallback suites.

The fallback is exercised at three boundaries: the survey and classifier
together, the sweep that deletes an admitted candidate, and the re-check that
re-runs the rule immediately before deletion. All three need a partially
cleaned target with validated families, so that builder lives here. The inert
sweep itself is :func:`sweep_support.inert_sweep`, shared with provenance.
"""

import functools
import os
import shutil
import time
import typing as typ

from cargo_fixture_support import (
    write_dep_info,
    write_fingerprint_record,
    write_incremental_session,
    write_rmeta,
)
from conftest import InactiveBuilds, build_run, synthetic_identity
from git_repo_support import track

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.discovery import fallback_check, scan_target_dirs
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.artefact_preview import ArtefactPreview


def partial_target(root: Path, name: str = "target") -> Path:
    """Create an ignored candidate holding two validated families.

    Parameters
    ----------
    root : Path
        Directory the candidate is created under.
    name : str, default="target"
        Candidate directory name.

    Returns
    -------
    Path
        The partially cleaned candidate, which has no root metadata.
    """
    candidate = root / name
    profile = candidate / "debug"
    write_fingerprint_record(profile)
    write_rmeta(profile)
    return candidate


# The artefact writer for each family name a case may request.
_FAMILY_WRITERS = {
    "fingerprint": write_fingerprint_record,
    "metadata": write_rmeta,
    "dep-info": write_dep_info,
    "incremental": write_incremental_session,
}


def build_candidate(root: Path, *families: str, name: str = "target") -> Path:
    """Create an ignored build directory holding the named families.

    Parameters
    ----------
    root : Path
        Repository root the candidate is created under.
    *families : str
        Families to write: ``fingerprint``, ``metadata``, ``dep-info``, or
        ``incremental``.
    name : str, default="target"
        Candidate directory name.

    Returns
    -------
    Path
        The created candidate, which deliberately has no ``.rustc_info.json``.
    """
    candidate = root / name
    profile = candidate / "debug"
    profile.mkdir(parents=True)
    for family in families:
        _FAMILY_WRITERS[family](profile)
    return candidate


# The hash of the one group :func:`old_partial_target` writes.
OLD_UNIT = "0123456789abcdef"


def old_partial_target(
    repository: Path, name: str, *families: str, below: str = "debug"
) -> Path:
    """Make a candidate only the fallback admits, holding one old group.

    Parameters
    ----------
    repository : Path
        Repository root the candidate is created under.
    name : str
        Candidate directory name.
    *families : str
        Families written beside the fingerprint: ``metadata``, ``dep-info``,
        or ``incremental``.
    below : str, default="debug"
        Where the profile lies in the candidate.

    Returns
    -------
    Path
        The candidate, recently active as a whole and 40 days old file by file.
    """
    candidate = repository / name
    profile = candidate / below
    record = write_fingerprint_record(profile)
    record.with_name("lib-demo").write_text(OLD_UNIT, "utf-8")
    writers = {
        "metadata": functools.partial(write_rmeta, name=f"libdemo-{OLD_UNIT}.rmeta"),
        "dep-info": functools.partial(write_dep_info, name=f"demo-{OLD_UNIT}.d"),
        "incremental": write_incremental_session,
    }
    for family in families:
        writers[family](profile)
    for lock in (".cargo-lock", ".cargo-build-lock"):
        (profile / lock).touch()
    then = time.time() - 40 * 86400
    for path in [*candidate.rglob("*"), candidate]:
        os.utime(path, (then, then + 5 * 86400))
    (candidate / "fresh").touch()
    return candidate


def previewed(root: Path, state: Path) -> ArtefactPreview:
    """Dry-run a sweep of one root.

    Parameters
    ----------
    root : Path
        Scan root.
    state : Path
        State file the run may write.

    Returns
    -------
    ArtefactPreview
        What the preview found.

    Raises
    ------
    RuntimeError
        If the run previewed nothing at all.
    """
    run = build_run(
        state_store=StateStore(state),
        active_build_detector=InactiveBuilds(),
        usage_getter=lambda _path: 1.0,
        identity_getter=lambda _path: synthetic_identity(root),
        dry_run=True,
    )
    preview = cleanup_scan_roots((root,), run).artefacts
    if preview is None:
        msg = "a dry run previews"
        raise RuntimeError(msg)
    return preview


def previewed_groups(root: Path, state: Path) -> list[str]:
    """Dry-run a sweep of one root, for the groups it would remove.

    Parameters
    ----------
    root : Path
        Scan root.
    state : Path
        State file the run may write.

    Returns
    -------
    list[str]
        The hash of every group the preview would remove.
    """
    return [record.group.hash for record in previewed(root, state).planned]


def omission_reason(root: Path, candidate: Path) -> str | None:
    """Return the reason discovery recorded for ``candidate``, or ``None``.

    Parameters
    ----------
    root : Path
        Root the scan walks.
    candidate : Path
        Candidate whose decision is reported.

    Returns
    -------
    str | None
        The omission token, or ``None`` when the candidate was accepted. A
        candidate discovery neither offered nor declined also yields ``None``,
        so an acceptance assertion must check membership separately; the
        :func:`accepted` helper does both.
    """
    scan = scan_target_dirs(root, fallback_check)
    if candidate in scan.targets:
        return None
    reasons = {omission.path: omission.reason for omission in scan.omissions}
    return reasons.get(candidate)


def accepted(root: Path, candidate: Path) -> bool:
    """Report whether discovery offered ``candidate`` as a target.

    Parameters
    ----------
    root : Path
        Root the scan walks.
    candidate : Path
        Candidate whose acceptance is checked.

    Returns
    -------
    bool
        Whether discovery returned the candidate as a target. This is distinct
        from :func:`omission_reason` returning ``None``, which also happens when
        discovery never reported the candidate at all.
    """
    return candidate in scan_target_dirs(root, fallback_check).targets


def track_a_descendant(repository: Path, candidate: Path) -> Path:
    """Force-add one file beneath ``candidate`` and commit it.

    Parameters
    ----------
    repository : Path
        Repository the file is tracked in.
    candidate : Path
        Directory beneath which the file is created.

    Returns
    -------
    Path
        The tracked file.
    """
    tracked = candidate / "debug" / "deps" / "kept.txt"
    tracked.parent.mkdir(parents=True, exist_ok=True)
    tracked.write_text("keep", encoding="utf-8")
    track(repository, str(tracked.relative_to(repository)))
    return tracked


def add_source_marker(target: Path) -> None:
    """Write a manifest into a candidate, turning it into a checkout.

    Parameters
    ----------
    target : Path
        Candidate directory that gains a ``Cargo.toml``.
    """
    (target / "Cargo.toml").write_text("[package]\n", encoding="utf-8")


def remove_fingerprint_family(candidate: Path) -> None:
    """Delete the candidate's Cargo fingerprint family.

    Parameters
    ----------
    candidate : Path
        Candidate whose ``debug/.fingerprint`` container is removed.
    """
    shutil.rmtree(candidate / "debug" / ".fingerprint")
