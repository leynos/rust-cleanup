"""Join hosted provenance and closed fixture identities without starting work.

The credentialed workflow fetches public metadata before fixture commands;
independent acceptance fetches it again. Pure source, marker, controller and
watcher checks share this lane's fixed contract. OS observations belong in the
pre-creation helper; these predicates grant no execution or retirement.
"""

import base64
import hashlib
import re
import stat
from pathlib import PurePosixPath

from installed_contract import require

CONTROLLER_CHECK_COUNT = 2
COMMAND_VERSION = 2
CONFIG_LIMIT = 65536

REPOSITORY = "leynos/rust-cleanup"
LABEL = "qualification:capability-only"
WORKFLOW = ".github/workflows/installed-cargo.yml"


def verify(source: str, hosting: dict, metadata: dict, workflow: bytes) -> dict:
    """Match candidate, executing workflow, single job and explicit selection.

    Returns
    -------
    dict
        The exact job reference. Every conflicting fact refuses before account
        creation; this still grants no compiler admission.
    """
    require(
        set(metadata) == {"run", "jobs", "pr", "commit", "workflow"},
        "capability API shape",
    )
    require(hosting["repository"] == REPOSITORY, "wrong capability repository")
    _numbers(hosting)
    _run(source, hosting, metadata["run"])
    require(
        metadata["commit"]["sha"] == hosting["workflow_sha"],
        "wrong executing workflow commit",
    )
    if hosting["event"] == "pull_request":
        _pr(source, hosting, metadata["run"], metadata["pr"])
        require(
            [parent["sha"] for parent in metadata["commit"]["parents"]]
            == [hosting["base"], source],
            "wrong executing workflow parents",
        )
    else:
        _dispatch(source, hosting, metadata)
    _blob(metadata["workflow"], workflow)
    return _job(source, hosting, metadata["jobs"])


def _numbers(hosting: dict) -> None:
    """Refuse zero, overflowing or non-ASCII run/attempt identifiers."""
    for name in ("run_id", "attempt"):
        require(
            re.fullmatch(r"[0-9]{1,20}", hosting[name]) is not None
            and 0 < int(hosting[name]) < 2**64,
            "invalid capability run identity",
        )


def _run(source: str, hosting: dict, run: dict) -> None:
    """Bind the API run to this public source repository and attempt."""
    expected = {
        "id": int(hosting["run_id"]),
        "run_attempt": int(hosting["attempt"]),
        "head_sha": source,
        "event": hosting["event"],
        "path": WORKFLOW,
    }
    require(
        {key: run[key] for key in expected} == expected, "conflicting capability run"
    )
    require(
        (run["repository"]["full_name"], run["head_repository"]["full_name"])
        == (REPOSITORY, REPOSITORY),
        "conflicting capability run",
    )
    require(run["repository"]["private"] is False, "conflicting capability run")


def _pr(source: str, hosting: dict, run: dict, pr: dict) -> None:
    """Require the current selected owner PR, exact merge ref and both parents."""
    require(
        type(pr["number"]) is int and pr["number"] > 0, "invalid capability PR identity"
    )
    expected = ("open", "leynos", source, hosting["base"], REPOSITORY, REPOSITORY)
    actual = (
        pr["state"],
        pr["user"]["login"],
        pr["head"]["sha"],
        pr["base"]["sha"],
        pr["head"]["repo"]["full_name"],
        pr["base"]["repo"]["full_name"],
    )
    require(actual == expected, "capability PR is not explicitly selected")
    require(
        LABEL in [item["name"] for item in pr["labels"]],
        "capability PR is not explicitly selected",
    )
    expected_ref = f"{REPOSITORY}/{WORKFLOW}@refs/pull/{pr['number']}/merge"
    require(
        (hosting["workflow_ref"], [item["number"] for item in run["pull_requests"]])
        == (expected_ref, [pr["number"]]),
        "different capability workflow ref",
    )


