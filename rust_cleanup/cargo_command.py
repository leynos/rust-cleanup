"""Read Cargo's global options: the subcommand, ``-C``, and what builds nothing.

This is the one reading of the words before Cargo's subcommand. Short options
cluster as Cargo's parser reads them: ``v``, ``q``, ``V`` and ``h`` take no
value and may be followed by more letters, and the first ``C`` or ``Z`` takes
the rest of the word (less one leading ``=``) or, if nothing is left, the next
word. Cargo accepts ``-C`` only here, so it is not read after the subcommand.

Any other short letter is refused. Cargo rejects it today, and were a later one
to accept it, whether it takes the next word, and so where the subcommand and
its alias are, would be a guess.
"""

import typing as typ

from rust_cleanup.cargo_env import option_value
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Long global options whose value is the next word when none is attached.
_LONG_VALUE_OPTIONS = frozenset({
    "--chdir",
    "--color",
    "--config",
    "--explain",
    "--manifest-path",
    "--target-dir",
    "--build-dir",
})
_SHORT_VALUE_OPTIONS = frozenset("CZ")
_SHORT_FLAGS = frozenset("vqVh")
# The closed set of commands that compile nothing: these global flags, and these
# builtin subcommands.
_IDLE_FLAGS = frozenset({"-V", "--version", "--list", "-h", "--help"})
_IDLE_SUBCOMMANDS = frozenset({"version", "help", "search", "new", "init", "login"})


class _GlobalWords(typ.NamedTuple):
    """What the words before the subcommand say.

    Attributes
    ----------
    subcommand : int | None
        Position of the subcommand, or ``None`` when only options were given.
    chdirs : tuple[str, ...]
        Every raw ``-C`` value, in order.
    """

    subcommand: int | None
    chdirs: tuple[str, ...]


class _Option(typ.NamedTuple):
    """One global option word: the words it spans, and any ``-C`` value."""

    width: int
    chdir: str | None = None


def _global_words(arguments: cabc.Sequence[str]) -> _GlobalWords:
    """Read Cargo's arguments up to its subcommand.

    Returns
    -------
    _GlobalWords
        The subcommand's position and every directory change.

    Raises
    ------
    LeaseIdentityError
        If a short option is unknown or a value is missing.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    words = list(arguments)
    chdirs: list[str] = []
    index = 0
    while index < len(words) and words[index] != "--":
        word = words[index]
        if not word.startswith(("-", "+")):
            return _GlobalWords(index, tuple(chdirs))
        option = _read_option(words, index)
        if option.chdir is not None:
            chdirs.append(option.chdir)
        index += option.width
    return _GlobalWords(None, tuple(chdirs))


def _read_option(words: list[str], index: int) -> _Option:
    """Read the global option or toolchain word at ``index``.

    ``--chdir`` is read although Cargo rejects it, since reading it cannot
    narrow what is leased.

    Returns
    -------
    _Option
        Its width and directory change.
    """
    word = words[index]
    if word.startswith("+"):
        return _Option(1)
    if not word.startswith("--"):
        return _read_cluster(words, index)
    name, equals, value = word.partition("=")
    if equals:
        return _Option(1, value if name == "--chdir" else None)
    if name == "--chdir":
        return _Option(2, option_value(words, index, name))
    return _Option(2 if name in _LONG_VALUE_OPTIONS else 1)


def _read_cluster(words: list[str], index: int) -> _Option:
    """Read a short option cluster from the left.

    Returns
    -------
    _Option
        Its width and directory change.

    Raises
    ------
    LeaseIdentityError
        If a letter is unknown, or ``C`` or ``Z`` has no value.
    """
    word = words[index]
    for position, letter in enumerate(word[1:], start=1):
        if letter in _SHORT_VALUE_OPTIONS:
            attached = word[position + 1 :]
            value = (
                attached.removeprefix("=")
                if attached
                else option_value(words, index, f"-{letter}")
            )
            return _Option(1 if attached else 2, value if letter == "C" else None)
        if letter not in _SHORT_FLAGS:
            msg = (
                f"unknown short option -{letter} in {word!r}; refusing to guess "
                "where Cargo's subcommand is"
            )
            raise LeaseIdentityError(msg)
    return _Option(1)


def _cargo_subcommand(arguments: cabc.Sequence[str]) -> str | None:
    """Return Cargo's subcommand word.

    Returns
    -------
    str | None
        The subcommand, or ``None`` when only options were supplied.
    """
    index = _global_words(arguments).subcommand
    return None if index is None else arguments[index]


def _builds_nothing(arguments: cabc.Sequence[str]) -> bool:
    """Report whether Cargo's arguments select a command that compiles nothing.

    A flag counts only before the subcommand, where it is Cargo's own.

    Returns
    -------
    bool
        Whether the invocation is in the closed set.
    """
    index = _global_words(arguments).subcommand
    before = arguments if index is None else arguments[:index]
    if _IDLE_FLAGS.intersection(before):
        return True
    return index is not None and arguments[index] in _IDLE_SUBCOMMANDS
