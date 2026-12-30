"""Recheck version-three capability observations against their closed contract.

These qualification-only predicates join command, process and held-scope
observations. They start no command and make no universal race-freedom claim.
"""

import errno
import hashlib
import json
import re
import select
from pathlib import Path

import managed_capability_identity as identity
from installed_contract import require
from installed_lane_results import small
from managed_capability_budget import require_budget
from managed_capability_fixture import properties

COMMAND_COUNT = 12
PROCESS_CHECK_COUNT = 2
START_TIME_INDEX = 19
RESULT_FIELDS = {
    "version",
    "mode",
    "context",
    "status",
    "commands",
    "runtime",
    "job",
    "resources",
    "controller_uid",
    "controller_cgroup",
    "account",
    "manager",
    "service",
    "scopes",
    "retirement",
    "service_start_attempted",
    "fixture",
}


def result(value: dict, context: dict) -> None:
    """Reject summaries contradicted by raw evidence, such as a live final scope."""
    _header(value, context)
    identity.fixture_record(
        value["fixture"], value["controller_uid"], context["source"]
    )
    name, prefix = _account_identity(value, context)
    _process(value["manager"], value["account"]["uid"], prefix)
    _process(
        value["service"],
        value["account"]["uid"],
        prefix + f"/{name}.slice/{name}.service",
    )
    require(
        value["service"]["pid"] != value["manager"]["pid"],
        "shared fixture process identity",
    )
    _scope_identities(value["scopes"], name, prefix)
    _completed(value)
    _command_observations(value, name)


def _header(value: dict, context: dict) -> None:
    """Keep schema, source, mode and resource facts exact before reading outcomes."""
    require(set(value) == RESULT_FIELDS, "unexpected capability result fields")
    require(type(value["version"]) is int, "unsuccessful capability result")
    require(
        (value["version"], value["status"], value["mode"], value["context"])
        == (3, "passed-local", "capability", context),
        "unsuccessful capability result",
    )
    require(
        value["service_start_attempted"] is True, "fixture service was never attempted"
    )
    require(
        re.fullmatch(r"[0-9a-f]{40}", value["runtime"]) is not None,
        "invalid capability runtime",
    )
    require(set(value["resources"]) == {"task", "home"}, "incomplete resource coverage")
    for observation in value["resources"].values():
        require_budget(observation["facts"])


def _account_identity(value: dict, context: dict) -> tuple[str, str]:
    """Bind the fresh account, actual home and external controller.

    Returns
    -------
    tuple[str, str]
        Its closed account name and exact manager cgroup prefix.
    """
    account = value["account"]
    digest = hashlib.sha256(
        (context["hosting"]["run_id"] + "/" + context["hosting"]["attempt"]).encode()
    ).hexdigest()
    name = "rccap" + digest[:16]
    require(
        (account["name"], account["home"]) == (name, "/home/" + name),
        "wrong capability account",
    )
    require(
        type(account["uid"]) is int and account["uid"] > 0, "wrong capability account"
    )
    require(account["uid"] != value["controller_uid"], "wrong capability account")
    _home_identity(account)
    require(
        f"/user-{account['uid']}.slice/" not in value["controller_cgroup"],
        "controller was inside fixture",
    )
    return (
        name,
        f"/user.slice/user-{account['uid']}.slice/user@{account['uid']}.service",
    )


def _home_identity(account: dict) -> None:
    """Require private directory identity, never a pathname-only ownership claim."""
    home = account["home_identity"]
    require(
        tuple(type(home[key]) for key in ("uid", "gid", "device", "inode", "mode"))
        == (int,) * 5,
        "different private home identity",
    )
    require(
        (home["uid"], home["gid"]) == (account["uid"], account["gid"]),
        "different private home identity",
    )
    require(
        home["inode"] > 0 and home["device"] >= 0, "different private home identity"
    )
    require(not home["mode"] & 0o022, "different private home identity")
    require(isinstance(home.get("skeleton"), dict), "missing copied fixture marker")
    identity.marker_record(home["skeleton"], account["uid"], account["gid"])
    require(
        all(
            home["skeleton"]["directory"][key] == home[key]
            for key in ("device", "inode", "uid", "gid", "mode")
        ),
        "different copied home identity",
    )