def _dispatch(source: str, hosting: dict, metadata: dict) -> None:
    """Dispatch is supported only for the exact executing source branch."""
    require(
        (hosting["event"], metadata["pr"], hosting["workflow_sha"], hosting["base"])
        == ("workflow_dispatch", None, source, None),
        "unsupported capability selection",
    )
    require(
        hosting["workflow_ref"].startswith(f"{REPOSITORY}/{WORKFLOW}@refs/heads/")
        and metadata["run"]["pull_requests"] == [],
        "different dispatch workflow ref",
    )


def _blob(payload: dict, workflow: bytes) -> None:
    """Require the API's Git object to contain the exact committed workflow bytes."""
    require(payload["encoding"] == "base64", "unknown workflow encoding")
    decoded = base64.b64decode("".join(payload["content"].split()), validate=True)
    # This is Git object-format interoperability; byte equality is mandatory.
    digest = hashlib.sha1(
        b"blob " + str(len(decoded)).encode() + b"\0" + decoded, usedforsecurity=False
    ).hexdigest()
    require(
        (decoded, payload["sha"]) == (workflow, digest),
        "different executing workflow bytes",
    )


def _job(source: str, hosting: dict, jobs: dict) -> dict:
    """Admit only this attempt's single ordinary hosted job.

    Returns
    -------
    dict
        Actual job and runner identity, never a resource grant.
    """
    require(
        len(jobs["jobs"]) == 1 and jobs["total_count"] == 1, "ambiguous capability job"
    )
    job = jobs["jobs"][0]
    expected = {
        "name": "installed-recovery",
        "run_id": int(hosting["run_id"]),
        "run_attempt": int(hosting["attempt"]),
        "head_sha": source,
        "labels": ["ubuntu-24.04"],
        "runner_group_name": "GitHub Actions",
    }
    require(
        {key: job[key] for key in expected} == expected, "unsupported capability runner"
    )
    require(
        job["runner_name"].startswith("GitHub Actions "),
        "unsupported capability runner",
    )
    require(type(job["id"]) is int and job["id"] > 0, "unsupported capability runner")
    return {"job": job["id"], "runner": job["runner_name"], "mode": "capability"}


SKELETON = PurePosixPath("tests/fixtures/managed-capability/home-skeleton")

MARKER = ".rust-cleanup-capability"

CONTENT = b"rust-cleanup capability skeleton 1\n"

PACKAGE = r"1:4\.13\+dfsg1-4ubuntu3(?:\.[0-9]+)?"

HOOKS = ("/etc/shadow-maint/useradd-pre.d", "/etc/shadow-maint/useradd-post.d")

STAT_FIELDS = {
    "device",
    "inode",
    "uid",
    "gid",
    "mode",
    "kind",
    "links",
    "size",
    "ctime_ns",
    "mtime_ns",
}


def marker_identity(info: dict, uid: int, gid: int | None) -> None:
    """Refuse links, foreign owners, unsafe modes and oversized marker files."""
    require(
        all(type(info[key]) is int for key in STAT_FIELDS),
        "noninteger fixture marker identity",
    )
    require(
        (
            info["kind"],
            info["uid"],
            info["links"],
            info["size"],
            info["mode"] in {0o444, 0o644},
        )
        == (stat.S_IFREG, uid, 1, len(CONTENT), True),
        "unsafe fixture marker identity",
    )
    require(
        info["device"] >= 0 and info["inode"] > 0, "invalid fixture marker identity"
    )
    require(gid is None or info["gid"] == gid, "different fixture marker group")


def controller_record(observed: dict) -> None:
    """Refuse competing threads, children, reapers or unavailable observations."""
    require(
        set(observed) == {"pid", "python_threads", "tasks", "children", "sigchld"},
        "unknown controller fields",
    )
    require(
        tuple(type(observed[key]) for key in ("pid", "python_threads", "sigchld"))
        == (int, int, int),
        "noninteger fixture controller evidence",
    )
    require(observed["pid"] > 0, "invalid fixture controller PID")
    require(
        all(type(item) is int for item in observed["tasks"]),
        "noninteger native task identity",
    )
    require(
        (
            observed["python_threads"],
            observed["tasks"],
            observed["children"],
            observed["sigchld"],
        )
        == (1, [observed["pid"]], [], 0),
        "uncertified standalone fixture controller",
    )


