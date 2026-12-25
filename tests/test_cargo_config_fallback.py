"""Contracts for what is held besides the directories ``--config`` names."""

import errno
import os
import pathlib
import stat
import typing as typ

import cargo_resolution_support as support
import pytest

from rust_cleanup import cargo_dirs, lease_identity
from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_lock_targets import UnsafeStartError, Workload, lock_targets
from rust_cleanup.lease_revalidation import outputs_changed

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def test_without_a_manifest_there_is_no_fallback(tmp_path: Path) -> None:
    """Only ``--config`` names a directory, so only it is held."""
    words = ("cargo", "build", "--config", "build.target-dir='named'")

    units = build_lease_units(tmp_path, words, support.cargo_environment(tmp_path))

    assert tmp_path / "named" in units, "the named directory was not leased"
    assert tmp_path / "target" not in units, "a fallback was invented"


def test_an_overridden_template_still_leaves_the_build_leased(tmp_path: Path) -> None:
    """Cargo ignores the file's template; the usual target is still held."""
    workspace = support.make_workspace(tmp_path / "ws")
    support.write_config(workspace, "build.build-dir = '{cargo-cache-home}/x'\n")
    words = ("cargo", "build", "--config", "build.build-dir='{workspace-root}/i'")
    environment = support.cargo_environment(tmp_path)

    units = build_lease_units(workspace, words, environment)

    assert {workspace / "i", workspace / "target"} <= set(units), "too few"
    with pytest.raises(LeaseIdentityError, match="template"):
        build_lease_units(workspace, ("cargo", "build"), environment)


def test_an_overridden_link_loop_still_leaves_the_build_leased(
    tmp_path: Path,
) -> None:
    """A ``target-dir`` Cargo will not use cannot stop the build."""
    workspace = support.make_workspace(tmp_path / "ws")
    (workspace / "loop").symlink_to("loop")
    support.write_config(workspace, "build.target-dir = 'loop/out'\n")
    words = ("cargo", "build", "--config", "build.target-dir='named'")

    units = build_lease_units(workspace, words, support.cargo_environment(tmp_path))

    assert workspace / "named" in units, "the named directory was not leased"


def test_any_other_failure_of_the_fallback_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A configuration that stops being readable between reads is refused."""
    workspace = support.make_workspace(tmp_path / "ws")
    real = cargo_dirs._configured_value
    reads: list[int] = []

    def failing_the_second_read(
        cwd: Path, environment: cabc.Mapping[str, str]
    ) -> object:
        """Read once, then fail.

        Returns
        -------
        object
            The first reading.

        Raises
        ------
        LeaseIdentityError
            From the second read on.
        """
        reads.append(1)
        if len(reads) > 1:
            msg = "cannot read Cargo configuration"
            raise LeaseIdentityError(msg)
        return real(cwd, environment)

    monkeypatch.setattr(cargo_dirs, "_configured_value", failing_the_second_read)
    words = ("cargo", "build", "--config", "build.target-dir='named'")

    with pytest.raises(LeaseIdentityError, match="cannot read"):
        build_lease_units(workspace, words, support.cargo_environment(tmp_path))


def _workload_with_an_overridden_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> Workload:
    """Override a configured directory whose resolution fails with ``code``.

    Returns
    -------
    Workload
        A build whose ``--config`` names another directory.
    """
    workspace = support.make_workspace(tmp_path / "ws")
    support.write_config(workspace, "build.target-dir = 'from-file'\n")
    real = lease_identity._resolve_once

    def failing(path: Path) -> Path:
        """Resolve any other path.

        Returns
        -------
        pathlib.Path
            The canonical path.

        Raises
        ------
        OSError
            For the configured directory.
        """
        if path.name == "from-file":
            raise OSError(code, os.strerror(code))
        return real(path)

    monkeypatch.setattr(lease_identity, "_resolve_once", failing)
    monkeypatch.chdir(workspace)
    words = ("cargo", "build", "--config", "build.target-dir='named'")
    return Workload(words, support.cargo_environment(tmp_path), workspace)


@pytest.mark.parametrize("code", [errno.EMFILE, errno.EIO, errno.ENOMEM])
def test_a_host_failure_never_narrows_what_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """The host, not the path, failed, so the directory may well exist."""
    workload = _workload_with_an_overridden_directory(tmp_path, monkeypatch, code)

    with pytest.raises(UnsafeStartError):
        lock_targets(workload)


@pytest.mark.parametrize("code", [errno.EACCES, errno.ELOOP, errno.ENOTDIR])
def test_an_unusable_overridden_path_still_leaves_the_build_leased(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """The failure describes a path that Cargo will not use."""
    workload = _workload_with_an_overridden_directory(tmp_path, monkeypatch, code)

    units = build_lease_units(workload.cwd, workload.command, workload.environment)

    assert workload.cwd / "named" in units, "the named directory was not leased"


def test_a_host_failure_of_a_named_directory_refuses_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A looped target cannot be named; the build directory only failed now."""
    workload = _workload_with_an_overridden_directory(
        tmp_path, monkeypatch, errno.EMFILE
    )
    (workload.cwd / "loop").symlink_to("loop")
    environment = {
        **workload.environment,
        "CARGO_TARGET_DIR": "loop/out",
        "CARGO_BUILD_BUILD_DIR": "from-file",
    }

    with pytest.raises(UnsafeStartError):
        lock_targets(Workload(("cargo", "build"), environment, workload.cwd))


