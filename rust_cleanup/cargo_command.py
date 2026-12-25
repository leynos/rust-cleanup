"""Where Cargo's subcommand stands among its global options."""

import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Global options whose value is the next word, so it is not the subcommand.
_GLOBAL_VALUE_OPTIONS = frozenset({
    "--color",
    "--config",
    "--explain",
    "-Z",
    "-C",
    "--manifest-path",
    "--target-dir",
    "--build-dir",
})


def _subcommand_index(arguments: cabc.Sequence[str]) -> int | None:
    """Return where Cargo's subcommand word is, skipping global options.

    Returns
    -------
    int | None
        The position, or ``None`` when only options were supplied.
    """
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if word == "--":
            return None
        if word.startswith("+"):
            index += 1
            continue
        if not word.startswith("-"):
            return index
        index += 2 if _takes_next_word(word) else 1
    return None


def _takes_next_word(option: str) -> bool:
    """Report whether a global option's value is the following word.

    Returns
    -------
    bool
        Whether the next word belongs to ``option``, including a short cluster
        such as ``-vC``.
    """
    if option in _GLOBAL_VALUE_OPTIONS:
        return True
    return not option.startswith("--") and option.endswith(("C", "Z"))


def _cargo_subcommand(arguments: cabc.Sequence[str]) -> str | None:
    """Return Cargo's subcommand word.

    Returns
    -------
    str | None
        The subcommand, or ``None`` when only options were supplied.
    """
    index = _subcommand_index(arguments)
    return None if index is None else arguments[index]
