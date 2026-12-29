"""Export only committed, bounded qualification inputs into a fresh build stage.

The controller obtains the archive from Git HEAD. This helper validates that
closed archive before extraction and later detects changes to any input. It is
not an archive extractor for arbitrary user files or a production filesystem port.
"""

import hashlib
import io
import os
import tarfile
import typing as typ
from pathlib import PurePosixPath

from installed_lane_results import MIB, small
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    from pathlib import Path

ARCHIVE_LIMIT = 64 * MIB
INPUT_LIMIT = 16 * MIB
ENTRY_LIMIT = 20_000


def unpack(archive: Path, destination: Path) -> dict[str, dict]:
    """Validate a Git archive completely before creating its fresh export.

    Returns
    -------
    dict
        Input sizes and hashes; for example, a link or parent path is refused.
    """
    require(archive.parent == destination.parent, "export escaped its stage")
    require(not os.path.lexists(destination), "export destination already exists")
    data = small(archive, ARCHIVE_LIMIT)
    result = {}
    names = set()
    size = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as source:
        members = []
        for member in source:
            require(len(members) < ENTRY_LIMIT, "input entry overflow")
            path = _path(member, names)
            names.add(str(path))
            size += member.size
            require(
                0 <= member.size <= INPUT_LIMIT and size <= ARCHIVE_LIMIT,
                "input size overflow",
            )
            if member.isfile():
                stream = source.extractfile(member)
                require(stream is not None, "missing archive input")
                with typ.cast("typ.BinaryIO", stream) as contents:
                    payload = contents.read(INPUT_LIMIT + 1)
                require(len(payload) == member.size, "incomplete archive input")
                result[str(path)] = {
                    "size": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            members.append(member)
        require(bool(result), "empty committed export")
        destination.mkdir(mode=0o700)
        source.extractall(destination, members=members, filter="data")
    verify(destination, result)
    return result


def verify(directory: Path, expected: dict[str, dict]) -> None:
    """Recheck every committed input after build and after native execution.

    For example, a modified README fails even if runtime Python files match.
    Generated backend metadata is not retrospectively called a Git input.
    """
    identity(directory)
    require(bool(expected), "missing committed inputs")
    for name, entry in expected.items():
        path = PurePosixPath(name)
        require(
            not path.is_absolute()
            and ".." not in path.parts
            and path.as_posix() == name,
            "unsafe input manifest",
        )
        actual = directory / name
        require(actual.resolve(strict=True) == actual, "redirected committed input")
        data = small(actual, INPUT_LIMIT)
        require(
            len(data) == entry["size"]
            and hashlib.sha256(data).hexdigest() == entry["sha256"],
            "changed committed input: " + name,
        )


def _path(member: tarfile.TarInfo, names: set[str]) -> PurePosixPath:
    """Validate a new archive member without normalizing away unsafe evidence.

    Returns
    -------
    PurePosixPath
        A canonical distinct regular-file or directory member only.
    """
    path = PurePosixPath(member.name)
    require(
        bool(path.parts)
        and not path.is_absolute()
        and ".." not in path.parts
        and path.as_posix() == member.name.rstrip("/")
        and str(path) not in names,
        "unsafe or duplicate input path",
    )
    require(member.isfile() or member.isdir(), "unsupported input kind")
    return path
