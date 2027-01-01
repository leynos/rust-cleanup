"""Contract check: a scheduled run that fails must not fail unseen.

Nobody watches a scheduled run as they watch a pull request, so every workflow
with a schedule has a ``report-failure`` job that waits for all its other jobs.
``test_mutation_workflow`` checks what the mutation run itself does.
"""

import typing as typ
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"
ACTION = "leynos/shared-actions/.github/actions/report-scheduled-failure@"
# The whole condition, since a part of it says nothing about when the job runs.
# ``always()`` lets it run after a failure; the rest keeps it from a pull
# request, a manual run and a run that passed.
CONDITION = "${{{{ always() && github.event_name == 'schedule' && {results} }}}}"
FAILED = "contains(needs.*.result, 'failure')"
CANCELLED = "contains(needs.*.result, 'cancelled')"


def _scheduled() -> dict[str, dict[str, typ.Any]]:
    """Load the jobs of each workflow that runs on a schedule.

    Returns
    -------
    dict[str, dict[str, Any]]
        Jobs by file stem. YAML reads a bare ``on`` key as ``True``.
    """
    documents = {
        path.stem: yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in sorted(WORKFLOWS.glob("*.yml"))
    }
    return {
        name: document["jobs"]
        for name, document in documents.items()
        if "schedule" in (document.get("on") or document[True])
    }


SCHEDULED = _scheduled()


def test_the_scheduled_workflows_are_found() -> None:
    """An empty search would make the check below pass without checking."""
    assert {"audit", "cargo-witness", "mutation-testing"} <= SCHEDULED.keys(), (
        "the search must find the workflows known to have a schedule"
    )


@pytest.mark.parametrize("name", sorted(SCHEDULED))
def test_a_scheduled_workflow_reports_any_failed_job(name: str) -> None:
    """The report job waits for every other job and may write the issue."""
    jobs = dict(SCHEDULED[name])
    report = jobs.pop("report-failure", None)
    assert report is not None, f"{name} has a schedule but reports no failure"
    assert set(report["needs"]) == jobs.keys(), "an unlisted job fails unseen"
    # GitHub cancels a job that reaches its own time limit.
    is_limited = any("timeout-minutes" in job for job in jobs.values())
    results = f"({FAILED} || {CANCELLED})" if is_limited else FAILED
    assert " ".join(report["if"].split()) == CONDITION.format(results=results), (
        "it must run when a scheduled job failed or hit its limit, and only then"
    )
    assert report["concurrency"] == {
        "group": f"report-failure-{name}",
        "cancel-in-progress": False,
    }, "a later report must wait for the one before it"
    assert report["permissions"] == {"issues": "write"}, "it writes only the issue"
    (step,) = report["steps"]
    assert step["uses"].startswith(ACTION), "the shared action writes the issue"
    assert step["with"] == {
        "lane": name,
        "needs": "${{ toJSON(needs) }}",
        **({"include-cancelled": "true"} if is_limited else {}),
    }, "the action must be told of this workflow, its results and cancelled jobs"
