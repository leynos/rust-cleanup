"""Failed descriptor preparation preserves the caller's inheritance state."""

import os
import typing as typ

import pytest

from rust_cleanup.lease_handoff import inherited_descriptors, strict_descriptors
from rust_cleanup.lease_registry import Lease

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("strict", [False, True])
def test_a_late_preparation_failure_restores_all_prior_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, strict: bool
) -> None:
    """Both inheritance modes unwind changes before returning a refusal."""
    lock = tmp_path / "fixture.lock"
    lock.touch()
    primary = os.open(lock, os.O_RDONLY)
    aliases = (os.dup(primary), os.open(lock, os.O_RDONLY))
    with Lease(primary, lock, extra_descriptors=aliases) as lease:
        os.set_inheritable(aliases[0], not os.get_inheritable(aliases[0]))
        before = {fd: os.get_inheritable(fd) for fd in lease.descriptors}
        setter = os.set_inheritable
        failed: list[int] = []

        def refuse_once(descriptor: int, inheritable: object) -> None:
            """Refuse the last descriptor after earlier rights were changed.

            Raises
            ------
            OSError
                On the first attempt to prepare the final descriptor.
            """
            if descriptor == aliases[1] and not failed:
                failed.append(descriptor)
                message = "fixture preparation failure"
                raise OSError(message)
            setter(descriptor, bool(inheritable))

        monkeypatch.setattr(os, "set_inheritable", refuse_once)
        assert (strict_descriptors if strict else inherited_descriptors)([
            lease
        ]) is None, "a failed handoff must refuse"
        assert failed, "the late failure was exercised"
        assert {fd: os.get_inheritable(fd) for fd in lease.descriptors} == before, (
            "failed preparation must restore caller flags"
        )
