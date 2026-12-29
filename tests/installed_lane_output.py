"""Write immutable bounded lane records and curate their manifest.

Neutral installed capture and sinks are re-exported for existing callers.
For example, record(path, value) refuses a second write instead of replacing
prior evidence; manifest includes only its explicit allowlist.
"""

import hashlib
import json
import os
import typing as typ

from installed_capture import captured as captured
from installed_capture import logged as logged
from installed_contract import LOG_LIMIT, MIB, require
from installed_contract import MIB as RECEIPT_LIMIT
from installed_lane_results import small
from installed_stream import BoundedLog as BoundedLog

from rust_cleanup import durability

if typ.TYPE_CHECKING:
    from pathlib import Path

BUNDLE_LIMIT = 32 * MIB


def record(path: Path, value: dict, *, should_sync: bool = False) -> None:
    """Write one immutable bounded qualification record.

    For example, a second write refuses instead of replacing prior evidence.
    should_sync retains the writing descriptor through fsync, then synchronizes
    the directory; it never treats a later sync retry as writeback recovery.
    """
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    require(len(data) <= RECEIPT_LIMIT, "qualification receipt overflow")
    with path.open("xb") as stream:
        stream.write(data)
        if should_sync:
            stream.flush()
            os.fsync(stream.fileno())
    if should_sync:
        durability.sync_directory(path.parent)


def manifest(directory: Path, names: tuple[str, ...], identity: dict) -> None:
    """Hash only the explicit evidence files and refuse an oversized bundle.

    For example, an unrelated file in the scratch task is never uploaded by
    implication; the workflow must use this same allowlist.
    """
    require(
        len(names) == len(set(names))
        and all("/" not in name and name not in {"", ".", ".."} for name in names),
        "invalid evidence allowlist",
    )
    files = {}
    total = 0
    for name in names:
        data = small(directory / name, LOG_LIMIT)
        total += len(data)
        files[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    require(total <= BUNDLE_LIMIT - RECEIPT_LIMIT, "qualification bundle overflow")
    record(
        directory / "manifest.json",
        {"identity": identity, "files": files, "total_bytes": total},
    )
