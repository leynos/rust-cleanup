"""Contracts for what a sweep that ends in status 3 still does.

The users' guide says a sweep that deleted safe targets but did not reach its
recovery watermark still saves its selected modes, so the next sweep applies
hysteresis from them, whereas a filesystem whose usage could not be measured
keeps no new mode. The two example tests pin one case of each; the property
test at the end checks the rule across the whole critical range.
"""

import itertools
import os
import tempfile
import typing as typ
from pathlib import Path

from conftest import InactiveBuilds, build_run, make_target, synthetic_identity
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.pressure import Mode
from rust_cleanup.state import StateStore


def _reload_mode(state_path: Path, tmp_path: Path) -> Mode | None:
    """Read the saved mode for the synthetic filesystem through a fresh store.

    Returns
    -------
    Mode | None
        The persisted mode, or ``None`` when none was saved.
    """
    reloaded = StateStore(state_path)
    reloaded.load(lambda _message: None)
    return reloaded.mode_for(synthetic_identity(tmp_path))


def test_a_sweep_that_deletes_but_stays_critical_is_unresolved_and_saves_state(
    tmp_path: Path,
) -> None:
    """Reclaiming a target without reaching the watermark still persists the mode."""
    target = make_target(tmp_path, "stale", 1)
    state_path = tmp_path / "state.json"
    outcome = cleanup_scan_roots(
        (tmp_path,),
        build_run(
            state_store=StateStore(state_path),
            active_build_detector=InactiveBuilds(),
            usage_getter=lambda _path: 96.0,
            identity_getter=lambda _path: synthetic_identity(tmp_path),
            now=10000,
        ),
    )

    assert not target.exists(), "the safe target was not reclaimed"
    assert outcome.deleted == 1, "the reclaimed target was not counted"
    assert outcome.unresolved_pressure, "usage stayed critical but recovery was claimed"
    assert _reload_mode(state_path, tmp_path) is Mode.CRITICAL, (
        "an unresolved sweep did not save its selected mode"
    )


def test_an_unmeasurable_usage_after_deletion_is_unresolved_and_saves_no_mode(
    tmp_path: Path,
) -> None:
    """A failed reread leaves recovery unresolved and the mode unsaved."""
    target = make_target(tmp_path, "stale", 1)
    state_path = tmp_path / "state.json"
    readings = itertools.chain((96.0,), itertools.repeat(None))

    def usage(_path: Path) -> float:
        """Report critical usage once, then fail every later reading.

        Returns
        -------
        float
            The first, critical reading.

        Raises
        ------
        OSError
            On every reading after the first.
        """
        reading = next(readings)
        if reading is None:
            message = "usage unavailable"
            raise OSError(message)
        return reading

    outcome = cleanup_scan_roots(
        (tmp_path,),
        build_run(
            state_store=StateStore(state_path),
            active_build_detector=InactiveBuilds(),
            usage_getter=usage,
            identity_getter=lambda _path: synthetic_identity(tmp_path),
            now=10000,
        ),
    )

    assert not target.exists(), "the safe target was not reclaimed"
    assert outcome.unresolved_pressure, "an unmeasured filesystem counted as recovered"
    assert _reload_mode(state_path, tmp_path) is None, (
        "a filesystem whose usage failed had its mode saved"
    )


_CRITICAL_START = st.floats(
    min_value=DEFAULT_CONFIG.critical.enter_percent,
    max_value=100.0,
    allow_nan=False,
)
# A reread is a measured percentage or a failure to measure. The first arm
# keeps usage above the recovery watermark, so cases that delete several
# targets before the outcome is decided stay common among the generated ones.
_REREAD = st.one_of(
    st.floats(
        min_value=DEFAULT_CONFIG.critical.exit_percent, max_value=100.0, allow_nan=False
    ),
    st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    st.none(),
)
_MAX_TARGETS = 4


class _Expected(typ.NamedTuple):
    """What a sweep over scripted rereads must report and persist."""

    deleted: int
    is_unresolved: bool
    saved_mode: Mode | None


def _expected(rereads: list[float | None], count: int) -> _Expected:
    """Replay the sweep's stated rule over the scripted rereads.

    The oracle is the users' guide, not the implementation: a target is
    reclaimed and usage is reread; a failed reread stops the sweep with no
    mode saved, a reading below the exit watermark ends it recovered, and a
    sweep that runs out of targets while still critical is unresolved yet
    saves the critical mode it selected.

    Returns
    -------
    _Expected
        The deletion count, whether recovery is unresolved, and the mode saved.
    """
    watermark = DEFAULT_CONFIG.critical.exit_percent
    for deleted, reading in enumerate(rereads[:count], start=1):
        if reading is None:
            return _Expected(deleted, is_unresolved=True, saved_mode=None)
        if reading < watermark:
            return _Expected(deleted, is_unresolved=False, saved_mode=Mode.CRITICAL)
    return _Expected(count, is_unresolved=True, saved_mode=Mode.CRITICAL)


@given(
    start=_CRITICAL_START,
    sizes=st.lists(st.integers(min_value=0, max_value=2048), min_size=1, max_size=4),
    rereads=st.lists(_REREAD, min_size=_MAX_TARGETS, max_size=_MAX_TARGETS),
)
@settings(max_examples=60, deadline=None)
def test_a_sweep_saves_its_mode_unless_a_reread_fails(
    start: float, sizes: list[int], rereads: list[float | None]
) -> None:
    """Only an unmeasurable reread withholds the mode, whatever the targets are.

    The sweep starts critical, reclaims targets of any count and size, and sees
    any sequence of rereads. Recovery, partial recovery and a failed reread all
    follow one rule: the selected critical mode is saved, except when a reread
    fails, in which case no mode is saved.
    """
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        targets = [make_target(root, f"stale{n}", 1) for n in range(len(sizes))]
        for target, size in zip(targets, sizes, strict=True):
            payload = target / "payload.bin"
            payload.write_bytes(bytes(size))
            # Age the payload too, so the target stays stale and eligible.
            os.utime(payload, (1, 1))
        script = iter([start, *rereads])

        def usage(_path: Path) -> float:
            """Replay the scripted reading, raising where the script has none.

            Returns
            -------
            float
                The next scripted percentage.

            Raises
            ------
            OSError
                When the next scripted reading is a failure.
            """
            reading = next(script)
            if reading is None:
                message = "usage unavailable"
                raise OSError(message)
            return reading

        state_path = root / "state.json"
        outcome = cleanup_scan_roots(
            (root,),
            build_run(
                state_store=StateStore(state_path),
                active_build_detector=InactiveBuilds(),
                usage_getter=usage,
                identity_getter=lambda _path: synthetic_identity(root),
                now=10000,
            ),
        )

        expected = _expected(rereads, len(sizes))
        assert outcome.deleted == expected.deleted, "wrong number of targets reclaimed"
        assert outcome.unresolved_pressure is expected.is_unresolved, (
            "the recovery verdict disagrees with the readings"
        )
        assert _reload_mode(state_path, root) is expected.saved_mode, (
            "the saved mode must follow the reread outcome alone"
        )
