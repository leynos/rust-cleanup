"""Observe and retire one harmless fixture on its fresh hosted private user.

Original pidfds and cgroup.events descriptors establish the fixture's actual
retirement. The existing custody population reader classifies kernel removal;
command success or absence of a PID name alone never supplies that evidence.
This is not a general supervisor or a managed-native ownership proof.
"""

import contextlib
import dataclasses
import grp
import os
import pwd
import re
import select
import stat
import typing as typ
from pathlib import Path

import managed_capability_identity as identity
import managed_capability_precreation as precreation
from installed_contract import require
from installed_lane_results import small

from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_policy import ScopePopulation
from rust_cleanup.custody_scope import read_population

PROPERTY_PAIR_SIZE = 2
ACCOUNT_LIMIT = 4096
START_TIME_INDEX = 19
PROPERTIES = {"MainPID", "InvocationID", "ControlGroup", "ActiveState"}

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from managed_capability_commands import Commands


def properties(text: str) -> dict[str, str]:
    """Parse only the four requested systemd properties, with no duplicates.

    Returns
    -------
    dict[str, str]
        The actual main PID, invocation, cgroup and active state.
    """
    pairs = [line.split("=", 1) for line in text.splitlines()]
    require(
        all(len(pair) == PROPERTY_PAIR_SIZE for pair in pairs),
        "malformed fixture properties",
    )
    values = dict(pairs)
    require(
        len(pairs) == len(values) == len(PROPERTIES) and set(values) == PROPERTIES,
        "incomplete fixture properties",
    )
    return values


def _account(commands: Commands) -> dict:
    """Bind exclusive successful creation to a genuinely new account identity.

    Returns
    -------
    dict
        Non-secret account observations. A lost creation result never adopts.
    """
    existing = pwd.getpwall()
    groups = grp.getgrall()
    require(
        len(existing) <= ACCOUNT_LIMIT
        and len(groups) <= ACCOUNT_LIMIT
        and commands.name not in {entry.pw_name for entry in existing},
        "capability account already exists",
    )
    require(
        not os.path.lexists(f"/home/{commands.name}")
        and not os.path.lexists(f"/var/lib/systemd/linger/{commands.name}"),
        "unclassified capability account paths",
    )
    commands.create()
    account = pwd.getpwnam(commands.name)
    _new_account(commands.name, account, existing)
    _new_group(commands.name, account, groups)
    home = _home(account)
    copied = precreation.marker(Path(account.pw_dir), account.pw_uid, account.pw_gid)
    require(
        all(copied["directory"][key] == value for key, value in home.items()),
        "changed copied home identity",
    )
    identity.marker_record(copied, account.pw_uid, account.pw_gid)
    home["skeleton"] = copied
    require(commands.source_binding is not None, "missing fixture source binding")
    precreation.recheck(commands.root, typ.cast("dict", commands.source_binding))
    commands.uid = account.pw_uid
    return {
        "name": account.pw_name,
        "uid": account.pw_uid,
        "gid": account.pw_gid,
        "home": account.pw_dir,
        "home_identity": home,
    }


def _new_account(
    name: str, account: pwd.struct_passwd, existing: list[pwd.struct_passwd]
) -> None:
    """Require exclusive creation to yield a new UID and the exact closed home."""
    require(
        (account.pw_name, account.pw_dir, account.pw_shell)
        == (name, f"/home/{name}", "/usr/sbin/nologin"),
        "unexpected created account identity",
    )
    require(account.pw_uid > 0, "unexpected created account identity")
    require(
        account.pw_uid not in {entry.pw_uid for entry in existing},
        "unexpected created account identity",
    )
    require(account.pw_uid != os.getuid(), "unexpected created account identity")
    require(
        pwd.getpwuid(account.pw_uid).pw_name == name,
        "unexpected created account identity",
    )


