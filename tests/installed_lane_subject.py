"""Build and reverify one installed subject from its committed input export.

This qualification-only composition uses the established Wheel and Candidate
checks. It never changes packaging, prepares a release or starts native Cargo.
The controller owns the finite log, evidence directory and stage lifecycle.
"""

import dataclasses
import hashlib
import os
import shutil
import sys
import tempfile
import typing as typ
from pathlib import Path

import installed_lane_inputs as inputs
import installed_support as support
import installed_wheel as wheel
from cuprum import ExecutionContext, Program, ProgramCatalogue, ProjectSettings, sh
from installed_lane_output import BoundedLog, logged, record
from installed_lane_results import small
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    from cuprum import SafeCmd, SafeCmdBuilder

GIT = Program("/usr/bin/git")
CATALOGUE = ProgramCatalogue(
    projects=[ProjectSettings("installed-qualification", (GIT,), (), ())]
)


@dataclasses.dataclass(frozen=True, slots=True)
class Subject:
    """One wheel, original private stage and exact expected runtime.

    For example, equal runtime bytes do not authorize a replaced stage inode.
    """

    stage: Path
    source: str
    runtime: str
    digest: str
    location: tuple[tuple[int, int], int]
    committed_inputs: dict[str, dict]

    def artefact(self) -> wheel.Wheel:
        """Use the existing archive/install verifier for this exact subject.

        Returns
        -------
        Wheel
            Source and wheel pins, not an unverified executable path.
        """
        return wheel.Wheel(self.stage, self.source, self.digest, self.runtime)

    def verify(self) -> dict:
        """Repeat input, stage, archive, installed-file and import verification.

        Returns
        -------
        dict
            Exact observed pins. A wrong declared runtime is refused separately.
        """
        require(
            support._stage(self.stage) == self.location, "replaced qualification stage"
        )
        support._space(self.stage)
        inputs.verify(self.stage / "source", self.committed_inputs)
        artefact = self.artefact()
        pins = artefact.verify()
        require(pins[0] == self.runtime, "wrong runtime pin")
        probe = artefact.probe()
        return {
            "source": self.source,
            "runtime": self.runtime,
            "wheel_sha256": self.digest,
            "stage_identity": self.location,
            "wheel_pins": pins,
            "installed_probe": probe,
            "committed_inputs": self.committed_inputs,
        }

    def environment(self, base: dict[str, str]) -> dict[str, str]:
        """Select this subject for the existing installed fixtures.

        Returns
        -------
        dict
            A fresh environment; for example, another subject is never inherited.
        """
        return base | {
            "RUST_CLEANUP_INSTALLED_STAGE": str(self.stage),
            "RUST_CLEANUP_INSTALLED_SOURCE": self.source,
            "RUST_CLEANUP_INSTALLED_RUNTIME": self.runtime,
            "RUST_CLEANUP_INSTALLED_SHA256": self.digest,
        }


def prepare(
    evidence: Path,
    source: str,
    context: ExecutionContext,
    sink: BoundedLog,
) -> Subject:
    """Build only the exported commit and install its locked runtime wheel.

    Returns
    -------
    Subject
        The original stage with independently reverified source/runtime pins.
    """
    root = wheel.REPO
    require(context.cwd == root, "wrong qualification checkout")
    runtime = wheel._revision(source)
    require(
        not os.path.lexists(evidence / "stage.json"),
        "an earlier stage needs separate recovery",
    )
    build = root / "build"
    build.mkdir(mode=0o700, exist_ok=True)
    identity(build)
    stage = Path(tempfile.mkdtemp(prefix="installed-acceptance.", dir=build))
    record(
        evidence / "stage.json",
        {
            "stage": str(stage),
            "identity": identity(stage, private=True),
            "source": source,
            "runtime": runtime,
        },
    )
    location = support._stage(stage)
    support._space(stage)
    archive = stage / "source.tar"
    git = sh.make(GIT, catalogue=CATALOGUE)
    _successful(
        git("archive", "--format=tar", "--output", str(archive), source),
        context,
        sink,
    )
    committed = inputs.unpack(archive, stage / "source")
    require(
        {"pyproject.toml", "uv.lock", "README.md", "rust_cleanup/__init__.py"}
        <= committed.keys(),
        "incomplete build input export",
    )
    digest = _install(stage, evidence, context, sink)
    subject = Subject(stage, source, runtime, digest, location, committed)
    subject.verify()
    return subject


