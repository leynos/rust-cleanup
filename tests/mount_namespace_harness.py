"""Sweep two targets that have something mounted inside them.

One is mounted before the sweep and one during it, after discovery. The mount
itself is a parameter, so the arrangement runs against a scripted table in the
ordinary suite and against a real bind mount in a private mount namespace.

Run as a program only inside a new mount namespace: it refuses to mount in the
namespace of the process that started it.
"""

import dataclasses
import json
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs mount inside a private namespace.
import sys
import typing as typ
from pathlib import Path

from sweep_support import inert_sweep

from rust_cleanup.active_build import BuildStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_MOUNT_NAMESPACE = Path("/proc/self/ns/mnt")


@dataclasses.dataclass(frozen=True, slots=True)
class _MountsBeforeDeletion:
    """Mount inside one target once it has been planned."""

    target: Path
    mount: cabc.Callable[[], None]

    def detect(self, target_path: Path) -> BuildStatus:
        """Mount if the target is about to be deleted, and report it free.

        Returns
        -------
        BuildStatus
            Always free.
        """
        if target_path == self.target.resolve():
            self.mount()
        return BuildStatus.FREE


def exercise(work: Path, mount: cabc.Callable[[Path, Path], None]) -> dict[str, object]:
    """Sweep ``work`` while ``mount`` puts outside data inside two targets.

    Parameters
    ----------
    work : pathlib.Path
        Empty directory to build the arrangement in.
    mount : collections.abc.Callable[[pathlib.Path, pathlib.Path], None]
        Mounts the first directory on the second.

    Returns
    -------
    dict[str, object]
        The discovery reasons, the reasons found before deletion, and whether
        the outside data survived.

    Examples
    --------
    ``exercise(tmp_path, bind_mount)["kept"]`` is ``True`` when nothing behind
    a mount was deleted.
    """
    outside = work / "outside"
    outside.mkdir()
    (outside / "keep").touch()
    early, late = (work / "root" / name / "target" for name in ("early", "late"))
    for target in (early, late):
        (target / "data").mkdir(parents=True)
        (target / "CACHEDIR.TAG").touch()
    mount(outside, early / "data")

    detector = _MountsBeforeDeletion(late, lambda: mount(outside, late / "data"))
    outcome = inert_sweep(work / "root", work, detector_factory=lambda: detector)
    return {
        "omissions": [item.reason for item in outcome.omissions],
        "protected": dict(outcome.protection_reasons),
        "kept": (outside / "keep").exists() and early.exists() and late.exists(),
    }


def _bind_mount(source: Path, target: Path) -> None:
    """Bind ``source`` on ``target``, within the same file system."""
    subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed arguments, no shell.
        ("mount", "--bind", str(source), str(target)),  # ruff: ignore[start-process-with-partial-path] - resolved from PATH.
        check=True,
    )


def main(parent_namespace: str, work: str) -> None:
    """Run the arrangement with real bind mounts and print what happened.

    Parameters
    ----------
    parent_namespace : str
        The caller's mount namespace, as ``/proc/self/ns/mnt`` reads.
    work : str
        Empty directory to build the arrangement in.

    Raises
    ------
    SystemExit
        If this process shares the caller's mount namespace.

    Examples
    --------
    Passing the caller's own namespace makes it refuse to mount.
    """
    if str(_MOUNT_NAMESPACE.readlink()) == parent_namespace:
        message = "refusing to mount outside a private mount namespace"
        raise SystemExit(message)
    print(json.dumps(exercise(Path(work), _bind_mount)))


if __name__ == "__main__":
    main(*sys.argv[1:])
