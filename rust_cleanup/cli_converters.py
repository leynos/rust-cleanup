"""Say how Cyclopts reads the options that may not simply keep the last value.

Cyclopts drops all but the last occurrence of a repeated option before it
converts or validates it, so a bad earlier value would never be seen. Each type
here keeps every occurrence; :mod:`rust_cleanup.cli_arguments` annotates its
options with them.
"""

import typing as typ

import cyclopts
from cyclopts import Parameter

from rust_cleanup.artefact_config import age_in_days
from rust_cleanup.config import ConfigError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cyclopts import Token


def _decimal_percent(_target: object, tokens: cabc.Sequence[Token]) -> int:
    """Convert a percentage option, checking every occurrence of it.

    Each occurrence must be a decimal integer exactly as Python's ``int`` reads
    one, and the last one wins. Cyclopts' own integer coercion also accepts
    ``1.5`` (rounding it) and ``0x10``, and a percentage that silently changes
    value is worse than one that is refused.

    Parameters
    ----------
    _target : object
        The annotated type; unused because the target is always ``int``.
    tokens : collections.abc.Sequence[cyclopts.Token]
        The value of every occurrence of the option, in order.

    Returns
    -------
    int
        The last percentage given.

    Raises
    ------
    cyclopts.CoercionError
        If any occurrence is not a decimal integer. It carries that token, so
        the usage error names the option and shows the refused text.

    Examples
    --------
    >>> class _Token:
    ...     def __init__(self, value):
    ...         self.value = value
    >>> _decimal_percent(int, [_Token("60"), _Token("7_0")])
    70
    """
    values: list[int] = []
    for token in tokens:
        try:
            values.append(int(token.value))
        except ValueError as error:
            raise cyclopts.CoercionError(msg=str(error), token=token) from error
    return values[-1]


# Cyclopts drops all but the last occurrence of a scalar option before it
# converts, so an earlier bad value would never be seen. ``n_tokens=-1`` makes
# it keep every occurrence while each one still takes a single word. That also
# appends ``...`` to the help's type name, so the name is given explicitly.
type Percent = typ.Annotated[
    int | None,
    Parameter(converter=_decimal_percent, n_tokens=-1, metavar="INT"),
]


def _artefact_age(_target: object, tokens: cabc.Sequence[Token]) -> str:
    """Check every occurrence of the artefact age; the last one wins.

    The last is returned unchecked: the configuration loader checks it, as it
    does the value of an option given once.

    Returns
    -------
    str
        The last age given, as written.

    Raises
    ------
    cyclopts.CoercionError
        If an earlier occurrence is not a positive whole number of days.

    Examples
    --------
    >>> from cyclopts import Token
    >>> _artefact_age(None, [Token(value="3d"), Token(value="7d")])
    '7d'
    """
    for token in tokens[:-1]:
        try:
            age_in_days(token.value, "earlier value")
        except ConfigError as error:
            raise cyclopts.CoercionError(msg=str(error), token=token) from error
    return tokens[-1].value


type ArtefactAge = typ.Annotated[
    str | None,
    Parameter(converter=_artefact_age, n_tokens=-1, metavar="DURATION"),
]

# A flag's earlier occurrences are dropped before any converter or validator
# runs, except in a list, which keeps one boolean for each.
type Switch = typ.Annotated[
    list[bool] | None, Parameter(negative=(), show_default=False)
]
