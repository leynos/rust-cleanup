"""Failed descriptor preparation preserves the caller's inheritance state.

These rollback tests cover failed preparation before the complete custody
lifecycle tests exercise retention through verified scope emptiness.
"""

import os
import typing as typ

import pytest

from rust_cleanup.lease_handoff import (
    inherited_descriptors,
    prepare_inherited_descriptors,
    prepare_strict_descriptors,
)
from rust_cleanup.lease_registry import Lease

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("initial", [False, True])
def test_repeated_descriptor_keeps_the_selected_right_inheritable(
    tmp_path: Path, *, strict: bool, initial: bool
) -> None:
    """Repeating the same lease cannot close its sole selected right at exec.

    Production does not reach this today: every acquisition opens its own
    descriptor, so the launcher never offers one number twice.
    """
    lock = tmp_path / "fixture.lock"
    lock.touch()
    with Lease(os.open(lock, os.O_RDONLY), lock) as lease:
        os.set_inheritable(lease.descriptor, initial)
        selected = (prepare_strict_descriptors if strict else inherited_descriptors)([
            lease,
            lease,
        ])
        expected = (lease.descriptor,) if strict else (lease.descriptor,) * 2
        assert selected == expected, "retain the documented strict or legacy sequence"
        assert os.get_inheritable(lease.descriptor), (
            "the selected right must survive exec even when its number repeats"
        )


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
        assert (prepare_strict_descriptors if strict else inherited_descriptors)([
            lease
        ]) is None, "a failed handoff must refuse"
        assert failed, "the late failure was exercised"
        assert {fd: os.get_inheritable(fd) for fd in lease.descriptors} == before, (
            "failed preparation must restore caller flags"
        )


@pytest.mark.parametrize(
    "preparation",
    [
        prepare_inherited_descriptors,
        prepare_strict_descriptors,
        inherited_descriptors,
    ],
)
@pytest.mark.parametrize("keyword", ["strict", "policy"])
def test_preparation_policy_cannot_be_overridden(
    preparation: cabc.Callable[..., object],
    keyword: str,
) -> None:
    """Public preparation entry points reject caller-selected policy."""
    with pytest.raises(TypeError, match=keyword):
        preparation([], **{keyword: False})
