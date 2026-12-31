"""Judge one candidate directory met by the discovery walk.

:mod:`rust_cleanup.discovery` walks the tree and reports; this module answers
whether one directory is build output, and why not when it is declined.
"""

import typing as typ

from rust_cleanup import cargo_layout, fallback
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.omissions import TARGET_DIR

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.fallback import FallbackChecker
    from rust_cleanup.reclaim import MountCheck


def is_candidate(name: str, files: list[str]) -> bool:
    """Return whether a directory could plausibly hold Cargo build output.

    ``target`` is Cargo's conventional name, and ``.rustc_info.json`` is the
    file rustc writes at the root of any ``--target-dir``, so a directory
    carrying either is worth classifying. Everything else is left alone, which
    keeps the scan focused on Rust output rather than every marked cache on the
    machine.

    Returns
    -------
    bool
        Whether the directory is worth classifying.
    """
    return name == TARGET_DIR or cargo_layout.CARGO_INFO in files


def apply_fallback(
    path: Path, base_reason: str | None, fallback_check: FallbackChecker | None
) -> str | None:
    """Apply the fallback to a candidate the base rule alone cannot vouch for.

    The fallback reconsiders two base declines, an unmarked candidate and a
    lookalike, where the layout evidence has gone. A base decline for a symbolic
    link or a source tree is final.

    A base acceptance here comes from the re-check of a directory not known to
    have been base-accepted at discovery: one the fallback admitted can gain a
    cache marker afterwards, and the marker must not switch its vetoes off, so
    they are applied to it. Discovery never sends a base acceptance here.

    Returns
    -------
    str | None
        The fallback's acceptance (``None``) or its decline token, or the base
        reason unchanged when the fallback does not apply.
    """
    if fallback_check is None:
        return base_reason
    if base_reason is None:
        return fallback.veto_token(path)
    if base_reason not in cargo_layout.RECONSIDERABLE:
        return base_reason
    return fallback_check(path)


def _decline(
    path: Path,
    files: list[str],
    entries: set[str],
    fallback_check: FallbackChecker | None = None,
) -> tuple[str | None, bool]:
    """Classify one candidate met by the walk.

    The base rule is shared with :func:`decline_reason`. Source markers are
    refused before the cache marker is honoured: a checkout carrying
    ``CACHEDIR.TAG`` is still a checkout. A target the base rule accepts is not
    surveyed; a declined candidate reaches the fallback, which may accept it on
    independent evidence.

    Returns
    -------
    tuple[str | None, bool]
        The omission token, or ``None`` for an accepted target, and whether the
        base rule accepted it on its own.

    Raises
    ------
    OSError
        If the layout cannot be established.
    """  # ruff: ignore[extraneous-docstring-exception] - classify raises it.
    base = cargo_layout.classify(path, entries, marked=CACHEDIR_TAG in files)
    if base is None:
        return None, True
    return apply_fallback(path, base, fallback_check), False


def judge(
    path: Path,
    contents: tuple[list[str], list[str]],
    checks: tuple[FallbackChecker | None, MountCheck],
) -> tuple[str | None, bool, bool]:
    """Classify one candidate, then ask whether anything is mounted inside it.

    Parameters
    ----------
    path : pathlib.Path
        The candidate.
    contents : tuple[list[str], list[str]]
        Its directory and file names, as the walk listed them.
    checks : tuple[FallbackChecker | None, MountCheck]
        The fallback and mount ports.

    Returns
    -------
    tuple[str | None, bool, bool]
        The omission token, or ``None`` for a target; whether the base rule
        accepted it on its own; and whether it is build output, which the walk
        does not descend into even when a mount keeps it.

    Raises
    ------
    OSError
        If the layout cannot be established.
    """  # ruff: ignore[extraneous-docstring-exception] - classify raises it.
    dirs, files = contents
    fallback_check, mount_check = checks
    reason, by_base = _decline(path, files, {*dirs, *files}, fallback_check)
    if reason is not None:
        return reason, by_base, False
    return mount_check(path), by_base, True
