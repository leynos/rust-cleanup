"""Observe only verified disposable trees for corpus and Cargo acceptance."""

import json
import os
import stat
import typing as typ
from pathlib import Path

from rust_cleanup.atime_mounts import mount_id

if typ.TYPE_CHECKING:
    from installed_support import Case

type FileMap = dict[Path, os.stat_result]


def note(**fields: object) -> None:
    """Stream a bounded observation for capture outside the owned case."""
    print("recovery-receipt", json.dumps(fields, sort_keys=True), flush=True)


def snapshot(case: Case) -> FileMap:
    """Inspect entries without reading evidence or entering unverified directories.

    Returns
    -------
    FileMap
        Every directory and regular file, including the target.
    """
    case.bind_target()
    found = {}
    pending = [case.target]
    while pending:
        path = pending.pop()
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode), path
        assert info.st_dev == case.root.stat().st_dev, path
        descriptor = os.open(path, os.O_PATH | os.O_NOFOLLOW)
        try:
            assert os.path.samestat(info, os.fstat(descriptor)), path
            assert mount_id(descriptor) == case.mount_id, path
        finally:
            os.close(descriptor)
        found[path] = info
        if stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
    return found


def unchanged(
    before: FileMap, after: FileMap, removed: frozenset[Path] = frozenset()
) -> None:
    """Require exact effects, accounting for mutable shared directory metadata."""
    assert removed <= before.keys(), removed - before.keys()
    assert before.keys() - removed == after.keys(), "wrong removal set"
    parents = {name.parent for name in removed}
    for path, new in after.items():
        old = before[path]
        assert os.path.samestat(old, new), path
        assert old.st_mode == new.st_mode, path
        if path not in parents:
            assert new.st_mtime_ns == old.st_mtime_ns, path
        if stat.S_ISREG(old.st_mode):
            assert new.st_size == old.st_size, path
            assert new.st_atime_ns == old.st_atime_ns, path
            lost = sum(os.path.samestat(old, before[p]) for p in removed)
            assert new.st_nlink == old.st_nlink - lost, path