def _new_group(
    name: str, account: pwd.struct_passwd, existing: list[grp.struct_group]
) -> None:
    """Reject reused or substituted groups before the account gains authority."""
    group = grp.getgrnam(name)
    require(
        (group.gr_name, group.gr_gid) == (name, account.pw_gid),
        "unexpected private account group",
    )
    require(
        group.gr_gid not in {entry.gr_gid for entry in existing},
        "unexpected private account group",
    )
    require(
        all(member == name for member in group.gr_mem),
        "unexpected private account group",
    )


def _home(account: pwd.struct_passwd) -> dict:
    """Bind the created home to its actual unredirected directory and owner.

    Returns
    -------
    dict
        Non-secret directory identity; an existing foreign home cannot qualify.
    """
    path = Path(account.pw_dir)
    info = path.lstat()
    require(
        path.resolve(strict=True) == path
        and stat.S_ISDIR(info.st_mode)
        and info.st_uid == account.pw_uid
        and info.st_gid == account.pw_gid
        and not stat.S_IMODE(info.st_mode) & 0o022,
        "unexpected private home identity",
    )
    observed = precreation.stat_record(info)
    return {key: observed[key] for key in ("device", "inode", "uid", "gid", "mode")}


def _poll(pidfd: int, milliseconds: int = 0, *, evidence: dict | None = None) -> bool:
    """Observe exit of an original task rather than a potentially reused PID.

    Returns
    -------
    bool
        Whether the actual kernel pidfd reports that original task's exit.
    """
    poller = select.poll()
    poller.register(pidfd, select.POLLIN)
    observed = poller.poll(milliseconds)
    if evidence is not None:
        evidence.setdefault("pidfd_checks", []).append({
            "milliseconds": milliseconds,
            "events": [flags for _, flags in observed],
        })
    require(
        not any(flags & (select.POLLERR | select.POLLNVAL) for _, flags in observed),
        "unknown original process state",
    )
    return any(flags & select.POLLIN for _, flags in observed)


def _retain(
    stack: contextlib.ExitStack,
    descriptor: int,
    retain: cabc.Callable[[int], None] | None,
) -> None:
    """Transfer ownership once before any observation can fail."""
    if retain is None:
        stack.callback(os.close, descriptor)
    else:
        retain(descriptor)


def _process(
    stack: contextlib.ExitStack,
    values: dict,
    uid: int,
    *,
    retain: cabc.Callable[[int], None] | None = None,
) -> tuple[int, dict]:
    """Hold a live original task and inspect its actual UID and start identity.

    Returns
    -------
    tuple
        A held pidfd and live observations; an exit during inspection refuses.
    """
    require(
        values["MainPID"].isascii() and values["MainPID"].isdecimal(),
        "invalid fixture PID",
    )
    pid = int(values["MainPID"])
    require(
        pid > 0
        and re.fullmatch(r"[0-9a-f]{32}", values["InvocationID"]) is not None
        and values["ActiveState"] == "active",
        "fixture was not live",
    )
    descriptor = os.pidfd_open(pid, 0)
    _retain(stack, descriptor, retain)
    proc = Path(f"/proc/{pid}")
    status = small(proc / "status", 65536).decode("ascii")
    ids = [line.split()[1:] for line in status.splitlines() if line.startswith("Uid:")]
    require(ids == [[str(uid)] * 4], "different fixture process owner")
    membership = small(proc / "cgroup", 65536).decode("ascii").splitlines()
    expected = values["ControlGroup"]
    require(
        len(membership) == 1 and membership[0].startswith("0::"),
        "unknown fixture membership",
    )
    actual = membership[0][3:]
    require(
        actual == expected or actual.startswith(expected + "/"),
        "fixture escaped its unit",
    )
    fields = small(proc / "stat", 65536).decode("ascii").rpartition(")")[2].split()
    require(
        len(fields) > START_TIME_INDEX and fields[START_TIME_INDEX].isdecimal(),
        "unknown process start identity",
    )
    observed = {
        "pid": pid,
        "start_ticks": fields[START_TIME_INDEX],
        "uid": uid,
        "cgroup": actual,
        "unit": values,
        "raw_status": status,
        "raw_stat": small(proc / "stat", 65536).decode("ascii"),
        "raw_cgroup": membership,
    }
    require(
        not _poll(descriptor, evidence=observed), "fixture ended during live inspection"
    )
    return descriptor, observed