def _uv_command() -> SafeCmdBuilder:
    """Resolve packaging only when the installed subject is actually prepared.

    Returns
    -------
    SafeCmdBuilder
        The existing allowlisted uv command, never an import-time host lookup.
    """
    executable = Program(str(Path(shutil.which("uv") or "/unavailable/uv").resolve()))
    catalogue = ProgramCatalogue(
        projects=[ProjectSettings("installed-uv", (executable,), (), ())]
    )
    return sh.make(executable, catalogue=catalogue)


def _install(
    stage: Path, evidence: Path, context: ExecutionContext, sink: BoundedLog
) -> str:
    """Install a wheel built from the original export and locked dependencies.

    Returns
    -------
    str
        The digest of the only candidate archive before any native case.
    """
    uv = _uv_command()
    exported = stage / "source"
    context = dataclasses.replace(context, cwd=exported)
    requirements = evidence / "runtime.requirements.txt"
    python = stage / ".venv/bin/python"
    commands = (
        ("--version",),
        (
            "build",
            "--verbose",
            "--wheel",
            "--out-dir",
            str(stage / "wheels"),
            str(exported),
        ),
        ("venv", "--python", sys.executable, str(stage / ".venv")),
        (
            "export",
            "--frozen",
            "--no-dev",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--output-file",
            str(requirements),
        ),
        (
            "pip",
            "install",
            "--python",
            str(python),
            "--no-build",
            "--require-hashes",
            "-r",
            str(requirements),
        ),
    )
    for words in commands:
        _successful(uv(*words), context, sink)
    archives = tuple((stage / "wheels").glob("*.whl"))
    require(len(archives) == 1, "unexpected candidate wheel count")
    candidate = archives[0]
    digest = hashlib.sha256(small(candidate, inputs.INPUT_LIMIT)).hexdigest()
    _successful(
        uv("pip", "install", "--python", str(python), "--no-deps", str(candidate)),
        context,
        sink,
    )
    return digest


def _successful(command: SafeCmd, context: ExecutionContext, sink: BoundedLog) -> None:
    """Require the actual bounded packaging command to succeed before continuing."""
    status = logged(command, context, sink, 300)
    require(status == 0, f"qualification preparation command failed: {status}")


def pin_controls(subject: Subject) -> list[dict]:
    """Require three specific real verifier refusals before a case can start.

    Returns
    -------
    list[dict]
        Wrong source, runtime and wheel outcomes, with no created case tree.

    Raises
    ------
    ValueError
        If a planted substitution is accepted.
    """
    require(not tuple(subject.stage.glob("case-*")), "cases exist before pin controls")
    rows = []
    for label, change, expected in (
        ("source", {"source": "0" * 40}, "wrong source pin"),
        ("runtime", {"runtime": "0" * 40}, "wrong runtime pin"),
        ("wheel", {"digest": "0" * 64}, "wheel digest mismatch"),
    ):
        try:
            dataclasses.replace(subject, **change).verify()
        except ValueError as error:
            require(expected in str(error), "unrelated subject refusal")
        else:
            message = "subject substitution was accepted: " + label
            raise ValueError(message)
        require(not tuple(subject.stage.glob("case-*")), "pin control created a case")
        rows.append({
            "control": "wrong-" + label,
            "specific_refusal": expected,
            "cases_started": 0,
        })
    return rows
