"""``close_all`` is not split by an interrupt, and closes each number once."""

import collections
import contextlib
import fcntl
import os
import signal
import threading
import time
import typing as typ
from unittest import mock

from bounded_worker import run as run_worker
from cargo_witness_holding import lock_state
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup import lease_lock

if typ.TYPE_CHECKING:
    from multiprocessing.connection import Connection
    from pathlib import Path

    import pytest

_DESCRIPTORS = 800
# The least to try, the interrupts to see from the release, and the seconds allowed.
_TRIALS, _REACHED, _BOUND = 100, 5, 10.0


def _open_of(numbers: list[int]) -> int:
    """Count the numbers that are open, opening nothing to do it.

    Returns
    -------
    int
        How many.
    """
    found = 0
    for number in numbers:
        with contextlib.suppress(OSError):
            os.fstat(number)
            found += 1
    return found


def _from_the_release(error: BaseException) -> bool:
    """Ask whether an interrupt was raised in ``close_all``'s own frame.

    Returns
    -------
    bool
        Whether the innermost frame of its traceback is that one.
    """
    traceback = error.__traceback__
    assert traceback is not None, "raised from nowhere"
    while traceback.tb_next is not None:
        traceback = traceback.tb_next
    return traceback.tb_frame.f_code is lease_lock.close_all.__code__


def _trial() -> str:
    """Release many descriptors while a signal is sent, and say what was left.

    A signal sent while the last number is still open was pending with a close
    to make, and is handled at that call's return: it arrived during the release.

    Returns
    -------
    str
        ``reached`` when such a signal was raised by the release with all closed,
        ``whole`` when all closed or all stayed open otherwise, else what split.
    """
    descriptors = [os.dup(0) for _ in range(_DESCRIPTORS)]
    numbers, ready, stopped = list(descriptors), threading.Event(), threading.Event()
    main, during = threading.get_ident(), False
    release_observations: set[bool] = set()

    def shoot() -> None:
        """Send one interrupt once the first number has gone."""
        nonlocal during
        ready.set()
        while _open_of(numbers[:1]) and not stopped.is_set():
            pass
        if stopped.is_set():
            return
        signal.pthread_kill(main, signal.SIGINT)
        during = bool(_open_of(numbers[-1:]))

    sender = threading.Thread(target=shoot)
    try:
        sender.start()
        ready.wait()
        lease_lock.close_all(descriptors)
    except KeyboardInterrupt as error:
        release_observations.add(_from_the_release(error))
    finally:
        while True:
            try:
                stopped.set()
                sender.join()
                time.sleep(0.001)
                break
            except KeyboardInterrupt as error:
                release_observations.add(_from_the_release(error))
    return _trial_result(
        numbers, descriptors, during=during, surfaced=True in release_observations
    )


def _trial_result(
    numbers: list[int], descriptors: list[int], *, during: bool, surfaced: bool
) -> str:
    """Classify the release only after its sender and pending signal are finished.

    Returns
    -------
    str
        A whole, observed-during-release, or split descriptor outcome.
    """
    left, listed = _open_of(numbers), len(descriptors)
    if (left, listed) not in {(0, 0), (_DESCRIPTORS, _DESCRIPTORS)}:
        return f"split: {left} open, {listed} listed"
    lease_lock.close_all(descriptors)
    return "reached" if during and surfaced and not left else "whole"


def _run_trials() -> tuple[int, list[str]]:
    """Try until enough interrupts came from the release, or time is up.

    Returns
    -------
    tuple[int, list[str]]
        How many did, and every split.
    """
    signal.signal(signal.SIGINT, signal.default_int_handler)
    end, tried, seen = time.monotonic() + _BOUND, 0, collections.Counter[str]()
    while time.monotonic() < end:
        if tried >= _TRIALS and seen["reached"] >= _REACHED:
            break
        seen[_trial()] += 1
        tried += 1
    return seen["reached"], sorted(set(seen) - {"reached", "whole"})


