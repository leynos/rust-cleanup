"""Test the metadata boundary without starting workers, engines or services."""

import contextlib
import hashlib
import os
import typing as typ
from unittest import mock

import managed_podman_journal as journal
import managed_podman_phases as phases
import pytest
from hypothesis import given
from hypothesis import strategies as st
from test_managed_podman import OBJECT, TOKEN, _now
from test_managed_podman import intent as intent
from test_managed_podman import task as task

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

ORDER = ("inputs", "base", "derived", "created", "lifecycle")


@given(st.integers(0, 5), st.sampled_from(ORDER))
def test_exact_prefix(length: int, requested: str) -> None:
    """Reject every wrong dispatch, even though all earlier records are valid."""
    if length < len(ORDER) and ORDER[length] == requested:
        phases.require_next(ORDER[:length], requested)
    else:
        with pytest.raises(ValueError, match="phase"):
            phases.require_next(ORDER[:length], requested)


@pytest.mark.parametrize("length", range(6))
def test_disk_prefix(task: Path, intent: dict, length: int) -> None:
    """A current journal and live unconsumed operation are both necessary."""
    with _chain(task, intent) as (held, chain, _root):
        calls = mock.Mock(return_value=OBJECT)
        for name in ORDER[:length]:
            chain.advance(name, calls)
        assert calls.call_count == length, "missing operation"
        for wrong in ORDER[:length] + ORDER[length + 1 :]:
            with pytest.raises(ValueError, match="phase"):
                chain.advance(wrong, calls)
        assert calls.call_count == length, "unexpected dispatch"
        if length == 5:
            chain.verify(held)
            assert held.pending() == (TOKEN,), "receipt inferred retirement"
        else:
            with pytest.raises(ValueError, match="incomplete"):
                chain.verify(held)


@pytest.mark.parametrize("phase", ORDER)
def test_failed_operation_has_no_retry(task: Path, intent: dict, phase: str) -> None:
    """Durable-looking bytes after a failed sync cannot grant another dispatch."""
    with _chain(task, intent) as (held, chain, _root):
        action = mock.Mock(return_value=OBJECT)
        for name in ORDER[: ORDER.index(phase)]:
            chain.advance(name, action)
        with (
            mock.patch.object(os, "fsync", side_effect=OSError("sync")),
            pytest.raises(OSError, match="sync"),
        ):
            chain.advance(phase, action)
        with pytest.raises(ValueError, match="spent"):
            chain.advance(phase, action)
        assert action.call_count == ORDER.index(phase) + 1, "retried"
        assert held.pending() == (TOKEN,), "lost responsibility"


@pytest.mark.parametrize("fault", ["extra", "changed", "id", "retired", "intent"])
def test_changed_evidence_blocks_dispatch(task: Path, intent: dict, fault: str) -> None:
    """No operation can use a prefix contradicted by the live files."""
    with _chain(task, intent) as (_held, chain, root):
        chain.advance("inputs", lambda: OBJECT)
        paths = {
            "extra": root / "derived.json",
            "changed": root / "inputs.json",
            "id": task / TOKEN / "container.id",
            "retired": task / TOKEN / "retired.json",
            "intent": task / TOKEN / "intent.json",
        }
        paths[fault].write_text("{}")
        action = mock.Mock(return_value=OBJECT)
        with pytest.raises(ValueError, match=r"receipt|creation|retirement|intent"):
            chain.advance("base", action)
        action.assert_not_called()


def test_failed_created_receipt_keeps_journal_pending(task: Path, intent: dict) -> None:
    """The real creation record precedes its external receipt and cannot be replayed."""
    with _chain(task, intent) as (held, chain, _root):
        action = mock.Mock(return_value=OBJECT)
        for name in ORDER[:3]:
            chain.advance(name, action)
        with (
            mock.patch.object(phases, "record", side_effect=OSError("receipt")),
            pytest.raises(OSError, match="receipt"),
        ):
            chain.advance("created", action)
        assert (task / TOKEN / "created.json").is_file(), "journal missing"
        assert held.pending() == (TOKEN,), "lost pending creation"
        with pytest.raises(ValueError, match="spent"):
            chain.advance("lifecycle", action)
        assert action.call_count == 4, "started uncertain fixture"


@contextlib.contextmanager
def _chain(
    task: Path, intent: dict
) -> cabc.Generator[tuple[journal._Journal, phases.Chain, Path]]:
    """Keep the real controller lock through every tested transition.

    Yields
    ------
    tuple
        The held controller, live chain and empty external receipt directory.
    """
    root = task.parent / "chain"
    root.mkdir(mode=0o700)
    with journal.controller(task, _now) as held:
        chain = phases.Chain(held, root, intent)
        yield held, chain, root


@pytest.mark.parametrize("name", ORDER[1:])
def test_rewritten_previous_hash_prevents_verification(
    task: Path, intent: dict, name: str
) -> None:
    """Even an otherwise valid full history loses its binding on a changed edge."""
    with _chain(task, intent) as (held, chain, root):
        for phase in ORDER:
            chain.advance(phase, lambda: OBJECT)
        chain.verify(held)
        path = root / f"{name}.json"
        value, _ = journal._read(path)
        assert value["previous"] != OBJECT, "replacement is a no-op"
        value["previous"] = OBJECT
        path.unlink()
        phases.record(path, value, should_sync=True)
        with pytest.raises(ValueError, match="changed pilot receipt"):
            chain.verify(held)
        assert held.pending() == (TOKEN,), "incorrect retirement"


@pytest.mark.parametrize(
    ("name", "result"),
    [
        ("created", OBJECT),
        ("created", phases.Creation(OBJECT, "")),
        ("created", phases.Creation("", "a" * 64)),
        ("created", phases.Creation("a" * 64, OBJECT)),
        ("created", phases.Creation(OBJECT, "b" * 64)),
        ("inputs", phases.Creation(OBJECT, "a" * 64)),
    ],
)
def test_creation_requires_the_observed_pair(
    task: Path, intent: dict, name: str, result: str | phases.Creation
) -> None:
    """A second well-formed packet or a swapped pair cannot stand in."""
    with _chain(task, intent) as (held, chain, root):
        chain._supervised = True
        chain.current_worker = mock.Mock(creation=phases.Creation(OBJECT, "a" * 64))
        with pytest.raises(ValueError, match=r"creation report|observation digest"):
            chain._result(name, result)
        assert held.pending() == (chain.attempt,), "lost pending attempt"
        assert not list(root.iterdir()), "unexpected publication"


def check_creation(
    chain: phases.Chain, tmp_path: Path, packet: tuple[bytes, bytes], container: str
) -> None:
    """Check live packet provenance and vary only the release identifier."""
    data, turn = packet
    created, previous = phases.journal._read(chain.root / "created.json")
    journal, _ = phases.journal._read(chain.held.root / chain.attempt / "created.json")
    lifecycle, _ = phases.journal._read(chain.root / "lifecycle.json")
    assert journal["id"] == created["result"] == container, "wrong ID"
    assert created["report"] == hashlib.sha256(data + turn).hexdigest(), "wrong packet"
    assert previous == lifecycle["previous"], "wrong creation predecessor"
    changed = hashlib.sha256(data + bytes([turn[0] ^ 1]) + turn[1:]).hexdigest()
    assert changed != created["report"], "release ignored"
    path = tmp_path / "other.json"
    phases.record(path, created | {"report": changed})
    _, alternate = phases.journal._read(path)
    assert alternate != lifecycle["previous"], "release absent from history"
