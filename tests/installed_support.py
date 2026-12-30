"""Fresh disposable scopes for installed rust-cleanup acceptance only."""

import contextlib
import dataclasses
import enum
import json
import os
import shutil
import tempfile
import typing as typ
from pathlib import Path
from time import monotonic

import baseline_admission
import installed_wheel as wheel
import pytest
from installed_wheel import identity, regular, require

from rust_cleanup.atime_mounts import mount_id
from rust_cleanup.mount_probe import mount_reason

if typ.TYPE_CHECKING:
    import collections.abc as cabc

type Identity = tuple[int, int]

CONFIG = b"""[cleanup.pressure]
enter_percent = 99
exit_percent = 75
[cleanup.critical]
enter_percent = 100
exit_percent = 90
"""
PRIVATE = (
    "HOME",
    "CARGO_HOME",
    "TMPDIR",
    "XDG_CONFIG_HOME",
    "XDG_STATE_HOME",
    "XDG_RUNTIME_DIR",
    "XDG_CACHE_HOME",
)
PINS = tuple(
    "RUST_CLEANUP_INSTALLED_" + k for k in ("STAGE", "SOURCE", "SHA256", "RUNTIME")
)
EVENT = "rust-cleanup-event "


def _space(stage: Path) -> None:
    """Stop before an experiment can put pressure on the shared mount."""
    usage = shutil.disk_usage(stage)
    require(
        usage.free >= 12 * 1024**3 and usage.used < 0.99 * usage.total,
        "insufficient headroom",
    )


