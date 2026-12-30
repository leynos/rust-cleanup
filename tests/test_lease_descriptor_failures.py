"""Descriptor identity includes devices; refused rollback is an attempted repair."""

import os
import typing as typ

import pytest

from rust_cleanup import lease_handoff
from rust_cleanup.lease_handle import Lease

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_equal_inode_numbers_on_distinct_devices_remain_distinct_rights(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Injected device metadata qualifies selection, not a native mount witness."""
    one, two = tmp_path / "one.lock", tmp_path / "two.lock"
    one.touch()
    two.touch()
    with (
        Lease(os.open(one, os.O_RDONLY), one) as first,
        Lease(os.open(two, os.O_RDONLY), two) as second,
    ):
        actual = os.fstat
        devices = {first.descriptor: 100, second.descriptor: 200}

        def metadata(descriptor: int) -> os.stat_result:
            """Preserve actual file kind and substitute the bounded identity pair.

            Returns
            -------
            os.stat_result
                Equal inode numbers on two distinct synthetic devices.
            """
            result = actual(descriptor)
            if descriptor not in devices:
                return result
            fields = list(result)
            fields[1:3] = [42, devices[descriptor]]
            return os.stat_result(fields)

        monkeypatch.setattr(os, "fstat", metadata)
        assert (
            metadata(first.descriptor).st_ino == metadata(second.descriptor).st_ino
        ), "the intended collision was not prepared"
        assert (
            metadata(first.descriptor).st_dev != metadata(second.descriptor).st_dev
        ), "the intended device distinction was lost"
        assert lease_handoff.prepare_strict_descriptors([first, second]) == (
            first.descriptor,
            second.descriptor,
        ), "inode-only deduplication lost a distinct right"
        assert os.get_inheritable(first.descriptor), (
            "the first selected right is not inheritable"
        )
        assert os.get_inheritable(second.descriptor), (
            "the second selected right is not inheritable"
        )


@pytest.mark.parametrize("refused", [0, 1])
def test_rollback_attempts_every_flag_even_when_one_restore_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refused: int
) -> None:
    """No refused setter can justify a claim that every flag was restored."""
    one, two = tmp_path / "one.lock", tmp_path / "two.lock"
    one.touch()
    two.touch()
    with (
        Lease(os.open(one, os.O_RDONLY), one) as first,
        Lease(os.open(two, os.O_RDONLY), two) as second,
    ):
        rights = (first.descriptor, second.descriptor)
        enabled = True
        for descriptor in rights:
            os.set_inheritable(descriptor, enabled)
        setter = os.set_inheritable
        attempts: list[int] = []

        def restore(descriptor: int, value: object) -> None:
            """Refuse one restoration while allowing the other to act.

            Raises
            ------
            OSError
                The chosen kernel restoration is unavailable.
            """
            attempts.append(descriptor)
            if descriptor == rights[refused]:
                message = "owned rollback failure"
                raise OSError(message)
            setter(descriptor, bool(value))

        monkeypatch.setattr(os, "set_inheritable", restore)
        lease_handoff._restore_inheritance(dict.fromkeys(rights, False))
        assert attempts == list(rights), "one refused restoration hid another attempt"
        assert [os.get_inheritable(fd) for fd in rights] == [
            index == refused for index in range(2)
        ], "a refused flag cannot be claimed restored"
