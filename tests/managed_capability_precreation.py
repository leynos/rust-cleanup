"""Bind one hosted fixture's small source home and sequential controller.

These checks compose existing bounded Git reads and held-directory helpers.
They grant no account ownership or retirement evidence. The admitted VM has
one consumer, and its checkout must remain unchanged during useradd's copy.
"""

import hashlib
import itertools
import json
import os
import re
import signal
import stat
import threading
from pathlib import Path

import installed_wheel as wheel
import managed_capability_identity as identity
from installed_contract import require
from installed_lane_results import small
from managed_capability_identity import CONTENT, HOOKS, MARKER, PACKAGE, SKELETON

from rust_cleanup import anchored, lease_lock


def stat_record(info: os.stat_result) -> dict[str, int]:
    """Keep copy-sensitive metadata, excluding atime changed by observation.

    Returns
    -------
    dict
        Stable identity fields; for example, a replacement changes its inode.
    """
    return {
        "device": info.st_dev,
        "inode": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "kind": stat.S_IFMT(info.st_mode),
        "links": info.st_nlink,
        "size": info.st_size,
        "ctime_ns": info.st_ctime_ns,
        "mtime_ns": info.st_mtime_ns,
    }


_DIAGNOSTIC_BYTES = 512
_ATTRIBUTE_LABELS = frozenset({
    "system.posix_acl_access",
    "system.posix_acl_default",
    "security.selinux",
    "security.capability",
    "security.SMACK64",
    "system.nfs4_acl",
    "system.richacl",
})


def _no_attributes(descriptor: int, kind: str) -> None:
    """Refuse listed attributes, reporting only fixed public labels and counts.

    For example, a private user name is counted as redacted, never printed.
    The single listing also decides refusal; diagnostic failure cannot allow it.

    Raises
    ------
    ValueError
        If any name is listed, even a recognized diagnostic label.
    """
    names = os.listxattr(descriptor)
    if not names:
        return
    detail = "unavailable"
    try:
        known = sorted(set(names) & _ATTRIBUTE_LABELS)
        detail = json.dumps(
            {
                "names": known[:4],
                "omitted_known": max(0, len(known) - 4),
                "redacted": len(names)
                - sum(name in _ATTRIBUTE_LABELS for name in names),
            },
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
        if len(detail.encode("ascii")) > _DIAGNOSTIC_BYTES or not detail.isprintable():
            detail = "unavailable"
    except Exception:  # ruff: ignore[catch-exception-or-base-exception] - preserve the known refusal.
        detail = "unavailable"
    message = f"unknown fixture {kind} attributes: {detail}"
    raise ValueError(message)


def _directory(path: Path, opened: list[int]) -> int:
    """Open the read-only prefix of an explicit fixture boundary without links.

    Returns
    -------
    int
        A held descriptor. Mounts above the checkout/home are allowed here;
        the destructive opener retains its stricter same-device contract.
    """
    require(
        path.is_absolute() and ".." not in path.parts and path != Path("/"),
        "invalid fixture directory",
    )
    parent = anchored.open_directory(Path("/"), opened)
    for name in path.parts[1:]:
        opened.append(
            os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent,
            )
        )
        parent = opened[-1]
    return parent


def marker(
    path: Path, uid: int, gid: int | None = None, *, checkout: Path | None = None
) -> dict:
    """Observe exactly one inert marker through held original directory handles.

    Returns
    -------
    dict
        Actual member and identity facts. Unreadable or inaccessible homes
        refuse; this helper never widens permissions or invokes a root reader.
    """
    opened: list[int] = []
    try:
        directory = _directory(checkout if checkout is not None else path, opened)
        boundary = len(opened) - 1
        if checkout is not None:
            require(path == checkout / SKELETON, "unexpected skeleton suffix")
            directory = anchored.open_below(directory, SKELETON, opened)
        # Prefixes above the explicit boundary belong to the admitted VM;
        # checkout-relative components must each satisfy the source policy.
        for descriptor in opened[boundary:]:
            info = stat_record(os.fstat(descriptor))
            require(
                info["uid"] == uid and not info["mode"] & 0o022,
                "unsafe fixture directory",
            )
            _no_attributes(descriptor, "directory")
        before = stat_record(os.fstat(directory))
        with os.scandir(directory) as entries:
            members = [item.name for item in itertools.islice(entries, 2)]
        require(members == [MARKER], "unexpected fixture home members")
        opened.append(
            os.open(
                MARKER,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                dir_fd=directory,
            )
        )
        descriptor = opened[-1]
        info = stat_record(os.fstat(descriptor))
        identity.marker_identity(info, uid, gid)
        require(info["device"] == before["device"], "foreign-device fixture marker")
        _no_attributes(descriptor, "marker")
        require(
            os.read(descriptor, len(CONTENT) + 1) == CONTENT,
            "different fixture marker bytes",
        )
        require(
            stat_record(os.fstat(descriptor)) == info
            and stat_record(anchored.stat_at(directory, MARKER)) == info
            and stat_record(os.fstat(directory)) == before
            and stat_record(path.lstat()) == before,
            "changed fixture home identity",
        )
        return {
            "directory": before,
            "members": members,
            "marker": info
            | {"name": MARKER, "sha256": hashlib.sha256(CONTENT).hexdigest()},
            "attributes": "absent",
        }
    finally:
        lease_lock.close_all(opened)


