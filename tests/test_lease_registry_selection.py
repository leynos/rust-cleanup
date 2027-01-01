"""The launcher locks where the environment it was given says to.

An embedding caller may pass an environment that differs from the process's
own. The workload, and any cleaner it starts, reads that mapping, so the
default registry must come from it on every path that takes a lock.
"""

import dataclasses as dc
import typing as typ
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace
from test_lease_custody_installed import launch_with_armed_custody
from test_lease_workflow_support import launcher_environment

from rust_cleanup import lease_launcher, lease_unleased, xdg
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_launch_dependencies import LaunchDependencies
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(frozen=True, slots=True)
class _Places:
    """The supplied environment and the two registries it must tell apart."""

    unit: Path
    environment: dict[str, str]
    supplied: Path
    inherited: Path

    def assert_held_where_supplied(self) -> None:
        """Require a holder in the supplied registry and no other registry."""
        status, _ = LeaseRegistry(self.supplied).try_exclusive(self.unit)
        assert status is LeaseStatus.BUSY, "the supplied registry holds no lock"
        assert not self.inherited.exists(), "the process's own registry was used"


def _places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str) -> _Places:
    """Point ``variable`` one way for this process and another for the launch.

    Returns
    -------
    _Places
        The fixture unit, the environment to supply and both registry paths.
    """
    workspace = make_workspace(tmp_path / "workspace")
    monkeypatch.chdir(workspace)
    environment = launcher_environment(tmp_path, workspace)
    suffix = Path("rust-cleanup", "leases")
    below = Path() if variable == "XDG_STATE_HOME" else Path(".local", "state")
    if variable == "HOME":
        del environment["XDG_STATE_HOME"]
        monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    own = tmp_path / "process-own"
    monkeypatch.setenv(variable, str(own))
    return _Places(
        workspace / "target",
        environment,
        Path(environment[variable]) / below / suffix,
        own / below / suffix,
    )


def _launch(
    places: _Places,
    *options: str,
    registry: LeaseRegistry | None = None,
    dependencies: LaunchDependencies | None = None,
) -> int:
    """Launch a fixture build with the supplied environment.

    Returns
    -------
    int
        The launcher's status.
    """
    return lease_launcher.main(
        [*options, "--", "cargo", "build"],
        lease_registry=registry,
        environment=places.environment,
        dependencies=dependencies,
    )


def _refuse_resolution(*_: object) -> typ.NoReturn:
    """Fail unit resolution, which reaches the refusal path before any lock.

    Raises
    ------
    LeaseIdentityError
        Always.
    """
    message = "fixture cannot resolve the units"
    raise LeaseIdentityError(message)


def _checking_workload(
    check: cabc.Callable[[], None],
) -> cabc.Callable[[cabc.Sequence[str], cabc.Mapping[str, str]], int]:
    """Stand in for the workload, checking the locks while it would run.

    Returns
    -------
    collections.abc.Callable
        A workload that returns a status no refusal uses.
    """

    def workload(
        _command: cabc.Sequence[str], _environment: cabc.Mapping[str, str]
    ) -> int:
        """Check, then report the fixture status.

        Returns
        -------
        int
            Seventeen.
        """
        check()
        return 17

    return workload


@pytest.mark.parametrize("variable", ["XDG_STATE_HOME", "HOME"])
def test_a_started_workload_is_leased_where_its_environment_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    """The acquisition path derives the registry from the supplied mapping."""
    places = _places(tmp_path, monkeypatch, variable)
    workload = _checking_workload(places.assert_held_where_supplied)

    status = _launch(places, dependencies=LaunchDependencies(workload=workload))

    assert status == 17, "the workload must have run its checks"


def test_an_unleased_start_locks_where_its_environment_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal path takes its own locks in the supplied registry."""
    places = _places(tmp_path, monkeypatch, "XDG_STATE_HOME")
    _, seeded = LeaseRegistry(places.supplied).acquire_shared(places.unit)
    assert seeded is not None, "the cleaner's registry exists beforehand"
    seeded.release()
    monkeypatch.setattr(lease_launcher, "lease_units_for", _refuse_resolution)
    monkeypatch.setattr(
        lease_unleased,
        "start_workload",
        _checking_workload(places.assert_held_where_supplied),
    )

    status = _launch(places, "--unleased-on-refusal", str(tmp_path / "journal"))

    assert status == 17, "the unleased workload must have run its checks"


def test_an_injected_registry_outranks_both_environments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caller's own registry is used whatever the mappings say."""
    places = _places(tmp_path, monkeypatch, "XDG_STATE_HOME")
    injected = dc.replace(places, supplied=tmp_path / "injected")
    workload = _checking_workload(injected.assert_held_where_supplied)

    status = _launch(
        places,
        registry=LeaseRegistry(injected.supplied),
        dependencies=LaunchDependencies(workload=workload),
    )

    assert status == 17, "the workload must have run its checks"
    assert not places.supplied.exists(), "no default registry was also made"


def test_strict_custody_fences_the_supplied_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pending link lands where the workload's cleaner will look."""
    places = _places(tmp_path, monkeypatch, "XDG_STATE_HOME")

    def while_armed() -> None:
        """Look for the fence where the workload's cleaner would."""
        assert list(places.supplied.glob("*.pending")), "no fence where supplied"
        assert not places.inherited.exists(), "the process's own registry was used"

    launch_with_armed_custody(
        tmp_path / "events",
        lambda dependencies: _launch(
            places, "--lease-handoff", "v1", dependencies=dependencies
        ),
        while_armed,
    )


def _without_any_home(places: _Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave neither the mapping nor the account with a usable home."""

    def no_account() -> typ.NoReturn:
        """Fail as a missing user database entry does.

        Raises
        ------
        CleanupError
            Always.
        """
        message = "no home"
        raise CleanupError(message)

    for name in ("HOME", "XDG_STATE_HOME"):
        places.environment.pop(name, None)
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(xdg, "_account_home", no_account)


@pytest.mark.parametrize("journal", [False, True])
def test_a_missing_home_fails_only_where_a_registry_is_needed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, journal: bool
) -> None:
    """A plain refusal still reports; an unleased start still raises."""
    places = _places(tmp_path, monkeypatch, "XDG_STATE_HOME")
    _without_any_home(places, monkeypatch)
    monkeypatch.setattr(lease_launcher, "lease_units_for", _refuse_resolution)

    if journal:
        with pytest.raises(CleanupError, match="no home"):
            _launch(places, "--unleased-on-refusal", str(tmp_path / "journal"))
    else:
        assert _launch(places) == lease_launcher.EXIT_REFUSED, "refused, not raised"


def test_a_missing_home_still_raises_at_acquisition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolution succeeds first, and the error surfaces when locking starts."""
    places = _places(tmp_path, monkeypatch, "XDG_STATE_HOME")
    _without_any_home(places, monkeypatch)
    resolved: list[Path] = []

    def resolve(*_: object) -> tuple[Path, ...]:
        """Record that resolution ran before the failure.

        Returns
        -------
        tuple[pathlib.Path, ...]
            The fixture unit.
        """
        resolved.append(places.unit)
        return (places.unit,)

    monkeypatch.setattr(lease_launcher, "lease_units_for", resolve)

    with pytest.raises(CleanupError, match="no home"):
        _launch(places)
    assert resolved == [places.unit], "nothing failed before resolution"
