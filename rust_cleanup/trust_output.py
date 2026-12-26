"""The explicit ``--trust-output`` command for verified Cargo output.

A directory the classifier would never see can still be output an operator has
verified by hand. This command records that verification so a later partial
cleanup can lean on it. The record is one evidence unit, never a deletion
permit: reclamation still revalidates the directory's identity, containment, and
contents, and every existing safeguard still applies.

The command is separated from the sweep because enrolling is a deliberate,
single-purpose action with its own status, and because it must not sweep.
"""

import sys
import typing as typ

from rust_cleanup.provenance_store import ProvenanceStore
from rust_cleanup.render import shown

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def trust_output(paths: cabc.Sequence[Path]) -> int:
    """Record each explicitly verified directory and report the outcome.

    Enrolment is a separate action from a sweep so an operator can vouch for
    output the classifier would otherwise never see. The record is not a
    deletion permit: reclamation still revalidates the identity, the live
    families, and every other safeguard.

    Parameters
    ----------
    paths : collections.abc.Sequence[pathlib.Path]
        Canonical directories the operator has verified as Cargo output.

    Returns
    -------
    int
        ``0`` when every directory was recorded, ``1`` otherwise.
    """
    store = ProvenanceStore()
    failed = False
    for path in paths:
        if _is_recordable_directory(path) and store.enrol(path) is not None:
            print(shown(f"Recorded verified output: {path}", sys.stdout))
            continue
        failed = True
        line = f"Error: cannot record verified output: {path}"
        print(shown(line, sys.stderr), file=sys.stderr)
    return 1 if failed else 0


def _is_recordable_directory(path: Path) -> bool:
    """Report whether ``path`` is a directory that can be recorded.

    Returns
    -------
    bool
        Whether ``path`` exists as a directory.
    """
    try:
        return path.is_dir()
    except OSError:
        return False