def _stat_failing(monkeypatch: pytest.MonkeyPatch, name: str, code: int) -> None:
    """Make examining any path called ``name`` fail with ``code``."""
    real = pathlib.Path.stat

    def failing(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        """Examine any other path.

        Returns
        -------
        os.stat_result
            What the path is.

        Raises
        ------
        OSError
            For the chosen name.
        """
        if self.name == name:
            raise OSError(code, os.strerror(code))
        return real(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(pathlib.Path, "stat", failing)


def test_a_value_the_host_cannot_look_up_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The value reads as an assignment, but is a file that redirects."""
    workspace = support.make_workspace(tmp_path / "ws")
    (workspace / "build.jobs=1").write_text("build.target-dir = 'moved'\n", "utf-8")
    monkeypatch.chdir(workspace)
    words = ("cargo", "build", "--config", "build.jobs=1")
    workload = Workload(words, support.cargo_environment(tmp_path), workspace)
    held = build_lease_units(workspace, words, workload.environment)
    _stat_failing(monkeypatch, "build.jobs=1", errno.EIO)

    refusal = outputs_changed(workspace, words, held, workload.environment)

    assert tmp_path / "moved" in held, "the file was not read as Cargo reads it"
    assert refusal is not None, "the start was allowed"
    with pytest.raises(UnsafeStartError):
        lock_targets(workload)


def test_an_assignment_too_long_to_be_a_path_is_still_read(tmp_path: Path) -> None:
    """The kernel refuses to look it up, so no such file can exist."""
    workspace = support.make_workspace(tmp_path / "ws")
    flags = "build.rustflags=['--cfg', 'x" + "y" * 400 + "']"
    words = ("cargo", "build", "--config", flags)

    units = build_lease_units(workspace, words, support.cargo_environment(tmp_path))

    assert workspace / "target" in units, "an ordinary build was not leased"


def _tree(root: Path) -> dict[str, tuple[int, int, int, int]]:
    """Read every entry's mode, size, and modification and change times.

    Returns
    -------
    dict[str, tuple[int, int, int, int]]
        By path; a link is read, not followed.
    """
    found = {str(path): path.lstat() for path in (root, *root.rglob("*"))}
    return {
        path: (
            stat.S_IMODE(seen.st_mode),
            seen.st_size,
            seen.st_mtime_ns,
            seen.st_ctime_ns,
        )
        for path, seen in found.items()
    }


@pytest.mark.parametrize("resolve", [resolve_build_directories, build_lease_units])
def test_resolving_changes_nothing(
    tmp_path: Path, resolve: cabc.Callable[..., object]
) -> None:
    """Reading ``--config`` creates, changes and removes no entry."""
    workspace = support.make_workspace(tmp_path / "ws")
    support.write_config(workspace, "build.target-dir = 'from-file'\n")
    (workspace / "c.toml").write_text("build.build-dir = 'intermediate'\n", "utf-8")
    words = ("cargo", "build", "--config", "c.toml")
    words += ("--config", "build.target-dir='named'")
    before = _tree(tmp_path)

    resolve(workspace, words, support.cargo_environment(tmp_path))

    assert _tree(tmp_path) == before, "resolution touched the tree"
