"""The mount table parser, which decides nothing but what is mounted where."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from mount_support import mount_line

from rust_cleanup.mount_table import has_mount_at_or_below, parse_mount_points

# Any byte a file name may hold, including space, newline, backslash and bytes
# that are not UTF-8.
_NAMES = st.binary(min_size=1, max_size=12).filter(
    lambda name: b"/" not in name and b"\0" not in name and name not in {b".", b".."}
)
_COMPONENTS = st.lists(_NAMES, min_size=1, max_size=4)
_OPTIONAL = st.lists(
    st.sampled_from([b"shared:1", b"master:2", b"propagate_from:3", b"unbindable"]),
    max_size=4,
).map(lambda fields: b"".join(field + b" " for field in fields))


def _path(components: list[bytes]) -> bytes:
    """Join ``components`` into an absolute path.

    Returns
    -------
    bytes
        The path.
    """
    return b"/" + b"/".join(components)


@given(mounts=st.lists(st.tuples(_COMPONENTS, _OPTIONAL), min_size=1, max_size=6))
def test_every_escaped_mount_point_is_read_back(
    mounts: list[tuple[list[bytes], bytes]],
) -> None:
    """Escaping, optional fields and repeated points lose nothing."""
    table = b"".join(
        mount_line(_path(components), optional=optional)
        for components, optional in mounts
    )

    assert parse_mount_points(table) == {_path(item) for item, _ in mounts}, (
        "a mount point was lost or changed"
    )


@given(point=_COMPONENTS, directory=_COMPONENTS)
def test_containment_is_by_whole_path_components(
    point: list[bytes], directory: list[bytes]
) -> None:
    """A mount counts only at the directory or beneath it."""
    assert has_mount_at_or_below(frozenset({_path(point)}), _path(directory)) is (
        point[: len(directory)] == directory
    ), "containment disagreed with the path components"


@given(points=st.lists(_COMPONENTS, min_size=1, max_size=4), data=st.data())
def test_a_cut_off_table_never_passes_as_whole(
    points: list[list[bytes]], data: st.DataObject
) -> None:
    """A read cut inside a line is refused."""
    table = b"".join(mount_line(_path(item)) for item in points)
    length = data.draw(st.integers(0, len(table) - 1))
    cut = table[:length]

    if not cut.endswith(b"\n"):
        assert parse_mount_points(cut) is None, "a torn line was accepted"


@given(table=st.binary(max_size=200))
def test_arbitrary_bytes_never_raise(table: bytes) -> None:
    """Whatever the kernel hands back, the answer is a set or a refusal."""
    result = parse_mount_points(table)

    assert result is None or all(point.startswith(b"/") for point in result), (
        "a relative mount point was accepted"
    )


@pytest.mark.parametrize(
    ("field", "point"),
    [
        (rb"/a\040b", b"/a b"),
        (rb"/a\011b", b"/a\tb"),
        (rb"/a\012b", b"/a\nb"),
        (rb"/a\134b", b"/a\\b"),
        (rb"/a\134040", rb"/a\040"),
        (b"/\xff\xfe", b"/\xff\xfe"),
        (b"/a/target//deleted", b"/a/target"),
        (rb"/a/target\040(deleted)", b"/a/target (deleted)"),
    ],
)
def test_a_mount_point_field_is_decoded(field: bytes, point: bytes | None) -> None:
    """Octal escapes are decoded once, and the kernel's deleted mark removed."""
    line = b"36 35 8:1 / " + field + b" rw - ext4 /dev/sda1 rw\n"

    assert parse_mount_points(line) == (None if point is None else {point}), (
        f"wrong answer for {field!r}"
    )


@pytest.mark.parametrize(
    "line",
    [
        b"36 35 8:1 / /mnt rw - ext4  rw",
        b"36 35 0:4 net:[4026531992] /run/netns/x rw shared:1 - nsfs nsfs rw",
        b"36 35 8:1 / /mnt ro - ext4 /dev/sda1 ro",
        b"36 35 8:1 / /mnt rw,nosuid shared:1 later_tag:7 - ext4 /dev/sda1 rw",
        rb"36 35 8:1 / /mnt rw - 9p C:\134 rw,path=C:\Program Files\x",
    ],
    ids=[
        "empty-source",
        "root-is-not-a-path",
        "read-only",
        "unknown-optional-tag",
        "spaces-in-super-options",
    ],
)
def test_unusual_but_genuine_lines_are_understood(line: bytes) -> None:
    """Lines the kernel writes must not make the whole table unusable."""
    assert parse_mount_points(line + b"\n") is not None, f"refused {line!r}"


@pytest.mark.parametrize(
    "line",
    [
        b"",
        b"36 35 8:1 / /mnt rw ext4 /dev/sda1 rw",
        b"36 35 8:1 / /mnt - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /mnt rw - ext4 /dev/sda1",
        b"xx 35 8:1 / /mnt rw - ext4 /dev/sda1 rw",
        b"36 35 81 / /mnt rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / mnt rw - ext4 /dev/sda1 rw",
        rb"36 35 8:1 / /mn\t rw - ext4 /dev/sda1 rw",
        # An unescaped space moves the rest of the path into the options field.
        b"36 35 8:1 / /srv/project name/target/data rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rwx/data rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 srv /mnt rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 net:[x] /mnt rw - nsfs nsfs rw",
    ],
)
def test_one_bad_line_refuses_the_whole_table(line: bytes) -> None:
    """A line that cannot be read might have named the mount that matters."""
    table = mount_line("/") + line + b"\n" + mount_line("/srv")

    assert parse_mount_points(table) is None, f"accepted {line!r}"


def test_stacked_mounts_are_one_point() -> None:
    """Mounts stacked on one directory are all the same obstacle."""
    table = mount_line("/a/target") * 3

    assert parse_mount_points(table) == {b"/a/target"}, "stacking changed the set"
