"""Two private units, one stale whole sentinel and one retained group.

Keep input evidence separate from the cleaner's own observations. File
snapshots use the survival suite's no-atime reader. The expected removal
prefix comes from the handwritten attempt fixture.
"""

import dataclasses
import json
import os
import tomllib
import typing as typ

import pytest
from attempt_support import ORDER
from matrix_contract import require
from relisting_support import HASH, write_unit
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW, Lab
from test_mixed_pressure_state import _check, _seed

from rust_cleanup.artefact_vocabulary import GroupLayout

if typ.TYPE_CHECKING:
    from pathlib import Path

    from matrix_contract import Row

TTL = {"normal": 7200, "pressure": 600, "critical": 120}
CUSTOM = {"normal": 10800, "pressure": 900, "critical": 240}
DAYS = {"default": 2, "cli1": 1, "file3": 3, "override7": 7}
READINGS = {"normal": 70, "pressure": 82, "critical": 97}
EXIT = {"pressure": 75, "critical": 90}


def level(row: Row, name: str) -> str:
    """Require a non-null level at a stage which must exist.

    Returns
    -------
    str
        The required string value.
    """
    value = row[name]
    if value is None:
        pytest.fail(f"missing {name} in {row}")
    return value


def _age(value: float, cutoff: float) -> str:
    """Classify a physical timestamp relative to a known cutoff.

    Returns
    -------
    str
        The relation between the observed use and the cutoff.
    """
    if value > NOW:
        return "future"
    if value == cutoff:
        return "equal"
    return "older" if value < cutoff else "recent"


