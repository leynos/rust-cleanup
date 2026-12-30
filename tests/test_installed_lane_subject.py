"""Check installed subject identity across source export and wheel preparation.

These cases exercise installed_lane_subject pins and retained archive facts,
with controlled installation boundaries. installed_wheel owns the underlying
archive contracts; actual installed rebuilds remain a separate hosted lane.
"""

import dataclasses
import hashlib
import os
import re
import typing as typ
from unittest import mock

import installed_lane_subject as subject
import installed_support as support
import installed_wheel as wheel
import pytest
from installed_stubs import private_stage
from test_installed_contracts import artefact as artefact

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def candidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> subject.Subject:
    """Reuse private stage fixtures and stub only the existing installed verifier.

    Returns
    -------
    Subject
        Non-executable synthetic input; no wheel or native acceptance is claimed.
    """
    stage = private_stage(tmp_path, monkeypatch)
    exported = stage / "source"
    exported.mkdir(mode=0o700)
    (exported / "pyproject.toml").write_bytes(b"data")
    inputs = {
        "pyproject.toml": {"size": 4, "sha256": hashlib.sha256(b"data").hexdigest()}
    }
    monkeypatch.setattr(wheel.Wheel, "verify", lambda _: ("c" * 40, "interpreter"))
    monkeypatch.setattr(
        wheel.Wheel, "probe", lambda _: {"module": "synthetic installed probe"}
    )
    return subject.Subject(
        stage, "b" * 40, "c" * 40, "d" * 64, support._stage(stage), inputs
    )


def test_subject_verification_keeps_actual_and_expected_runtime_bound(
    candidate: subject.Subject,
) -> None:
    """The explicit expected runtime is checked in addition to existing pins."""
    result = candidate.verify()
    assert result["runtime"] == result["wheel_pins"][0] == "c" * 40, (
        "The explicit expected runtime is checked in addition to existing pins"
    )
    assert result["source"] == "b" * 40, (
        "The explicit expected runtime is checked in addition to existing pins"
    )


def test_wrong_runtime_refuses_before_the_installed_probe(
    candidate: subject.Subject, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A matching source verifier cannot rescue a contradictory runtime claim."""
    called = []
    monkeypatch.setattr(wheel.Wheel, "probe", lambda _: called.append("unwanted"))
    with pytest.raises(ValueError, match="wrong runtime pin"):
        dataclasses.replace(candidate, runtime="0" * 40).verify()
    assert not called, "a wrong runtime reached the installed command"


def test_changed_exported_input_is_refused_even_with_a_matching_verifier(
    candidate: subject.Subject,
) -> None:
    """Build-input substitution is independent of the installed runtime check."""
    (candidate.stage / "source/pyproject.toml").write_bytes(b"edit")
    with pytest.raises(ValueError, match="changed committed input"):
        candidate.verify()


@pytest.mark.parametrize("linked", [False, True])
def test_replaced_stage_is_preserved_and_never_admitted(
    candidate: subject.Subject, *, linked: bool
) -> None:
    """The original stage pin cannot authorize another directory or a link."""
    original = candidate.stage.with_name("original-owned-stage")
    candidate.stage.rename(original)
    if linked:
        candidate.stage.symlink_to(original, target_is_directory=True)
    else:
        candidate.stage.mkdir(mode=0o700)
    with pytest.raises(
        ValueError,
        match=re.escape(str(candidate.stage))
        if linked
        else "replaced qualification stage",
    ):
        candidate.verify()
    assert (original / "source/pyproject.toml").read_bytes() == b"data", (
        "The original stage pin cannot authorize another directory or a link"
    )


def test_pin_controls_reject_a_verifier_that_silently_accepts_substitution(
    candidate: subject.Subject,
) -> None:
    """A no-op verifier cannot report three successful negative controls."""
    with pytest.raises(ValueError, match="subject substitution was accepted: source"):
        subject.pin_controls(candidate)
    assert not tuple(candidate.stage.glob("case-*")), (
        "A no-op verifier cannot report three successful negative controls"
    )


def test_child_candidate_environment_replaces_every_inherited_subject(
    candidate: subject.Subject,
) -> None:
    """The declared stage, source and wheel remain one subject at the fixture port."""
    base = {
        "RUST_CLEANUP_INSTALLED_STAGE": "foreign",
        "RUST_CLEANUP_INSTALLED_SOURCE": "foreign",
        "RUST_CLEANUP_INSTALLED_RUNTIME": "f" * 40,
        "RUST_CLEANUP_INSTALLED_SHA256": "foreign",
        "LANG": "C.UTF-8",
    }
    original = base.copy()
    result = candidate.environment(base)
    assert base == original, "mutated parent"
    assert result["RUST_CLEANUP_INSTALLED_RUNTIME"] == candidate.runtime, result
    assert result["RUST_CLEANUP_INSTALLED_STAGE"] == str(candidate.stage), (
        "The declared stage, source and wheel remain one subject at the fixture port"
    )
    assert result["RUST_CLEANUP_INSTALLED_SOURCE"] == candidate.source, (
        "The declared stage, source and wheel remain one subject at the fixture port"
    )
    assert result["RUST_CLEANUP_INSTALLED_SHA256"] == candidate.digest, (
        "The declared stage, source and wheel remain one subject at the fixture port"
    )
    assert base["RUST_CLEANUP_INSTALLED_STAGE"] == "foreign", (
        "The declared stage, source and wheel remain one subject at the fixture port"
    )


def test_wheel_receives_all_subject_pins(candidate: subject.Subject) -> None:
    """The archive verifier receives the independent runtime as well as the wheel."""
    selected = candidate.artefact()
    assert selected.source == candidate.source, selected
    assert selected.stage == candidate.stage, selected
    assert selected.wheel_sha256 == candidate.digest, selected
    assert selected.runtime == candidate.runtime, selected


def test_child_rejects_foreign_tree_before_probe(artefact: wheel.Wheel) -> None:
    """The actual fixture refuses a well-formed wrong pin before running anything."""
    wrong = subject.Subject(
        artefact.stage,
        artefact.source,
        "e" * 40,
        artefact.wheel_sha256,
        support._stage(artefact.stage),
        {},
    )
    with (
        mock.patch.dict(os.environ, wrong.environment({}), clear=True),
        mock.patch.object(wheel.Wheel, "probe") as probe,
        pytest.raises(ValueError, match="wrong runtime pin"),
    ):
        support.require_candidate()
    probe.assert_not_called()