def source(root: Path, revision: str) -> dict:
    """Bind the minimal skeleton to tracked bytes at the admitted source revision.

    Returns
    -------
    dict
        Absolute checkout/skeleton paths and live source identity. A missing
        tracked marker cannot be replaced by an untracked lookalike.
    """
    require(root.is_absolute() and root.resolve() == root, "aliased fixture checkout")
    require(re.fullmatch(r"[0-9a-f]{40}", revision), "invalid fixture source")
    blob = wheel.checked(
        root, wheel.SYSTEM, "/usr/bin/git", "show", f"{revision}:{SKELETON}/{MARKER}"
    )
    require(blob.stdout == CONTENT.decode("ascii"), "different tracked fixture marker")
    return {
        "checkout": str(root),
        "skeleton": str(root / SKELETON),
        "source": revision,
        "identity": marker(root / SKELETON, os.getuid(), checkout=root),
    }


def recheck(root: Path, bound: dict) -> None:
    """Refuse source replacement at dispatch or after a known creation return."""
    require(source(root, bound["source"]) == bound, "changed fixture skeleton")


def controller(*, observation: dict | None = None) -> dict:
    """Observe the standalone controller after all preceding subprocesses ended.

    Returns
    -------
    dict
        One Python/native task, no existing child and default SIGCHLD handling.
        The source audit excludes another launcher in the binding window.
    """
    pid = os.getpid()
    observed = {} if observation is None else observation
    handler = signal.getsignal(signal.SIGCHLD)
    observed.update({
        "pid": pid,
        "python_threads": threading.active_count(),
        "tasks": sorted(int(path.name) for path in Path("/proc/self/task").iterdir()),
        "children": small(Path(f"/proc/self/task/{pid}/children"), 4096)
        .decode("ascii")
        .split(),
        "sigchld": int(signal.SIG_DFL) if handler is signal.SIG_DFL else "non-default",
    })
    identity.controller_record(observed)
    return observed


def audit(root: Path, *, observation: dict | None = None) -> dict:
    """Record the selected Ubuntu account tool and refuse unexpected hook inputs.

    Returns
    -------
    dict
        Bounded package, binary, configuration and empty/absent hook facts.
        Account-database and mail effects remain within the admitted VM.
    """
    observed = {} if observation is None else observation
    version = wheel.checked(
        root, wheel.SYSTEM, "/usr/bin/dpkg-query", "-W", "-f=${Version}", "passwd"
    ).stdout
    observed["package"] = version
    require(
        isinstance(version, str) and re.fullmatch(PACKAGE, version),
        "unqualified useradd package",
    )
    config = {
        name: small(Path(name), 65536).decode("ascii")
        for name in ("/etc/default/useradd", "/etc/login.defs")
    }
    observed["configuration"] = config
    identity.configuration_record(config)
    hooks = {}
    observed["hooks"] = hooks
    for name in HOOKS:
        opened: list[int] = []
        try:
            descriptor = _directory(Path(name), opened)
            with os.scandir(descriptor) as entries:
                first = next(entries, None)
            hooks[name] = "empty" if first is None else "unexpected"
            require(first is None, "unexpected account-creation hook")
        except FileNotFoundError:
            hooks[name] = "absent"
        finally:
            lease_lock.close_all(opened)
    binary = small(Path("/usr/sbin/useradd"), 1024**2)
    observed.update({
        "binary_sha256": hashlib.sha256(binary).hexdigest(),
        "boundary": "admitted disposable VM only",
    })
    return observed
