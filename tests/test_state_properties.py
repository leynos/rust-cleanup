"""Generated rejection of state documents with one invalid entry.

``test_state`` holds the round-trip property and the named envelope cases. Here
a valid document is loaded, then the same document with one entry spoilt: the
store must report it malformed and keep no mode, old or new.
"""

import json
import string
from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup import state
from rust_cleanup.pressure import FilesystemIdentity, Mode

type _Entries = list[tuple[tuple[str, int], object]]

# Written out here, so that what counts as a bad value does not move with the
# code under test. ``test_the_mode_names_are_the_persisted_ones`` pins them.
_MODE_NAMES = ["normal", "pressure", "critical"]
_IDENTITIES = st.tuples(
    st.text(alphabet="abcxyz019 -_", min_size=1, max_size=8).map(
        lambda name: f"/srv/{name}"
    ),
    st.integers(min_value=0, max_value=2**31),
)
# Strings that look like a mode but are not one, and every other JSON kind.
_NEAR_MODES = st.sampled_from(_MODE_NAMES).flatmap(
    lambda name: st.sampled_from([
        name.upper(),
        name.title(),
        f" {name}",
        f"{name}\n",
        name[:-1],
    ])
)
_BAD_VALUES = st.one_of(
    _NEAR_MODES,
    st.text(alphabet=string.printable, max_size=12).filter(
        lambda text: text not in _MODE_NAMES
    ),
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(allow_nan=False, allow_infinity=False),
    st.lists(st.sampled_from(_MODE_NAMES), max_size=2),
    st.dictionaries(st.just("mode"), st.sampled_from(_MODE_NAMES), max_size=1),
)


@st.composite
def _spoilt_documents(draw: st.DrawFn) -> tuple[_Entries, _Entries]:
    """Draw valid entries and insert one bad entry at any position.

    Returns
    -------
    tuple[_Entries, _Entries]
        The entries before and after the insertion.
    """
    identities = draw(st.lists(_IDENTITIES, min_size=2, max_size=6, unique=True))
    bad_identity = identities.pop()
    valid: _Entries = [
        (identity, draw(st.sampled_from(_MODE_NAMES))) for identity in identities
    ]
    broken = list(valid)
    position = draw(st.integers(0, len(valid)))
    broken.insert(position, (bad_identity, draw(_BAD_VALUES)))
    return valid, broken


def _write(path: Path, entries: _Entries) -> None:
    """Write a version 1 document holding the entries in the order given."""
    filesystems = {f"{mount}\x00{device}": value for (mount, device), value in entries}
    path.write_text(
        json.dumps({"version": 1, "filesystems": filesystems}), encoding="utf-8"
    )


@given(_spoilt_documents())
@settings(deadline=None)
def test_one_invalid_entry_rejects_the_whole_document(
    documents: tuple[_Entries, _Entries],
) -> None:
    """No mode survives, neither from a valid neighbour nor from before."""
    valid, broken = documents
    identities = [
        FilesystemIdentity(Path(mount), device) for (mount, device), _ in broken
    ]
    warnings: list[str] = []
    with TemporaryDirectory() as directory:
        store = state.StateStore(Path(directory) / "state.json")
        _write(store.path, valid)
        store.load(warnings.append)
        # Without this the final assertion could pass on keys never looked up.
        assert any(store.mode_for(identity) for identity in identities), (
            "the valid document supplied no mode"
        )
        _write(store.path, broken)
        result = store.load(warnings.append)

    assert result.value == "malformed", f"loaded {broken!r}"
    assert len(warnings) == 1, f"warned {len(warnings)} times"
    assert [store.mode_for(identity) for identity in identities] == [None] * len(
        identities
    ), f"a mode survived {broken!r}"


def test_the_mode_names_are_the_persisted_ones() -> None:
    """A mode added or renamed would change which documents are bad."""
    assert [mode.value for mode in Mode] == _MODE_NAMES, "the modes drifted"