def test_a_real_interrupt_never_splits_a_release() -> None:
    """In a child, so that no signal reaches the tests.

    Some interrupts must have been raised by the release itself, or nothing was
    shown.
    """
    reached, split = _bounded_trials(2 * _BOUND)

    assert not split, split
    assert reached, f"no interrupt was raised by the release in {_BOUND:.0f} s"


def test_a_negative_number_is_not_given_to_closerange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Some builds read ``closerange(-1, 0)`` as every descriptor."""
    number = os.open(tmp_path, os.O_RDONLY)
    closerange = mock.Mock()
    with monkeypatch.context() as patch:
        patch.setattr(os, "closerange", closerange)

        lease_lock.close_all([number, -1])

    os.close(number)
    assert closerange.call_args_list == [mock.call(number, number + 1)], (
        closerange.call_args_list
    )


def test_a_number_is_closed_once_with_its_file_opened_again_under_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second close would drop the new holder's lock."""
    lock = tmp_path / "lock"
    lock.touch()
    number = os.open(lock, os.O_RDWR)
    closerange = os.closerange
    calls: list[int] = []

    def reopened(low: int, high: int) -> None:
        """Close, then let another holder of the same file take the number."""
        closerange(low, high)
        calls.append(low)
        if len(calls) == 1:
            again = os.open(lock, os.O_RDWR)
            fcntl.flock(again, fcntl.LOCK_EX)
            if again != low:
                os.dup2(again, low)
                os.close(again)

    monkeypatch.setattr(os, "closerange", reopened)

    lease_lock.close_all([number])

    assert calls == [number], calls
    assert lock_state(lock) == "exclusive", "the new holder lost its lock"
    closerange(number, number + 1)


@given(numbers=st.lists(st.integers(-4, 4) | st.integers()))
@example(numbers=[])  # nothing to close
@example(numbers=[-1])  # every descriptor, where close_range(2) is used
@example(numbers=[0, 3, 3])  # a number listed twice
@example(numbers=[5, -1, 2])  # out of order, with a negative between
def test_every_number_from_zero_up_is_given_once_in_order(numbers: list[int]) -> None:
    """``closerange`` is a recorder, so no drawn number reaches the kernel."""
    listed = list(numbers)
    with mock.patch.object(os, "closerange") as closerange:
        lease_lock.close_all(listed)

    wanted = [mock.call(n, n + 1) for n in numbers if n >= 0]
    assert closerange.call_args_list == wanted, closerange.call_args_list
    assert not listed, "some are still listed"


def _report_trial(connection: Connection, *, early_interrupt: bool) -> None:
    """Run only owned descriptor trials in a child whose parent has a deadline."""
    if early_interrupt:
        actual = lease_lock.close_all
        calls = 0

        def interrupt_first(descriptors: list[int]) -> None:
            """Interrupt before the first close, then allow owned cleanup.

            Raises
            ------
            KeyboardInterrupt
                Only on the first call, before any descriptor closes.
            """
            nonlocal calls
            calls += 1
            if calls == 1:
                raise KeyboardInterrupt
            actual(descriptors)

        with mock.patch.object(lease_lock, "close_all", interrupt_first):
            result = (0, [_trial()])
    else:
        result = _run_trials()
    connection.send(result)
    connection.close()


def _bounded_trials(
    seconds: float, *, early_interrupt: bool = False
) -> tuple[int, list[str]]:
    """Return one child result after bounded exit, killing only that owned child.

    Returns
    -------
    tuple[int, list[str]]
        Trial evidence; a timed-out worker is a failure, never a passing result.
    """
    return typ.cast(
        "tuple[int, list[str]]",
        run_worker(
            _report_trial,
            seconds=seconds,
            keywords={"early_interrupt": early_interrupt},
        ),
    )


def test_an_interrupt_before_first_close_cannot_strand_the_sender() -> None:
    """The independent parent deadline catches a sender waiting on an unclosed FD."""
    reached, states = _bounded_trials(3, early_interrupt=True)
    assert reached == 0, "an early interrupt was claimed to arise in the release"
    assert states == ["whole"], "the early interruption split the descriptor release"
