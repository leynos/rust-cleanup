"""Parse the ``rust-cleanup-lease`` command line.

Kept apart from the launcher so the launcher reads as the order of a managed
start: resolve, lease, re-check, exec.
"""

import argparse
import typing as typ
from pathlib import Path

from rust_cleanup.lease_refusal import descriptor_argument

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def build_parser() -> argparse.ArgumentParser:
    """Build the lease launcher's command-line parser.

    Returns
    -------
    argparse.ArgumentParser
        The configured parser.

    Examples
    --------
    >>> build_parser().parse_args(["--no-wait", "--", "make"]).no_wait
    True
    """
    parser = argparse.ArgumentParser(
        prog="rust-cleanup-lease",
        description=(
            "Hold shared Cargo build-tree leases while running a managed workload."
        ),
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="refuse instead of waiting when another holder owns the tree",
    )
    parser.add_argument(
        "--print-units",
        action="store_true",
        help=(
            "print the resolved managed units, one per line in the file system's "
            "own bytes, and exit without running; a name holding a newline "
            "cannot be told apart"
        ),
    )
    parser.add_argument(
        "--lease-handoff",
        choices=("v1",),
        help="use a directly invoked, verified RFC 0004 adapter only",
    )
    # A marker promises that the workload did not start, which running it
    # unleased would break, so a caller chooses one or the other.
    on_refusal = parser.add_mutually_exclusive_group()
    on_refusal.add_argument(
        "--refusal-fd",
        type=descriptor_argument,
        metavar="FD",
        help=(
            "write one bounded refusal marker line to this writable descriptor "
            "when the launcher refuses"
        ),
    )
    on_refusal.add_argument(
        "--unleased-on-refusal",
        type=Path,
        metavar="JOURNAL",
        help=(
            "on a refusal, record it in this file and run the workload without "
            "a lease; a tree a cleaner holds is still waited for"
        ),
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        metavar="COMMAND",
        help="workload to run under the leases, usually after --",
    )
    return parser


def command_words(remainder: cabc.Sequence[str]) -> list[str]:
    """Return the wrapped command without an argparse remainder separator.

    Parameters
    ----------
    remainder : collections.abc.Sequence[str]
        Words argparse left after the launcher's own options.

    Returns
    -------
    list[str]
        The command words.

    Examples
    --------
    >>> command_words(["--", "cargo", "build"])
    ['cargo', 'build']
    """
    words = list(remainder)
    if words and words[0] == "--":
        return words[1:]
    return words
