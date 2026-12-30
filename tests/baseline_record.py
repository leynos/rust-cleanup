"""Keep the baseline record: what was measured, and of which commit.

The record is only replaced whole, under a lock, so that neither a second
writer nor a failed write loses what it holds.
"""

import contextlib
import fcntl
import json
import os
import re
import stat
import tempfile
import typing as typ
from pathlib import Path

from checked_run import run_checked
from cuprum import Program, ProgramCatalogue, ProjectSettings, sh

if typ.TYPE_CHECKING:
    import collections.abc as cabc

GIT = Program("git")
CATALOGUE = ProgramCatalogue(
    projects=[ProjectSettings("baseline-record", (GIT,), (), ())]
)
# A figure's smallest, median, and largest, as ``json.dumps`` spreads them.
_TRIPLE = re.compile(r"\[\s+([\d.]+),\s+([\d.]+),\s+([\d.]+)\s+\]")


def read(path: Path) -> dict[str, typ.Any]:
    """Read the record.

    Returns
    -------
    dict[str, typing.Any]
        The whole document, with its ``records`` list.

    Examples
    --------
    >>> read(Path("cleanup-baseline.json"))["records"]  # doctest: +SKIP
    [{'revision': '0123...', 'size': 'default'}]
    """
    return json.loads(path.read_text("utf-8"))


@contextlib.contextmanager
def _locked(directory: Path) -> cabc.Generator[None]:
    """Hold the lock of the record's writers.

    It is on the directory: the record itself is replaced by each write.
    """
    descriptor = os.open(directory, os.O_DIRECTORY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _replace(path: Path, text: str) -> None:
    """Write ``text`` beside ``path``, then move it into place."""
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    sibling = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            # ``mkstemp`` makes a private file; keep the record's own mode.
            os.fchmod(descriptor, stat.S_IMODE(path.stat().st_mode))
            stream.write(text)
            stream.flush()
            os.fsync(descriptor)
        sibling.replace(path)
    finally:
        sibling.unlink(missing_ok=True)


def append(path: Path, entry: dict[str, typ.Any], key: str = "records") -> None:
    """Add ``entry`` to the list ``key`` of the record, as the record now stands.

    Each smallest, median, and largest is kept on one line.

    Examples
    --------
    >>> append(Path("cleanup-baseline.json"), {"size": "default"})  # doctest: +SKIP
    """
    with _locked(path.parent):
        record = read(path)
        record.setdefault(key, []).append(entry)
        text = _TRIPLE.sub(r"[\1, \2, \3]", json.dumps(record, indent=2))
        _replace(path, text + "\n")


def measured_revision(root: Path) -> str:
    """Ask git which commit's code a run in ``root`` measures.

    Returns
    -------
    str
        The full hash of ``HEAD``.

    Raises
    ------
    ValueError
        If the sweep or the harness differs from it, so no commit names them.
    RuntimeError
        If git fails.

    Examples
    --------
    >>> measured_revision(Path.cwd())  # doctest: +SKIP
    '0123456789abcdef0123456789abcdef01234567'
    """
    git = sh.make(GIT, catalogue=CATALOGUE)
    try:
        changed, head = [
            run_checked(git("-C", str(root), *words)).strip()
            for words in (
                ("status", "--porcelain", "--", "rust_cleanup", "tests"),
                ("rev-parse", "HEAD"),
            )
        ]
    except RuntimeError as error:
        msg = f"cannot name the commit of the measured code: {error}"
        raise RuntimeError(msg) from error
    if changed:
        msg = f"commit before measuring; these differ from HEAD:\n{changed}"
        raise ValueError(msg)
    return head


def record_measurement(
    path: Path,
    root: Path,
    measure: cabc.Callable[[], dict[str, typ.Any]],
    key: str = "records",
) -> dict[str, typ.Any]:
    """Run ``measure`` on the code in ``root``, and add its result to ``path``.

    The result joins the record's list ``key``.

    The measurement runs outside the lock, which only the write needs. What
    ``measure`` or git raises, such as ``RuntimeError``, passes through, and
    nothing is recorded.

    Returns
    -------
    dict[str, typing.Any]
        The entry appended.

    Raises
    ------
    ValueError
        If the code is not committed when the measurement starts or ends, or
        ``HEAD`` moved between. An edit undone before the end is not seen.

    Examples
    --------
    >>> record_measurement(RECORD, ROOT, lambda: run("default"))  # doctest: +SKIP
    {'revision': '0123...', 'size': 'default'}
    """
    # Read first: an unreadable record must not cost a sweep.
    read(path)
    revision = measured_revision(root)
    entry = {"revision": revision} | measure()
    if (now := measured_revision(root)) != revision:
        msg = f"not recorded: HEAD moved while measuring, from {revision} to {now}"
        raise ValueError(msg)
    append(path, entry, key)
    return entry
