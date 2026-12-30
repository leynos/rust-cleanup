"""Exercise pilot ownership and restart contracts without invoking an engine."""

import contextlib
import datetime as dt
import hashlib
import json
import typing as typ

import managed_podman_contract as contract
import managed_podman_journal as journal
import pytest
from hypothesis import given
from hypothesis import strategies as st

if typ.TYPE_CHECKING:
    from pathlib import Path

NOW = dt.datetime(2026, 12, 29, tzinfo=dt.UTC)
TOKEN = "a" * 32
OBJECT = "b" * 64


def _now() -> dt.datetime:
    """Supply the deterministic trusted test clock.

    Returns
    -------
    datetime
        A fixed UTC instant; advancing-clock histories inject their own source.
    """
    return NOW


def _another(value: dict) -> dict:
    """Derive a distinct valid attempt for admission controls.

    Returns
    -------
    dict
        A different token and matching name, with all other facts retained.
    """
    return dict(value, attempt="f" * 32, name="rc-pilot-" + "f" * 32)


@pytest.fixture
def task(tmp_path: Path) -> Path:
    """Create a private, leased journal rather than a live container fixture.

    Returns
    -------
    Path
        The same finite task reused by competing controller invocations.
    """
    root = tmp_path / "example.scratch/recovery/podman-pilot-controller"
    root.mkdir(parents=True, mode=0o700)
    (root / "scratch.toml").write_text(
        'schema_version = 1\nowner = "test"\nretention = "recovery"\n'
        'expires_at = "2026-12-31T00:00:00+00:00"\n',
        encoding="ascii",
    )
    return root


@pytest.fixture
def intent() -> dict:
    """Return literal test ownership facts, never admission to an actual engine.

    Returns
    -------
    dict
        A closed intent whose unrelated source and image identities differ.
    """
    return {
        "version": 1,
        "kind": "podman-pilot",
        "attempt": TOKEN,
        "name": "rc-pilot-" + TOKEN,
        "source": "c" * 40,
        "engine": "d" * 64,
        "image": "e" * 64,
    }


def test_controller_excludes_another_open_description(task: Path) -> None:
    """A real kernel flock refuses a second controller before any work."""
    with (
        journal.controller(task, _now),
        pytest.raises(ValueError, match="busy"),
        journal.controller(task, _now),
    ):
        pytest.fail("a second controller acquired the same journal")


@pytest.mark.parametrize("phase", ["intent", "created", "unknown-id"])
def test_controller_death_does_not_admit_a_new_attempt(
    task: Path, intent: dict, phase: str
) -> None:
    """Releasing the lock does not retire a possibly late original creation."""
    with journal.controller(task, _now) as owned:
        attempt = owned.begin(intent)
        if phase == "created":
            owned.created(attempt, OBJECT)
        if phase == "unknown-id":
            (task / attempt / "container.id").write_text("", encoding="ascii")
    with (
        journal.controller(task, _now) as owned,
        pytest.raises(ValueError, match="unresolved"),
    ):
        owned.begin(_another(intent))


def test_only_matched_retirement_allows_another_attempt(
    task: Path, intent: dict
) -> None:
    """Recovery records a known original object; it cannot invent quiescence."""
    with journal.controller(task, _now) as owned:
        attempt = owned.begin(intent)
        owned.created(attempt, OBJECT)
    with journal.controller(task, _now, recovery=True) as owned:
        with pytest.raises(ValueError, match="unresolved"):
            owned.begin(dict(intent, attempt="f" * 32, name="rc-pilot-" + "f" * 32))
        with pytest.raises(ValueError, match="retirement"):
            owned.retired(attempt, OBJECT, absent=True, quiescent=False)
        with pytest.raises(ValueError, match="identity"):
            owned.retired(attempt, "f" * 64, absent=True, quiescent=True)
        owned.retired(attempt, OBJECT, absent=True, quiescent=True)
    with journal.controller(task, _now) as owned:
        assert owned.pending() == (TOKEN,), "restart reused historical authority"
        owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
        assert not owned.pending(), "fresh retirement still blocks admission"
        assert owned.begin(_another(intent)) == "f" * 32, "fresh confirmation refused"


@pytest.mark.parametrize(
    "fault",
    [
        "expired",
        "link",
        "junk",
        "partial",
        "truncated-retirement",
        "invalid-retirement",
    ],
)
def test_unknown_journal_evidence_refuses_admission(
    task: Path, intent: dict, fault: str
) -> None:
    """Unknown and malformed state never become an empty successful inventory."""
    match fault:
        case "expired":
            manifest = task / "scratch.toml"
            manifest.write_text(
                manifest.read_text().replace("2026-12-31", "2026-12-28")
            )
        case "link":
            (task / "controller.lock").symlink_to(task / "scratch.toml")
        case "junk":
            (task / "unowned").write_text("preserve", encoding="ascii")
        case _:
            with journal.controller(task, _now) as owned:
                attempt = owned.begin(intent)
                if fault != "partial":
                    owned.created(attempt, OBJECT)
                    owned.retired(attempt, OBJECT, absent=True, quiescent=True)
            name = "intent.json" if fault == "partial" else "retired.json"
            (task / attempt / name).write_text(
                "{}" if fault == "invalid-retirement" else "{", encoding="ascii"
            )
    with (
        pytest.raises(ValueError, match=r"pilot|Expecting"),
        journal.controller(task, _now),
    ):
        pytest.fail("unknown journal state admitted a fixture")


