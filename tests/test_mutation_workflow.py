"""Contract check for the scheduled mutation-testing caller workflow.

mutmut 3.6.0 and 3.7.0 read the pytest-internal ``Node._nodeid`` slot, which
pytest 9.2 removed in favour of the ``nodeid`` property. The baseline run then
fails before any mutant is tested. mutmut 3.8.1 and later read ``nodeid``, so
the caller must override the shared workflow's 3.6.0 default until that default
moves on (https://github.com/leynos/rust-cleanup/issues/50).
"""

from pathlib import Path

import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github/workflows/mutation-testing.yml"
)
FIRST_MUTMUT_WITHOUT_NODEID = (3, 8, 1)


def _version_tuple(version: str) -> tuple[int, ...]:
    """Split a plain release version into its integer components.

    Returns
    -------
    tuple[int, ...]
        The dotted components, for example ``(3, 8, 1)`` for ``"3.8.1"``.
    """
    return tuple(int(part) for part in version.split("."))


def test_mutation_caller_pins_a_mutmut_that_reads_public_nodeid() -> None:
    """The caller must not inherit a mutmut that breaks on pytest 9.2."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    inputs = workflow["jobs"]["mutation"]["with"]
    pinned = inputs.get("mutmut-version")
    assert pinned is not None, "pass mutmut-version; the shared default is 3.6.0"
    assert _version_tuple(str(pinned)) >= FIRST_MUTMUT_WITHOUT_NODEID, (
        "mutmut before 3.8.1 reads pytest's removed Node._nodeid"
    )
