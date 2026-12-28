"""Qualify the effect observer against actual kernel syscall outcomes.

Launch audit_effect_probe.py in a bounded child because its permanent audit
hook cannot be removed. Require audit intent without confirmation on refusal,
a real positive unlink and independently released fixture guards.
"""

import errno
import json
import subprocess  # ruff: ignore[suspicious-subprocess-import] - owned bounded probe.
import sys
from pathlib import Path

import pytest

from rust_cleanup.artefact_vocabulary import GroupLayout


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_real_kernel_refusal_has_audit_intent_without_confirmed_removal(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """A genuine failed syscall differs from a Python failure before the syscall."""
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv.
        [
            sys.executable,
            str(Path(__file__).with_name("audit_effect_probe.py")),
            str(tmp_path / "case"),
            layout.value,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    seen = json.loads(done.stdout)
    assert seen["refusal"] is not None, "the kernel refusal was not observed"
    assert seen["refusal"]["errno"] == errno.EISDIR, "wrong kernel refusal"
    assert seen["refusal"]["audit_seconds"] is not None, (
        "the refusal lacked an audit event"
    )
    assert seen["refusal"]["confirmed"] == 0, "a failed syscall supplied confirmation"
    assert seen["refusal"]["still_directory"], "the refusal changed the directory"
    assert all(
        seen[name]
        for name in ("audit_without_effect", "positive_unlink", "guards_released")
    ), "both the kernel refusal and positive control must be witnessed"
    assert seen["members"] == 1, "only the positive control was confirmed"
    assert not seen["group_completed"], "two syscalls do not complete this group"