@pytest.mark.parametrize("is_recovery", [False, True])
def test_controller_references_cannot_grant_new_authority(
    task: Path, intent: dict, *, is_recovery: bool
) -> None:
    """Released references and expired recovery contexts cannot begin a fixture."""
    if is_recovery:
        with journal.controller(task, _now) as initial:
            assert not initial.pending(), "unexpected initial history"
    clock = NOW + dt.timedelta(days=3) if is_recovery else NOW
    with contextlib.ExitStack() as stack:
        owned = stack.enter_context(
            journal.controller(task, lambda: clock, recovery=is_recovery)
        )
        if not is_recovery:
            stack.close()
        message = "recovery cannot admit" if is_recovery else "released"
        with pytest.raises(ValueError, match=message):
            owned.begin(intent)


@given(
    st.one_of(
        st.text(), st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)
    ).filter(lambda value: value != OBJECT)
)
def test_foreign_object_identity_never_matches(value: str) -> None:
    """Only the exact full original ID can authorize this owned object."""
    with pytest.raises(ValueError, match="pilot object identity"):
        contract.object_id(value, OBJECT)


@pytest.mark.parametrize("field", ["attempt", "name", "source", "engine", "image"])
def test_malformed_intent_cannot_name_a_fixture(intent: dict, field: str) -> None:
    """Traversal and incomplete identities fail before journal publication."""
    intent[field] = "../outside"
    with pytest.raises(ValueError, match="pilot"):
        contract.intent(intent)


def test_changed_intent_never_reuses_a_creation_record(
    task: Path, intent: dict
) -> None:
    """Source substitution invalidates a recorded original container identity."""
    with journal.controller(task, _now) as owned:
        attempt = owned.begin(intent)
        owned.created(attempt, OBJECT)
        path = task / attempt / "intent.json"
        value = json.loads(path.read_text())
        path.write_text(json.dumps(dict(value, source="f" * 40)))
        with pytest.raises(ValueError, match="identity"):
            owned.retired(attempt, OBJECT, absent=True, quiescent=True)


def test_unknown_attempt_members_are_bounded_and_preserved(
    task: Path, intent: dict
) -> None:
    """Extra evidence blocks a stage; the journal never removes unknown files."""
    with journal.controller(task, _now) as owned:
        attempt = owned.begin(intent)
        unknown = task / attempt / "unowned"
        unknown.write_text("preserve", encoding="ascii")
        with pytest.raises(ValueError, match="unknown pilot attempt entry"):
            owned.created(attempt, OBJECT)
        assert unknown.read_text() == "preserve", "unknown evidence was changed"


@pytest.mark.parametrize(("seconds", "admitted"), [(1800, True), (1799, False)])
def test_new_work_requires_the_complete_lease_margin(
    task: Path, *, seconds: int, admitted: bool
) -> None:
    """Exactly thirty minutes admits; one second less refuses before work."""
    manifest = task / "scratch.toml"
    manifest.write_text(
        manifest.read_text().replace(
            "2026-12-31T00:00:00+00:00",
            (NOW + dt.timedelta(seconds=seconds)).isoformat(),
        )
    )
    if admitted:
        with journal.controller(task, _now) as owned:
            assert not owned.pending(), "fresh journal unexpectedly has an attempt"
    else:
        with pytest.raises(ValueError, match="expired"), journal.controller(task, _now):
            pytest.fail("insufficient lease margin admitted work")


def test_expiry_does_not_abandon_a_known_owned_retirement(
    task: Path, intent: dict
) -> None:
    """An expired task still records recovery; expiry never authorizes new work."""
    with journal.controller(task, _now) as owned:
        attempt = owned.begin(intent)
        owned.created(attempt, OBJECT)
    with journal.controller(
        task, lambda: NOW + dt.timedelta(days=3), recovery=True
    ) as owned:
        owned.retired(attempt, OBJECT, absent=True, quiescent=True)
        assert not owned.pending(), "expired evidence prevented owned recovery"


def test_replaced_lock_name_revokes_the_original_controller(
    task: Path, intent: dict
) -> None:
    """A fresh lock name cannot make a held original descriptor authorize work."""
    with journal.controller(task, _now) as owned:
        lock = task / "controller.lock"
        lock.rename(task.parent / "retained.lock")
        lock.touch(mode=0o600)
        with pytest.raises(ValueError, match="lock identity"):
            owned.begin(intent)


@pytest.mark.parametrize(("count", "admitted"), [(63, True), (64, False)])
def test_full_history_refuses_before_creating_an_unrecoverable_attempt(
    task: Path, intent: dict, *, count: int, admitted: bool
) -> None:
    """Literal retired histories leave at most sixty-four bounded attempt slots."""
    for number in range(count):
        token = f"{number:032x}"
        directory = task / token
        directory.mkdir(mode=0o700)
        data = json.dumps(
            dict(intent, attempt=token, name="rc-pilot-" + token)
        ).encode()
        (directory / "intent.json").write_bytes(data)
        created = {
            "attempt": token,
            "id": f"{number + 1:064x}",
            "intent": hashlib.sha256(data).hexdigest(),
        }
        (directory / "created.json").write_text(json.dumps(created))
        (directory / "retired.json").write_text(
            json.dumps(created | {"absent": True, "quiescent": True})
        )
    with journal.controller(task, _now) as owned:
        for number in range(count):
            owned.retired(
                f"{number:032x}", f"{number + 1:064x}", absent=True, quiescent=True
            )
        if admitted:
            assert owned.begin(intent) == TOKEN, "the final available slot was refused"
        else:
            with pytest.raises(ValueError, match="capacity"):
                owned.begin(intent)
            assert not (task / TOKEN).exists(), "over-capacity intent was created"
