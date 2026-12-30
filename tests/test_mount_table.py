"""The mount table parser, which decides nothing but what is mounted where."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from mount_support import mount_line

from rust_cleanup.mount_table import (
    has_mount_at_or_below,
    parse_mount_entries,
    parse_mount_points,
)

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
        (
            b"22 21 0:19 / /sys/fs/cgroup/systemd rw,nosuid,nodev,noexec,relatime"
            b" shared:5 - cgroup cgroup rw,name=systemd,release_agent=/usr/lib/agent"
        ),
        b"30 23 0:26 /../.. /sys/fs/cgroup rw - cgroup2 cgroup2 rw,nsdelegate",
        (
            b"32 16 0:28 / /proc/sys/fs/binfmt_misc rw,relatime shared:11 - autofs"
            b" systemd-1 rw,fd=22,pgrp=1,timeout=0,minproto=5,maxproto=5,direct"
        ),
        (
            b"44 41 0:36 / /run/user/1000/gvfs rw,nosuid,nodev,relatime shared:9"
            b" - fuse.gvfsd-fuse gvfsd-fuse rw,user_id=1000,group_id=1000"
        ),
        (
            b"51 25 0:40 /@home /home rw,noatime,nodiratime shared:2 master:3"
            b" propagate_from:1 unbindable - btrfs /dev/sda2"
            b" rw,space_cache=v2,subvolid=256,subvol=/@home"
        ),
        (
            b"60 25 0:52 / /var/lib/engine/merged rw,nosymfollow,idmapped - overlay"
            b" overlay rw,lowerdir=/l/a:/l/b,upperdir=/u,workdir=/w"
        ),
        b"61 25 0:53 / /mnt rw,a_later_word later-tag later_tag:x:y - tmpfs tmpfs rw",
        rb"36 35 8:1 / /mnt rw - fuse.a\040b src rw",
        # Linux escapes "#" from about 6.1; before that it is written raw.
        rb"36 35 8:1 / /mnt rw - fuse.a\043b src\043 rw",
        b"36 35 8:1 / /mnt rw - fuse.a#b src rw",
        # Whoever mounts chooses these names, control bytes and all.
        b"36 35 8:1 / /mnt rw - fuse.a\rb src rw,user_id=0,allow_other",
        b'36 35 8:1 / /mnt rw - ext4 src rw,context="u:r:t:s0:c1,c2",seclabel',
        rb"36 35 8:1 / /mnt rw - 9p C:\134 rw,aname=drvfs;path=C:\;uid=0,trans=fd",
        b"36 35 8:1 / /mnt rw - nfs4 host:/x rw,vers=4.2,sec=sys,addr=10.0.0.1",
        b"36 35 8:1 / /mnt rw - btrfs /dev/sda1 rw,subvolid=5,subvol=/a,b\r",
        b"36 35 8:1 / /mnt\r rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /mnt rw - overlay overlay rw,lowerdir=/a\r:/b",
    ],
    ids=[
        "empty-source",
        "root-is-not-a-path",
        "read-only",
        "unknown-optional-tag",
        "spaces-in-super-options",
        "cgroup",
        "cgroup2-namespace",
        "autofs",
        "fuse",
        "btrfs-subvolume",
        "overlay",
        "later-words-and-tags",
        "escaped-subtype",
        "hash-escaped",
        "hash-raw",
        "control-byte-in-subtype",
        "selinux-quoted-commas",
        "9p",
        "nfs",
        "btrfs-comma-in-subvolume",
        "control-byte-in-path",
        "control-byte-in-value",
    ],
)
def test_unusual_but_genuine_lines_are_understood(line: bytes) -> None:
    """A false refusal would keep every target, so real shapes must parse."""
    assert parse_mount_points(line + b"\n") is not None, f"refused {line!r}"
    entries = parse_mount_entries(line + b"\n")
    expected = line.partition(b" - ")[2].split(b" ", 2)[2]
    assert entries is not None, line
    assert entries[0].super_options == expected, line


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
        # The tail of the path can also begin like a real options field.
        b"36 35 8:1 / /srv/project rw,foo/target/data rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rw,Foo rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rw, rw - ext4 /dev/sda1 rw",
        # Or it can look like an optional field, followed by the real options.
        b"36 35 8:1 / /srv/project rw foo/target/data rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rw tag:a/b rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rw rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rw ro - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /srv/project rw rw,relatime - ext4 /dev/sda1 rw",
        b"36 35 8:1 srv /mnt rw - ext4 /dev/sda1 rw",
        b"36 35 8:1 net:[x] /mnt rw - nsfs nsfs rw",
        b"36 35 8:1 / /mnt rw - ext4 /dev/sda1 invalid",
        b"36 35 8:1 / /mnt rw - ext4 /dev/sda1 ",
        b"36 35 8:1 / /mnt rw - ext4 /dev/sda1 rwx,errors=continue",
        # An empty file system type: the source would be read as the next field.
        b"36 35 8:1 / /mnt rw -  overlay rw",
        # The kernel writes no field holding a NUL.
        b"36 35 8:1 / /mnt rw - over\x00lay overlay rw",
        b"36 35 8:1 / /mnt rw,relatime\x00 - ext4 /dev/sda1 rw",
        b"36 35 8:1 / /mnt rw - ext4 /dev/sda1 rw,no\x00atime",
        # In a type the kernel escapes a few bytes only, and never writes a tab.
        rb"36 35 8:1 / /mnt rw - over\154ay overlay rw",
        b"36 35 8:1 / /mnt rw - over\tlay overlay rw",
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


def test_a_mount_id_too_long_to_be_one_is_a_malformed_table() -> None:
    """It is refused, not raised: ``int`` itself refuses enough digits."""
    table = b"9" * 5000 + b" 1 8:1 / /srv rw - ext4 /dev/sda1 rw\n"

    assert parse_mount_points(table) is None, "the table was read"