def _population(descriptor: int, observed: dict) -> ScopePopulation:
    """Retain the actual kernel read used by the existing population classifier.

    Returns
    -------
    ScopePopulation
        Its unchanged classification, plus raw bytes or actual errno evidence.
    """
    check: dict = {}

    def read(events: int) -> bytes:
        """Observe one actual read without manufacturing or changing its result.

        Returns
        -------
        bytes
            The existing kernel adapter's original bounded contents.

        Raises
        ------
        OSError
            If the original kernel read fails; its errno remains evidence.
        """
        try:
            raw = KERNEL.read_events(events)
        except OSError as error:
            check["errno"] = error.errno
            raise
        check["raw"] = raw.decode("ascii")
        return raw

    try:
        population = read_population(
            descriptor, dataclasses.replace(KERNEL, read_events=read)
        )
        check["population"] = population.name.lower()
        return population
    finally:
        observed.setdefault("checks", []).append(check)


def _scope(
    stack: contextlib.ExitStack,
    relative: str,
    *,
    retain: cabc.Callable[[int], None] | None = None,
) -> tuple[int, dict]:
    """Hold the original populated cgroup without accepting a redirected path.

    Returns
    -------
    tuple
        Original events descriptor and directory identity for later comparison.
    """
    require(
        relative.startswith("/")
        and all(part not in {"", ".", ".."} for part in relative[1:].split("/")),
        "invalid fixture cgroup",
    )
    path = Path("/sys/fs/cgroup") / relative[1:]
    require(path.resolve(strict=True) == path, "redirected fixture cgroup")
    # A supervised worker needs only the events handle after acquisition.
    # The ordinary capability fixture retains its original stack ownership.
    lifetime = (
        contextlib.nullcontext(stack) if retain is None else contextlib.ExitStack()
    )
    with lifetime as owner:
        directory = os.open(
            path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        owner.callback(os.close, directory)
        descriptor = os.open(
            "cgroup.events",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        _retain(stack, descriptor, retain)
        info = os.fstat(directory)
    observed = {"path": str(path), "device": info.st_dev, "inode": info.st_ino}
    require(
        _population(descriptor, observed) is ScopePopulation.POPULATED,
        "fixture scope was not populated",
    )
    return descriptor, observed


def _same_scope(observation: dict) -> None:
    """Refuse a live replacement while allowing the original kernel node to retire."""
    try:
        current = Path(observation["path"]).lstat()
    except FileNotFoundError:
        observation.setdefault("name_checks", []).append({"absent": True})
        return
    observation.setdefault("name_checks", []).append({
        "device": current.st_dev,
        "inode": current.st_ino,
        "directory": stat.S_ISDIR(current.st_mode),
    })
    require(
        stat.S_ISDIR(current.st_mode)
        and (current.st_dev, current.st_ino)
        == (observation["device"], observation["inode"]),
        "replaced fixture cgroup",
    )


def _empty(scopes: list[tuple[int, dict]]) -> None:
    """Require every held original boundary empty, never infer it from a stop."""
    for descriptor, observed in scopes:
        _same_scope(observed)
        require(
            _population(descriptor, observed) is ScopePopulation.EMPTY,
            "fixture boundary not retired",
        )


def _linger_absent(name: str) -> None:
    """Check the exact persisted linger name under the system-owned directory."""
    parent = Path("/var/lib/systemd/linger")
    info = parent.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0, "unknown linger directory")
    require(not os.path.lexists(parent / name), "private linger setting remains")
