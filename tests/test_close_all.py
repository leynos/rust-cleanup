"""``close_all`` is not split by an interrupt, and closes each number once."""

import concurrent.futures
import contextlib
import fcntl
import multiprocessing
import os
import signal
import threading
import time
import typing as typ

from cargo_witness_holding import lock_state

from rust_cleanup import lease_lock

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest

_TRIALS = 200
_DESCRIPTORS = 800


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


def _trial(delay: float) -> str:
    """Release many descriptors while a signal is sent, and say what was left.

    Returns
    -------
    str
        ``whole`` when all closed or all stayed listed and open, else what split.
    """
    descriptors = [os.dup(0) for _ in range(_DESCRIPTORS)]
    numbers, go = list(descriptors), threading.Event()
    main = threading.get_ident()

    def shoot() -> None:
        """Send one interrupt, a little into the release."""
        go.wait()
        time.sleep(delay)
        signal.pthread_kill(main, signal.SIGINT)

    sender = threading.Thread(target=shoot)
    try:
        sender.start()
        go.set()
        lease_lock.close_all(descriptors)
        sender.join()
        time.sleep(0.001)
    except KeyboardInterrupt:
        sender.join()
    left, listed = _open_of(numbers), len(descriptors)
    if (left, listed) in {(0, 0), (_DESCRIPTORS, _DESCRIPTORS)}:
        lease_lock.close_all(descriptors)
        return "whole"
    return f"split: {left} open, {listed} listed"


def _run_trials() -> list[str]:
    """Say what the trials left, in the process that runs them.

    Returns
    -------
    list[str]
        Each distinct answer.
    """
    signal.signal(signal.SIGINT, signal.default_int_handler)
    return sorted({_trial(i % 100 * 1.2e-5) for i in range(_TRIALS)})


def test_a_real_interrupt_never_splits_a_release() -> None:
    """In a child, so that no signal reaches the tests."""
    spawned = multiprocessing.get_context("spawn")
    with concurrent.futures.ProcessPoolExecutor(1, mp_context=spawned) as child:
        found = child.submit(_run_trials).result(timeout=60)

    assert found == ["whole"], found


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
