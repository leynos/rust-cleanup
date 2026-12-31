"""What the runner's tests need for a ``crosshair`` double to answer.

The test modules of ``scripts/verify_contracts.py`` stub ``crosshair`` with
``cmd_mox``. The runner gives CrossHair only named variables and looks for it
beside its interpreter, so those tests pass it :func:`stubbed_launch`, which
also passes on the double's ``CMOX_IPC_SOCKET`` and ``CMOX_IPC_TIMEOUT`` and
looks on ``PATH`` instead.

It also writes the harness of three targets that two of those modules search.
"""

import json
import typing as typ

from scripts import contract_source as contracts
from scripts import crosshair_process

if typ.TYPE_CHECKING:
    from pathlib import Path

NAMES = ("one", "two", "three")
_TRIO = "".join(
    f'''def {name}(usage: int) -> int:
    """Claim.

    post: __return__ == usage
    """
    return usage


'''
    for name in NAMES
)


def write_trio(directory: Path) -> contracts.Harness:
    """Write a harness of three targets, each with one required claim.

    Returns
    -------
    contracts.Harness
        The harness.

    Examples
    --------
    >>> [t.function for t in write_trio(directory).targets]  # doctest: +SKIP
    ['one', 'two', 'three']
    """
    path = directory / "trio.py"
    path.write_text(_TRIO, encoding="utf-8")
    once = (contracts.Expect.CONFIRMED,)
    return contracts.Harness(
        path, tuple(contracts.Target(name, once) for name in NAMES)
    )


def trio_listing() -> str:
    """Write the CrossHair target list of :func:`write_trio`.

    Returns
    -------
    str
        The JSON text of the list.

    Examples
    --------
    >>> json.loads(trio_listing())["targets"][0]["name"]
    'trio.one'
    """
    return json.dumps({
        "targets": [{"name": f"trio.{name}", "checked": True} for name in NAMES]
    })


def stubbed_launch() -> crosshair_process.Launch:
    """Give the launch that finds the double and passes it its variables.

    Returns
    -------
    crosshair_process.Launch
        The launch to give ``verify``.

    Examples
    --------
    >>> stubbed_launch().scripts is None
    True
    """
    needs = ("CMOX_IPC_SOCKET", "CMOX_IPC_TIMEOUT")
    passed = crosshair_process.PASSED + needs
    return crosshair_process.Launch(scripts=None, passed=passed)