def marker_record(value: dict, uid: int, gid: int | None = None) -> None:
    """Recheck recorded marker facts independently of a successful command exit."""
    directory, item = value["directory"], value["marker"]
    require(
        (set(value), set(directory), set(item))
        == (
            {"directory", "members", "marker", "attributes"},
            STAT_FIELDS,
            STAT_FIELDS | {"name", "sha256"},
        ),
        "unknown fixture marker fields",
    )
    require(
        all(type(directory[key]) is int for key in STAT_FIELDS),
        "noninteger directory evidence",
    )
    marker_identity(item, uid, gid)
    require(
        directory["device"] >= 0 and directory["inode"] > 0,
        "invalid fixture directory identity",
    )
    require(item["device"] == directory["device"], "foreign-device marker evidence")
    require(
        (
            directory["kind"],
            directory["uid"],
            directory["mode"] & 0o022,
            value["members"],
            value["attributes"],
            item["name"],
            item["sha256"],
        )
        == (
            stat.S_IFDIR,
            uid,
            0,
            [MARKER],
            "absent",
            MARKER,
            hashlib.sha256(CONTENT).hexdigest(),
        ),
        "different fixture marker evidence",
    )
    require(gid is None or directory["gid"] == gid, "different copied home group")
    if gid is not None:
        require(
            (directory["mode"] & 0o005, item["mode"] & 0o004) == (0o005, 0o004),
            "unavailable copied fixture evidence",
        )


def fixture_record(value: dict, uid: int, revision: str) -> None:
    """Recheck fixture source, controller and image facts without granting a lease."""
    require(
        set(value) == {"source", "audit", "controller_checks"},
        "unknown fixture source fields",
    )
    bound = value["source"]
    require(
        set(bound) == {"checkout", "skeleton", "source", "identity"},
        "unknown skeleton fields",
    )
    root = PurePosixPath(bound["checkout"])
    require(
        root.is_absolute()
        and ".." not in root.parts
        and bound["skeleton"] == str(root / SKELETON)
        and bound["source"] == revision,
        "different absolute fixture skeleton",
    )
    marker_record(bound["identity"], uid)
    checks = value["controller_checks"]
    require(
        len(checks) == CONTROLLER_CHECK_COUNT and checks[0] == checks[1],
        "missing fixture controller recheck",
    )
    for check in checks:
        controller_record(check)
    audit_record(value["audit"])


def audit_record(value: dict) -> None:
    """Require the bounded selected-image audit and no executable creation hooks."""
    require(
        set(value)
        == {"package", "binary_sha256", "configuration", "hooks", "boundary"},
        "unknown image audit fields",
    )
    require(
        re.fullmatch(PACKAGE, value["package"]), "unqualified account-creation package"
    )
    require(
        re.fullmatch(r"[0-9a-f]{64}", value["binary_sha256"]),
        "unknown account tool bytes",
    )
    configuration_record(value["configuration"])
    require(set(value["hooks"]) == set(HOOKS), "missing account hook observation")
    require(
        all(state in {"absent", "empty"} for state in value["hooks"].values()),
        "unknown account-creation hooks",
    )
    require(
        value["boundary"] == "admitted disposable VM only", "unadmitted account effects"
    )


def watcher_record(value: dict) -> None:
    """Require the actual pre-spawn check's closed pidfd-watcher observation."""
    require(type(value["version"]) is int, "noninteger child-watcher version")
    require(
        value
        == {
            "version": 1,
            "loop": "asyncio.unix_events._UnixSelectorEventLoop",
            "watcher": "asyncio.unix_events._PidfdChildWatcher",
        },
        "unknown creation child watcher",
    )


def configuration_record(value: dict) -> None:
    """Keep the public account-policy snapshot bounded and free of extra commands."""
    require(
        set(value) == {"/etc/default/useradd", "/etc/login.defs"},
        "missing account-creation configuration",
    )
    require(
        all(
            isinstance(text, str) and len(text.encode()) <= CONFIG_LIMIT
            for text in value.values()
        ),
        "unbounded account configuration",
    )
    require(
        all(
            not re.search(r"^\s*USERADD_CMD(?:\s|=)", text, re.MULTILINE)
            for text in value.values()
        ),
        "unexpected account-creation command",
    )