@dataclasses.dataclass(slots=True)
class Subject:
    """Fixture facts and expectations for exactly one CLI command."""

    lab: Lab
    setup: Row
    trace: Row
    target: Path = dataclasses.field(init=False)
    whole: Path = dataclasses.field(init=False)
    profile: Path = dataclasses.field(init=False)
    layout: GroupLayout = dataclasses.field(init=False)
    flags: list[str] = dataclasses.field(default_factory=lambda: ["--artefacts"])
    before: dict = dataclasses.field(init=False)
    outside: Path = dataclasses.field(init=False)
    protected: tuple = dataclasses.field(init=False)
    times: dict = dataclasses.field(init=False)

    @property
    def mode(self) -> str:
        """Nominal physical fixture mode when the initial reading is unavailable."""
        return self.trace["mode"] or "normal"

    @property
    def ttl(self) -> int:
        """The independent whole age in seconds."""
        return (CUSTOM if self.setup["whole_ttl"] == "custom" else TTL)[self.mode]

    @property
    def limit(self) -> int:
        """The independent group cutoff as a Unix timestamp."""
        return NOW - DAY * DAYS[level(self.setup, "group_ttl")]

    @property
    def dry(self) -> bool:
        """Distinguish preview from opt-in execution."""
        return "--dry-run" in self.flags

    @property
    def selected(self) -> bool:
        """The whole sentinel is eligible only on a measured, strictly old row."""
        return self.trace["activity"] == "stale"

    @property
    def scope(self) -> Path:
        """The one disposable scan root."""
        return self.target.parents[1]

    def __post_init__(self) -> None:
        """Plant the physical subject and an unrelated protected file."""
        previous = level(self.setup, "prior")
        _seed(self.lab, **({} if previous == "absent" else {"a": previous}))
        self._configure()
        self.target = self.lab.target("kept")
        delta = {"stale": 1, "equal": 0, "recent": -1}[level(self.setup, "activity")]
        self.whole = self.lab.target("cold", self.ttl + delta)
        self.layout = GroupLayout(self.setup["layout"])
        write_unit(self.target, self.layout)
        self.profile = self.target / "debug"
        if self.setup["protocol"] == "absent":
            (self.profile / ".cargo-lock").unlink()
        if self.setup["protocol"] == "unlisted":
            (self.profile / ".cargo-other-lock").touch()
        use = {
            "older": self.limit - 1,
            "equal": self.limit,
            "recent": self.limit + 1,
            "future": NOW + 1,
            "unavailable": self.limit - 1,
        }[level(self.setup, "evidence")]
        for path in [*self.profile.rglob("*"), self.profile]:
            os.utime(path, (use, use))
        (self.scope / "outside").write_bytes(b"outside")
        self.outside = self.lab.target("excluded", 7 * DAY, volume="b")
        self.protected = self._outside_evidence()
        self.before = _everything(self.scope)
        self.times = self._times()

    def _outside_evidence(self) -> tuple:
        """Pin the complete neighbouring tree independently of in-scope state.

        Returns
        -------
        tuple
            Entry identities, contents and times, excluding directory atimes
            that the snapshot traversal itself can advance.
        """
        root = self.outside.parents[1]
        names = _everything(root)
        times = {}
        for name in names:
            path = root / name
            entry = path.lstat()
            times[name] = (
                entry.st_dev,
                entry.st_ctime_ns,
                entry.st_mtime_ns,
                entry.st_atime_ns if path.is_file() else None,
            )
        return names, times

    def _configure(self) -> None:
        """Drive the file and CLI parsers, including a conflicting file age."""
        if self.setup["run"] == "dry":
            self.flags.append("--dry-run")
        if self.setup["whole_ttl"] == "custom":
            for mode, seconds in CUSTOM.items():
                self.flags.extend([f"--{mode}-stale-after", f"{seconds}s"])
        source = self.setup["group_ttl"]
        if source in {"file3", "override7"}:
            self.lab.config.write_text(
                '[cleanup.artefacts]\nstale_after = "3d"\n', encoding="utf-8"
            )
        if source in {"cli1", "override7"}:
            self.flags.extend([
                "--artefact-stale-after",
                "1d" if source == "cli1" else "7d",
            ])

    def _times(self) -> dict[str, tuple[int, int | None]]:
        """Record owned directory mtimes and regular file atimes and mtimes.

        Returns
        -------
        dict[str, tuple[int, int | None]]
            Relative names and the timestamps tested by the oracle.
        """
        result = {}
        for path in self.profile.rglob("*"):
            entry = path.stat()
            result[str(path.relative_to(self.target))] = (
                entry.st_mtime_ns,
                entry.st_atime_ns if path.is_file() else None,
            )
        return result

    def _policy_inputs(self) -> Row:
        """Separate input precedence from the resolved policy observed later.

        Returns
        -------
        Row
            The distinct configured whole and group ages.
        """
        file_value = None
        if self.lab.config.exists():
            settings = tomllib.loads(self.lab.config.read_text(encoding="utf-8"))
            file_value = settings["cleanup"]["artefacts"]["stale_after"]
        command = None
        option = "--artefact-stale-after"
        if option in self.flags:
            command = self.flags[self.flags.index(option) + 1]
        choices: dict[tuple[str | None, str | None], str] = {
            (None, None): "default",
            (None, "1d"): "cli1",
            ("3d", None): "file3",
            ("3d", "7d"): "override7",
        }
        actual = choices[file_value, command]
        whole = [f"--{mode}-stale-after" in self.flags for mode in CUSTOM]
        require(all(whole) or not any(whole), self.flags)
        return {"group_ttl": actual, "whole_ttl": "custom" if all(whole) else "default"}

    def physical(self) -> Row:
        """Read fixture evidence without borrowing a planned or terminal record.

        Returns
        -------
        Row
            The levels independently read from the fixture.
        """
        legacy = (self.profile / ".fingerprint" / f"p-{HASH}" / "lib-p").is_file()
        unit = (self.profile / "build" / "p" / HASH / "fingerprint/lib-p").is_file()
        require(legacy != unit, self.profile)
        protocol = "present"
        if not (self.profile / ".cargo-lock").is_file():
            protocol = "absent"
        if (self.profile / ".cargo-other-lock").is_file():
            protocol = "unlisted"
        activity = _age((self.whole / "build.o").stat().st_mtime, NOW - self.ttl)
        state = json.loads(self.lab.state.read_bytes())["filesystems"]
        home = self.lab.home
        key = f"{home / 'a'}\x00{home.stat().st_dev}"
        return {
            **self._policy_inputs(),
            "prior": state.get(key, "absent"),
            "layout": "legacy" if legacy else "per-unit",
            "protocol": protocol,
            "activity": "stale" if activity == "older" else activity,
            "run": "dry" if self.dry else "real",
        }

    def clocks(self) -> tuple[float | None, ...]:
        """Preserve equality after preceding work. Lose only the requested read.

        Returns
        -------
        tuple[float | None, ...]
            The bounded stream of initial and post-removal readings.
        """
        if self.trace["mode"] is None:
            return (None,)
        initial = READINGS[self.mode]
        if self.dry:
            return (initial,)
        # Only pressure measures whole operations. Every entered remover
        # is measured, even if the first call refuses to remove a member.
        reads = int(self.selected and self.mode != "normal")
        reads += int(self.trace["removal"] is not None)
        values = [initial if self.mode == "normal" else EXIT[self.mode]] * reads
        if self.trace["usage"] == "reread_loss":
            require(values, self.trace)
            return initial, *values[:-1], None
        return initial, *values

    def expected_members(self) -> tuple[str, ...]:
        """Return a complete ordered closure or the one confirmed output.

        Returns
        -------
        tuple[str, ...]
            The exact names expected to disappear, in order.
        """
        names = ORDER[self.layout]
        if self.trace["removal"] == "success":
            return names
        return names[:1] if self.trace["removal"] == "partial" else ()

    def _expected_losses(self) -> set[str]:
        """Include both commanded losses and any test-induced lock removal.

        Returns
        -------
        set[str]
            Fixture-relative names that must disappear from the scan root.
        """
        gone = {f"kept/target/{name}" for name in self.expected_members()}
        if self.trace["guard"] == "unsupported":
            gone.add("kept/target/debug/.cargo-lock")
        if self.selected and not self.dry:
            gone.update(
                k
                for k in self.before
                if k == "cold/target" or k.startswith("cold/target/")
            )
        return gone

    def check_disk(self) -> None:
        """Assert exact survival, allowing only a directed missing lock fault."""
        require(
            self._outside_evidence() == self.protected, "changed outside scan roots"
        )
        gone = self._expected_losses()
        require(gone <= self.before.keys(), gone - self.before.keys())
        expected = {k: v for k, v in self.before.items() if k not in gone}
        require(_everything(self.scope) == expected, self.trace)
        for name, pair in self._times().items():
            if pair[1] is not None or not self.expected_members():
                require(self.times[name] == pair, (name, pair, self.times[name]))
        prior = level(self.setup, "prior")
        persisted = prior if self.dry or self.trace["usage"] != "known" else self.mode
        _check(self.lab, **({} if persisted == "absent" else {"a": persisted}))
