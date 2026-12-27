"""Decide which tree the baseline's child may sweep.

The child deletes, so the parent gives it private XDG directories and marks the
tree it generated; the child refuses anything else.
"""

import secrets
import typing as typ
from pathlib import Path

from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.config import CleanupConfig

WORK = Path(__file__).parents[1] / "build/baseline"
_PRIVATE = ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR")
MARKER = ".baseline-token"


def check_roots(config: CleanupConfig, tree: Path) -> None:
    """Refuse a configuration that names any root but the generated tree.

    Raises
    ------
    ValueError
        If ``[scan] roots`` names another directory.

    Examples
    --------
    >>> check_roots(load_config(path), tree)  # doctest: +SKIP
    """
    others = [str(r) for r in config.scan.roots or () if Path(r) != tree]
    if others:
        msg = f"refusing to measure: the configuration also names {others}"
        raise ValueError(msg)


def environment(private: Path, base: cabc.Mapping[str, str]) -> dict[str, str]:
    """Give the measured sweep configuration and state of its own.

    Returns
    -------
    dict[str, str]
        ``base`` with private XDG directories.

    Examples
    --------
    >>> environment(work / "xdg", os.environ)["XDG_STATE_HOME"]  # doctest: +SKIP
    '/work/xdg'
    """
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    return dict(base) | dict.fromkeys(_PRIVATE, str(private))


def mark(tree: Path) -> str:
    """Write into a generated tree the token that lets the child sweep it.

    Returns
    -------
    str
        The token, which only the child is told.

    Examples
    --------
    >>> len(mark(tree))  # doctest: +SKIP
    32
    """
    token = secrets.token_hex(16)
    with (tree / MARKER).open("x", encoding="utf-8") as stream:
        stream.write(token)
    return token


def admit(tree: Path, token: str, environment: cabc.Mapping[str, str]) -> None:
    """Refuse to sweep anything but a marked tree with private configuration.

    Raises
    ------
    ValueError
        If the tree is not ``<run>/tree`` below the harness's work directory
        with no symbolic link on the way, its marker does not hold ``token``,
        an XDG directory is not the run's own, or the configuration names
        another root.

    Examples
    --------
    >>> admit(work / "run/tree", token, os.environ)  # doctest: +SKIP
    """
    if tree != tree.resolve() or (tree.name, tree.parents[1]) != (
        "tree",
        WORK.resolve(),
    ):
        msg = f"refusing to sweep: {tree} is not a tree the harness generated"
        raise ValueError(msg)
    marker = tree / MARKER
    marked = marker.is_file() and not marker.is_symlink()
    if not (token and marked and marker.read_text("utf-8") == token):
        msg = f"refusing to sweep: {tree} has no marker with the given token"
        raise ValueError(msg)
    private = tree.parent / "xdg"
    if private.is_symlink() or any(
        environment.get(name) != str(private) for name in _PRIVATE
    ):
        msg = "refusing to sweep: the XDG directories are not the private ones"
        raise ValueError(msg)
    check_roots(load_config(default_config_path(environment)), tree)