def _completed(value: dict) -> None:
    """Require every original retirement obligation with strictly boolean values."""
    require(
        value["retirement"]
        == {
            "service": True,
            "slice": True,
            "manager": True,
            "linger_absent": True,
            "rechecked": True,
        },
        "incomplete capability retirement",
    )
    require(
        all(type(item) is bool for item in value["retirement"].values()),
        "nonboolean capability retirement",
    )


def _command_observations(value: dict, name: str) -> None:
    """Join the fixed actual command vectors to their original unit outputs."""
    commands = value["commands"]
    require(len(commands) == COMMAND_COUNT, "incomplete capability command sequence")
    require(
        all(type(item["status"]) is int and item["status"] == 0 for item in commands),
        "incomplete capability command sequence",
    )
    prefix = [
        "/usr/bin/env",
        "-i",
        "LANG=C.UTF-8",
        "PATH=/usr/bin:/bin",
        "/usr/bin/sudo",
        "-n",
    ]
    require(
        all(item["argv"][:6] == prefix for item in commands),
        "unclean capability command",
    )
    _commands(
        commands, name, value["account"]["uid"], value["fixture"]["source"]["skeleton"]
    )
    _output_policies(commands)
    actual = tuple(properties(commands[index]["stdout"]) for index in (3, 5, 6))
    require(
        actual
        == (
            value["manager"]["unit"],
            value["service"]["unit"],
            value["service"]["unit"],
        ),
        "different raw unit observations",
    )
    stopped = properties(commands[11]["stdout"])
    require(
        (stopped["ActiveState"], stopped["MainPID"]) == ("inactive", "0"),
        "raw manager did not stop",
    )


def _output_policies(commands: list[dict]) -> None:
    """Require raw inspection evidence and explicitly unavailable discarded output."""
    for index, command in enumerate(commands):
        expected = {"argv", "status", "output", "stdout", "stderr"}
        if index == 0:
            expected.add("preconditions")
            identity.watcher_record(command["preconditions"])
        require(
            set(command) == expected,
            "unknown capability command output fields",
        )
        if index in {3, 5, 6, 11}:
            require(
                (command["output"], type(command["stdout"]), type(command["stderr"]))
                == ("captured", str, str),
                "missing bounded capability inspection output",
            )
            require(
                len(command["stdout"].encode()) <= 16 * 1024
                and len(command["stderr"].encode()) <= 4 * 1024,
                "missing bounded capability inspection output",
            )
        else:
            require(
                (command["output"], command["stdout"], command["stderr"])
                == ("discarded", None, None),
                "discarded capability output claimed as evidence",
            )


def _commands(commands: list[dict], name: str, uid: int, skeleton: str) -> None:
    """Admit only the committed version-two harmless command vectors in order."""
    contract = json.loads(
        small(
            Path(__file__).parent / "fixtures/managed-capability/commands.json", 65536
        )
    )
    require(
        contract["version"] == identity.COMMAND_VERSION,
        "unknown capability command contract",
    )
    expected = [
        [word.format(name=name, uid=uid, skeleton=skeleton) for word in words]
        for words in contract["commands"]
    ]
    require(
        [item["argv"][6:] for item in commands] == expected,
        "unexpected capability command or native continuation",
    )


def _process(process: dict, uid: int, group: str) -> None:
    """Join an original process to its raw records and observed exit transition."""
    require(
        type(process["pid"]) is int and process["pid"] > 0,
        "wrong original process identity",
    )
    require(process["uid"] == uid, "wrong original process identity")
    expected = (group, str(process["pid"]), "active")
    actual = tuple(
        process["unit"][key] for key in ("ControlGroup", "MainPID", "ActiveState")
    )
    require(actual == expected, "wrong original process identity")
    require(
        re.fullmatch(r"[0-9a-f]{32}", process["unit"]["InvocationID"]) is not None,
        "wrong original process identity",
    )
    _kernel_process(process, uid, group)
    _pidfd_records(process["pidfd_checks"])