def _stage(stage: Path) -> tuple[Identity, int]:
    """Refuse stages outside this checkout's private build directory.

    Returns
    -------
    tuple
        Observed stage identity and mount ID.
    """
    build = wheel.REPO / "build"
    require(
        stage.parent == build and stage.name.startswith("installed-acceptance."),
        "wrong stage",
    )
    identity(build)
    key = identity(stage, private=True)
    require(mount_reason(build) is None, "unsafe mount under build")
    fd = os.open(stage, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return key, mount_id(fd)
    finally:
        os.close(fd)


class Mode(enum.Enum):
    """The only switches admitted to this installed acceptance lane."""

    PREVIEW = ("--dry-run", "--artefacts")
    DISABLED = ("--no-artefacts",)
    CLEANUP = ("--artefacts",)


@dataclasses.dataclass(frozen=True, slots=True)
class Observation:
    """One invocation with structured evidence for independent effect checks."""

    stdout: str
    stderr: str
    events: tuple[dict[str, object], ...]
    seconds: float
    status: int

    @staticmethod
    def _validate_counts(last: dict[str, object]) -> None:
        """Require one protected target and integer counters even for zero."""
        counts = {
            "scanned": 1,
            "protected": 1,
            "eligible": 0,
            "deleted": 0,
            "failed": 0,
        }
        for name, count in counts.items():
            value = last.get(name)
            require(type(value) is int and value == count, f"unexpected {name}")

    def _validate_operations(self, mode: Mode) -> None:
        """Reject group operations during preview and rollback."""
        if mode is not Mode.CLEANUP:
            for event in self.events:
                require(
                    event.get("operation")
                    not in {"artefact_inventory", "artefact_deletion"},
                    "unexpected group operation",
                )

    def validate(self, mode: Mode) -> None:
        """Require observed normal retention, regardless of config intent."""
        first, last = (
            e for e in self.events if e.get("operation") == "filesystem_decision"
        )
        self._validate_operations(mode)
        dry = mode is Mode.PREVIEW
        require(
            self.status == 0
            and first.get("lifecycle") == "start"
            and last.get("lifecycle") == "finish",
            "incomplete decision",
        )
        run = first.get("correlation")
        require(
            isinstance(run, str)
            and bool(run.strip())
            and run == last.get("correlation"),
            "uncorrelated decision",
        )
        require(
            first.get("dry_run") is dry
            and first.get("mode") == last.get("mode") == "normal"
            and last.get("outcome") == "completed",
            "unsafe decision",
        )
        self._validate_counts(last)
        action = "Would delete" if dry else "Deleted"
        require(
            f"{action} 0 of 1 target directories" in self.stdout.splitlines(),
            "wrong target summary",
        )


@dataclasses.dataclass(frozen=True, slots=True)
class Candidate(wheel.Wheel):
    """A pinned wheel and the observed identity of its private stage."""

    location: tuple[Identity, int]
    pins: tuple[str, ...]

    def check_stage(self) -> None:
        """Recheck the admitted directory and available disk space."""
        require(_stage(self.stage) == self.location, "changed stage")
        _space(self.stage)

    @contextlib.contextmanager
    def case(self) -> cabc.Generator[Case]:
        """Retain failed cases and remove only the still-owned successful tree.

        Yields
        ------
        Case
            An empty project and separate private configuration and state.
        """
        self.check_stage()
        root = Path(tempfile.mkdtemp(prefix="case-", dir=self.stage))
        marker = baseline_admission.mark(root)
        paths = (root, *(root / key for key in ("project", *PRIVATE)))
        for path in paths[1:]:
            path.mkdir(mode=0o700)
        (root / "config.toml").write_bytes(CONFIG)
        identities = {p: identity(p, private=True) for p in paths}
        case = Case(self, root, marker, identities)
        case.check()
        try:
            yield case
        except BaseException as error:
            error.add_note(f"Retained failed acceptance case {root}")
            raise
        case.check()
        require(shutil.rmtree.avoids_symlink_attacks, "unsafe teardown")
        shutil.rmtree(root)
        require(not os.path.lexists(root), "incomplete teardown")


@dataclasses.dataclass(slots=True)
class Case:
    """One generated crate tree, which may bind one current Cargo target."""

    candidate: Candidate
    root: Path
    marker: str
    directories: dict[Path, Identity]
    _bound: Identity | None = None

    @property
    def mount_id(self) -> int:
        """The admitted stage mount ID."""
        return self.candidate.location[1]

    @property
    def project(self) -> Path:
        """The only allowed scan root."""
        return self.root / "project"

    @property
    def target(self) -> Path:
        """The only allowed Cargo output."""
        return self.project / "target"

    def environment(self) -> dict[str, str]:
        """Return a fresh environment without caller overrides.

        Returns
        -------
        dict
            The complete private environment for env -i.
        """
        return wheel.SYSTEM | {key: str(self.root / key) for key in PRIVATE}

    def check(self) -> Path:
        """Reject changed ownership, missing markers, links and mounts.

        Returns
        -------
        Path
            The verified working directory for a fixture command.
        """
        self.candidate.check_stage()
        require(
            self.root.parent == self.candidate.stage and self.root in self.directories,
            "foreign case",
        )
        for path, pin in self.directories.items():
            require(identity(path, private=True) == pin, f"replaced directory {path}")
        require(
            regular(self.root / baseline_admission.MARKER) == self.marker.encode(),
            "wrong case marker",
        )
        require(regular(self.root / "config.toml") == CONFIG, "wrong private config")
        if self._bound is not None or os.path.lexists(self.target):
            target = identity(self.target)
            require(self._bound in {None, target}, "replaced target")
        return self.project

    def bind_target(self) -> None:
        """Pin the current Cargo output before an installed invocation."""
        target = identity(self.target)
        self.check()
        self._bound = target

    def prepare_clean(self) -> None:
        """Allow the designated full Cargo clean to remove a checked target."""
        self.check()
        require(self._bound == identity(self.target), "cannot clean an unbound target")
        self._bound = None

    def invoke(self, mode: Mode) -> Observation:
        """Run only the admitted console script and require normal retention.

        Returns
        -------
        Observation
            Ordered events and human output for matrix assertions.
        """
        require(isinstance(mode, Mode), "unsupported invocation")
        require(self._bound is not None, "unbound target")
        self.check()
        require(self.candidate.verify() == self.candidate.pins, "changed candidate")
        environment = self.environment()
        del environment["CARGO_HOME"]
        command = self.candidate.stage / ".venv/bin/rust-cleanup"
        config = self.root / "config.toml"
        self.check()
        before = monotonic()
        result = wheel.checked(
            self.root,
            environment,
            str(command),
            "--config",
            str(config),
            "--verbose",
            *mode.value,
            str(self.project),
        )
        seconds = monotonic() - before
        self.check()
        stderr = result.stderr or ""
        events = tuple(
            json.loads(line[len(EVENT) :])
            for line in stderr.splitlines()
            if line.startswith(EVENT)
        )
        observation = Observation(
            result.stdout or "", stderr, events, seconds, result.exit_code
        )
        observation.validate(mode)
        return observation


def require_candidate() -> Candidate:
    """Opt in with all four pins and require an isolated wheel import.

    Returns
    -------
    Candidate
        A checked candidate, reusable across fresh, serial cases.
    """
    if not any(
        name in os.environ for name in (*PINS, "RUST_CLEANUP_INSTALLED_ADMISSION")
    ):
        pytest.skip("set installed acceptance stage, source, wheel and runtime pins")
    require(__debug__, "installed acceptance requires assertions enabled")
    require(all(os.getenv(key) for key in PINS), "incomplete installed candidate")
    require("PYTEST_XDIST_WORKER" not in os.environ, "installed tests must be serial")
    path, source, digest, runtime = (os.environ[key] for key in PINS)
    artefact = wheel.Wheel(Path(path), source, digest, runtime)
    location = _stage(artefact.stage)
    _space(artefact.stage)
    pins = artefact.verify()
    probe_data = artefact.probe()
    print(
        "installed-receipt",
        json.dumps(
            {
                "source": source,
                "wheel_sha256": digest,
                "tree": pins[0],
                "interpreter_sha256": pins[1],
                "scripts": pins[2:],
                "mount_id": location[1],
                **probe_data,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return Candidate(artefact.stage, source, digest, runtime, location, pins)
