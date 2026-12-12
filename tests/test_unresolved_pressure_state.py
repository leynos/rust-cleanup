"""Contracts for what a sweep that ends in status 3 still does.

The users' guide says a sweep that deleted safe targets but did not reach its
recovery watermark still saves its selected modes, so the next sweep applies
hysteresis from them, whereas a filesystem whose usage could not be measured
keeps no new mode.
"""

import itertools
import typing as typ

from conftest import InactiveBuilds, build_run, make_target, synthetic_identity

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.pressure import Mode
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path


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
