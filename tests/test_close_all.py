"""An interrupted ``close_all`` leaves alone a number that another file took."""

import os
import typing as typ

import pytest

from rust_cleanup import lease_lock

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("at", range(3))
def test_an_interrupt_after_a_close_spares_the_number_used_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, at: int
) -> None:
    """The kernel has freed the number; the retry must not close its new file."""
    names = [tmp_path / name for name in ("a", "b", "c", "stranger")]
    for name in names:
        name.write_bytes(b"x")
    descriptors = [os.open(name, os.O_RDONLY) for name in names[:3]]
    number, others = descriptors[at], [n for n in descriptors if n != descriptors[at]]
    source = os.open(names[3], os.O_RDONLY)
    close = os.close

    def interrupted(descriptor: int) -> None:
        """Close, then let another file take the number, and interrupt.

        Raises
        ------
        KeyboardInterrupt
            After the chosen close.
        """
        close(descriptor)
        if descriptor == number:
            monkeypatch.setattr(os, "close", close)
            os.dup2(source, number)
            raise KeyboardInterrupt

    monkeypatch.setattr(os, "close", interrupted)
    with pytest.raises(KeyboardInterrupt):
        lease_lock.close_all(descriptors)

    assert os.path.samestat(os.fstat(number), names[3].stat()), "a stranger's"
    assert not descriptors, "some are still listed"
    for other in others:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(other)
    close(number)
    close(source)
