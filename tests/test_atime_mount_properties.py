"""Properties of the mount classifier over generated tables (design §11.7)."""

import os
import string

from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from mount_support import escape

from rust_cleanup.artefact_vocabulary import AtimeClass
from rust_cleanup.atime_mounts import classify_sources
from rust_cleanup.mount_table import parse_mount_entries

_ODD = st.binary(min_size=1, max_size=12).filter(lambda name: b"\0" not in name)
_COALESCED = (AtimeClass.COALESCED, None)
_DISABLED = (AtimeClass.DISABLED, "atime-disabled")
_STRICT = (AtimeClass.STRICT, None)
# Per-mount options, super options, the flags that match them, and the class.
_ROWS = (
    (b"rw", b"rw", 0, _STRICT),
    (b"rw,relatime", b"rw", os.ST_RELATIME, _COALESCED),
    (b"rw,noatime", b"rw", os.ST_NOATIME, _DISABLED),
    (b"ro,relatime", b"rw", os.ST_RDONLY | os.ST_RELATIME, _DISABLED),
    (b"rw,relatime", b"ro", os.ST_RDONLY | os.ST_RELATIME, _DISABLED),
    (b"ro", b"ro", os.ST_RDONLY, _DISABLED),
)


def _line(
    point: bytes,
    options: bytes = b"rw,relatime",
    trailing: tuple[bytes, bytes] = (b"ext4", b"rw"),
    number: bytes = b"36",
) -> bytes:
    """Write one entry.

    Returns
    -------
    bytes
        The line, with its newline.
    """
    kind, super_options = trailing
    fields = (number, b"1 8:1 /", point, options, b"-", kind, b"/dev/sda1")
    return b" ".join((*fields, super_options)) + b"\n"


@settings(derandomize=True)
@given(names=st.lists(_ODD, min_size=1, max_size=4), other=_ODD)
def test_no_mount_path_changes_the_class(names: list[bytes], other: bytes) -> None:
    """Whatever the kernel writes for either path, escaped."""
    point, beside = (escape(b"/" + b"/".join(part)) for part in (names, [other]))
    table = _line(point) + _line(beside, number=b"37")

    assert classify_sources(36, table, os.ST_RELATIME) == _COALESCED, table


# Lines that are nearly right: any field may be another one, or nothing.
_FIELD = st.sampled_from([b"", b"36", b"-", b"/srv", b"rw", b"ro", b"ext4", b" "])
_NEARLY = st.builds(
    lambda line, at, field: b" ".join(
        field if index == at else part for index, part in enumerate(line.split(b" "))
    ),
    st.sampled_from([_line(b"/srv", *row[:1]) for row in _ROWS]),
    st.integers(0, 11),
    _FIELD,
)


def test_arbitrary_and_nearly_right_tables_are_classed_and_never_raise() -> None:
    """Each row's own line is tried by name, so every class is tried."""
    reached: set[AtimeClass] = set()

    @settings(derandomize=True, max_examples=300)
    @given(
        table=st.binary(max_size=200) | _NEARLY,
        flags=st.sampled_from([row[2] for row in _ROWS]),
    )
    def arbitrary_tables_never_raise(table: bytes, flags: int) -> None:
        """Class whatever this is."""
        found = classify_sources(36, table, flags).atime_class
        event(found.value)
        reached.add(found)

    # A random change can miss a class in every draw, which fails the run.
    for options, _, flags, _ in _ROWS:
        named = example(table=_line(b"/srv", options), flags=flags)
        arbitrary_tables_never_raise = named(arbitrary_tables_never_raise)

    arbitrary_tables_never_raise()

    assert reached == set(AtimeClass), f"reached only {reached}"


@settings(derandomize=True)
@given(
    row=st.sampled_from(_ROWS),
    reported=st.sampled_from(_ROWS),
    kind=st.sampled_from([b"ext4", b"xfs", b"btrfs", b"overlay"]),
)
def test_the_class_is_the_one_the_table_of_cases_gives(
    row: tuple, reported: tuple, kind: bytes
) -> None:
    """Both sources must give one row's class; an overlay gives none."""
    options, super_options, _, expected = row
    _, _, flags, said = reported
    if kind == b"overlay":
        expected = (AtimeClass.UNAVAILABLE, "atime-overlay")
    elif said != expected:
        expected = (AtimeClass.UNAVAILABLE, "atime-sources-disagree")
    table = _line(b"/srv", options, (kind, super_options))

    assert classify_sources(36, table, flags) == expected, (table, flags)


@settings(derandomize=True)
@given(row=st.sampled_from(_ROWS), data=st.data())
def test_a_nul_anywhere_makes_a_table_unusable(row: tuple, data: st.DataObject) -> None:
    """The kernel writes none, so a table holding one is not its table."""
    options, super_options, flags, _ = row
    table = _line(b"/srv", options, (b"ext4", super_options + b",errors=x"))
    at = data.draw(st.integers(0, len(table)))
    whole = classify_sources(36, table, flags).atime_class
    assert whole is not AtimeClass.UNAVAILABLE, "unusable before the NUL"
    table = table[:at] + b"\0" + table[at:]

    found = classify_sources(36, table, flags).atime_class

    assert found is AtimeClass.UNAVAILABLE, table


def _damaged(table: bytes, damage: str, data: st.DataObject) -> bytes:
    """Damage a good two-line table in one way the parser must refuse.

    Returns
    -------
    bytes
        The table, no longer one the kernel could have written.
    """
    match damage:
        case "nul":
            at = data.draw(st.integers(0, len(table)))
            return table[:at] + b"\0" + table[at:]
        case "cut":
            last = len(table.splitlines(keepends=True)[-1])
            return table[: -data.draw(st.integers(1, last - 1))]
        case "escape":
            bad = data.draw(st.sampled_from([b"\\", b"\\q", b"\\01", b"\\9"]))
            return table.replace(b"/beside", b"/beside" + bad)
        case _:
            longer = data.draw(st.text(string.digits, min_size=21, max_size=40))
            return table.replace(b"37 1 ", longer.encode() + b" 1 ")


@settings(derandomize=True)
@given(
    row=st.sampled_from(_ROWS),
    damage=st.sampled_from(["nul", "cut", "escape", "long-id"]),
    data=st.data(),
)
def test_a_table_damaged_in_a_known_way_is_unavailable(
    row: tuple, damage: str, data: st.DataObject
) -> None:
    """The wanted line may be whole: damage anywhere refuses the whole table."""
    options, super_options, flags, expected = row
    table = _line(b"/srv", options, (b"ext4", super_options)) + _line(
        b"/beside", number=b"37"
    )
    assert classify_sources(36, table, flags) == expected, "the undamaged table"

    found = classify_sources(36, _damaged(table, damage, data), flags)

    assert found == (AtimeClass.UNAVAILABLE, "atime-unreadable"), damage


@settings(derandomize=True)
@given(
    short=st.text(string.digits, min_size=1, max_size=20),
    long=st.text(string.digits, min_size=21, max_size=60),
)
def test_a_mount_id_has_at_most_twenty_digits(short: str, long: str) -> None:
    """A longer one is a malformed table."""
    entries = parse_mount_entries(_line(b"/srv", number=short.encode())) or ()

    assert [entry.mount_id for entry in entries] == [int(short)], short
    assert parse_mount_entries(_line(b"/srv", number=long.encode())) is None, long