def _kernel_process(process: dict, uid: int, group: str) -> None:
    """Cross-check original PID/start, all UID columns and cgroup membership."""
    require(
        process["raw_stat"].partition(" ")[0] == str(process["pid"]),
        "different raw start identity",
    )
    fields = process["raw_stat"].rpartition(")")[2].split()
    require(len(fields) > START_TIME_INDEX, "different raw start identity")
    require(
        fields[START_TIME_INDEX] == process["start_ticks"]
        and fields[START_TIME_INDEX].isdecimal(),
        "different raw start identity",
    )
    ids = [
        line.split()[1:]
        for line in process["raw_status"].splitlines()
        if line.startswith("Uid:")
    ]
    require(ids == [[str(uid)] * 4], "different raw process UID")
    require(
        process["raw_cgroup"] == ["0::" + process["cgroup"]],
        "different raw process cgroup",
    )
    require(
        process["cgroup"] == group or process["cgroup"].startswith(group + "/"),
        "different raw process cgroup",
    )


def _pidfd_records(checks: list[dict]) -> None:
    """Require an original live pidfd to report exit without an inspection error."""
    require(len(checks) == PROCESS_CHECK_COUNT, "original pidfd did not retire")
    require(checks[0]["events"] == [], "original pidfd did not retire")
    require(
        any(mask & select.POLLIN for mask in checks[1]["events"]),
        "original pidfd did not retire",
    )
    require(
        not any(
            mask & (select.POLLERR | select.POLLNVAL) for mask in checks[1]["events"]
        ),
        "original pidfd did not retire",
    )


def _scope_identities(scopes: list[dict], name: str, prefix: str) -> None:
    """Require three exact original scopes with their final empty rechecks."""
    expected = [
        "/sys/fs/cgroup" + prefix + suffix
        for suffix in (f"/{name}.slice/{name}.service", f"/{name}.slice", "")
    ]
    require(
        [scope["path"] for scope in scopes] == expected, "different capability scopes"
    )
    for index, scope in enumerate(scopes):
        count = (
            PROCESS_CHECK_COUNT
            if index == len(expected) - 1
            else PROCESS_CHECK_COUNT + 1
        )
        _scope_records(scope, count)


def _scope_records(scope: dict, count: int) -> None:
    """Keep live, empty and original-name observations mutually consistent."""
    require(
        (type(scope["device"]), type(scope["inode"])) == (int, int),
        "missing original scope identity",
    )
    require(
        scope["device"] >= 0 and scope["inode"] > 0, "missing original scope identity"
    )
    checks = scope["checks"]
    require(len(checks) == count, "scope was never live or rechecked")
    require(
        set(checks[0]) == {"raw", "population"}, "scope was never live or rechecked"
    )
    live = checks[0]["raw"].splitlines()
    require(
        (checks[0]["population"], live.count("populated 1"), live.count("populated 0"))
        == ("populated", 1, 0),
        "scope was never live or rechecked",
    )
    require(all(_empty_read(check) for check in checks[1:]), "raw scope did not retire")
    _scope_names(scope, count)


def _empty_read(check: dict) -> bool:
    """Classify only raw empty population or the kernel ENODEV outcome.

    Returns
    -------
    bool
        False for unknown, conflicting or unreadable evidence.
    """
    if set(check) == {"errno", "population"}:
        return check == {"errno": errno.ENODEV, "population": "empty"}
    if set(check) != {"raw", "population"}:
        return False
    lines = check["raw"].splitlines()
    return (
        check["population"],
        lines.count("populated 0"),
        lines.count("populated 1"),
    ) == ("empty", 1, 0)


def _scope_names(scope: dict, count: int) -> None:
    """Allow an absent retired name while rejecting every observed replacement."""
    original = {"device": scope["device"], "inode": scope["inode"], "directory": True}
    named = scope["name_checks"]
    require(len(named) == count, "different live scope name")
    require(named[0] == original, "different live scope name")
    require(
        all(item in (original, {"absent": True}) for item in named[1:]),
        "different live scope name",
    )
