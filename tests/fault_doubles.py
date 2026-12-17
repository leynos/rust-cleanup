"""Reusable raising doubles for fail-closed contracts.

A dozen contracts need "a reader that raises ``OSError``" or "a store whose
write fails". Spelling that closure out in each test repeats the same shape and
trips the duplication gate, so the two common doubles live here. A case that
needs a different exception or message builds its own.
"""

import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def raises_oserror(message: str = "refused") -> cabc.Callable[..., typ.Never]:
    """Return a callable that always raises ``OSError``.

    Parameters
    ----------
    message : str, default="refused"
        Text carried by the raised error.

    Returns
    -------
    collections.abc.Callable[..., typing.Never]
        A double that raises on any call.
    """

    def fail(*_args: object, **_kwargs: object) -> typ.Never:
        """Raise on any call.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(5, message)

    return fail


def raises_runtime_error(message: str = "failed") -> cabc.Callable[..., typ.Never]:
    """Return a callable that always raises ``RuntimeError``.

    Parameters
    ----------
    message : str, default="failed"
        Text carried by the raised error.

    Returns
    -------
    collections.abc.Callable[..., typing.Never]
        A double that raises on any call.
    """

    def fail(*_args: object, **_kwargs: object) -> typ.Never:
        """Raise on any call.

        Raises
        ------
        RuntimeError
            Always.
        """
        raise RuntimeError(5, message)

    return fail
