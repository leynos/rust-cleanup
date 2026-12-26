"""Process-wide isolation fixtures shared by the whole suite.

A sweep's lease registry, provenance store, and receipt sink all default to the
XDG state directory, and the lease guard only works when that directory is
writable. Without isolation a test inherits the host's real registry, so its
result depends on unrelated lease state and on the ambient directory's
permissions. The act runner made exactly that visible: a target was reported
``lease-unknown`` and skipped because the inherited registry was unusable.

The lease launcher also needs isolating from the test process itself, which its
exec would otherwise replace.

Registering one autouse fixture here gives every test a private, owner-only
state and runtime directory without each suite arranging it. It also removes the
variables that name Cargo's build directories, so that a caller who sets them
does not change what an in-process launcher leases.
"""

import subprocess  # ruff: ignore[suspicious-subprocess-import] - stands in for exec.
import sys
import typing as typ
from pathlib import Path

import pytest

# Ensure the repository root is importable, so ``from scripts.action_workflow
# import ...`` resolves from the checkout itself. The project is installed
# editable, but a cache-missing ``uv sync`` in a fresh container can reinstall
# it without the repository root on the path, which made that import fail only
# under continuous integration. Registering the root here makes the behaviour
# depend on the checkout, not the install layout. This module is imported as a
# pytest plugin from ``conftest.py``, so the insert runs before any test module
# is collected.
_REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))


if typ.TYPE_CHECKING:
    import collections.abc as cabc


@pytest.fixture(autouse=True)
def _isolate_xdg(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Give every test private XDG directories and no named build directory.

    ``monkeypatch`` restores the environment itself, so the fixture needs no
    teardown of its own.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Factory for a fresh temporary directory per test.
    monkeypatch : pytest.MonkeyPatch
        Fixture that scopes the environment change to the test.
    """
    private = tmp_path_factory.mktemp("xdg") / "private"
    private.mkdir(mode=0o700)
    for name in ("XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(private))
    for name in (
        "CARGO_TARGET_DIR",
        "CARGO_BUILD_TARGET_DIR",
        "CARGO_BUILD_BUILD_DIR",
    ):
        monkeypatch.delenv(name, raising=False)


def _run_as_child(
    command: cabc.Sequence[str], environment: cabc.Mapping[str, str]
) -> int:
    """Run a workload in a child that inherits what an exec would.

    Returns
    -------
    int
        The child's status, with death by signal shown as a shell would.
    """
    status = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the test's own argv.
        list(command), env=dict(environment), close_fds=False, check=False
    ).returncode
    return status if status >= 0 else 128 - status


@pytest.fixture(autouse=True)
def _never_replace_the_test_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand a child in for the launcher's exec during in-process calls.

    A real exec would replace pytest with the workload, and a workload that
    exits 0 would then report the whole run as passing. Tests of the exec
    itself start a launcher process, which this does not reach.
    """
    # Imported here because this plugin also puts the repository on the path.
    from rust_cleanup import lease_workload

    monkeypatch.setattr(lease_workload, "replace_process", _run_as_child)
    # The step before the exec rewires descriptors 0-2, which here are pytest's.
    monkeypatch.setattr(lease_workload, "keep_standard_descriptors_open", lambda: None)
