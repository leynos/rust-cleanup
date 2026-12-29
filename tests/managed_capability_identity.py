"""Join the selected capability attempt to actual hosted workflow metadata.

The credentialed workflow step fetches public records before clean fixture
commands. Independent acceptance fetches them again; environment flags alone
never authenticate a VM. These helpers own only the fixed capability lane.
"""

import base64
import hashlib
import re

from installed_contract import require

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
