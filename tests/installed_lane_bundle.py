"""Verify a downloaded installed-lane packet against independent run identity.

The caller supplies the candidate and runtime from Git, and hosting facts from
the Actions API. Matching hashes alone do not establish runner ownership or
make the supplied metadata authoritative. This verifier starts no command and
never removes downloaded evidence.
"""

import hashlib
import json
import typing as typ

import installed_lane_evidence as evidence
import installed_lane_results as results
from installed_lane_output import BUNDLE_LIMIT, RECEIPT_LIMIT
from installed_wheel import require

if typ.TYPE_CHECKING:
    from pathlib import Path


def verify(directory: Path, expected: dict, committed: dict) -> dict:
    """Check the closed packet, then repeat its semantic acceptance conditions.

    Returns
    -------
    dict
        A downloaded-file receipt. For example, an added file or stale run
        attempt refuses even when all previously listed hashes still match.
    """
    manifest = json.loads(results.small(directory / "manifest.json", RECEIPT_LIMIT))
    expected_identity = {"source": expected["source"], "hosting": expected["hosting"]}
    require(manifest["identity"] == expected_identity, "wrong downloaded identity")
    names = set(evidence.FILES) | {"publication.json"}
    require(set(manifest["files"]) == names, "incomplete downloaded allowlist")
    require(
        {path.name for path in directory.iterdir()} == names | {"manifest.json"},
        "unexpected downloaded member",
    )
    payloads = {}
    total = 0
    for name in sorted(names):
        limit = evidence.FILES.get(name, RECEIPT_LIMIT)
        data = results.small(directory / name, limit)
        entry = manifest["files"][name]
        require(
            entry == {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()},
            "downloaded member mismatch: " + name,
        )
        payloads[name] = data
        total += len(data)
    require(
        total == manifest["total_bytes"]
        and total + (directory / "manifest.json").stat().st_size <= BUNDLE_LIMIT,
        "downloaded size mismatch",
    )
    return _semantics(payloads, expected_identity, expected["runtime"], committed)


def _semantics(
    payloads: dict[str, bytes], expected: dict, runtime: str, committed: dict
) -> dict:
    """Repeat semantic checks independently of the controller's success flag.

    Returns
    -------
    dict
        Exact source, runtime, archive and terminal-case evidence.
    """
    records = {
        name: json.loads(data)
        for name, data in payloads.items()
        if name.endswith(".json")
    }
    source = expected["source"]
    require(records["context.json"] == expected, "wrong downloaded context")
    for name in ("before-head.json", "after-head.json"):
        head = records[name]
        require(
            head == {"head": source, "base": expected["hosting"]["base"]},
            "changed live candidate",
        )
    for name in ("preflight.json", "execution-survey.json"):
        require(
            records[name]["source"] == source
            and records[name]["hosting"] == expected["hosting"],
            "wrong downloaded survey",
        )
    publication = records["publication.json"]
    require(
        publication["complete_local_packet"] is True
        and publication["missing_or_excluded"] == [],
        "incomplete downloaded publication",
    )
    subject_context = expected | {
        "archive": hashlib.sha256(payloads["candidate.whl"]).hexdigest()
    }
    _subject(records, subject_context, runtime, committed)
    for stem, limit in (("native", results.XML_LIMIT), ("controls", results.MIB)):
        results.junit_completion(
            payloads[stem + ".xml"], payloads[stem + ".xml.complete.json"], limit
        )
    outcome = records["result.json"]
    cases = results.terminals(payloads["native.xml"], outcome["pytest_status"])
    require(outcome["terminal_cases"] == cases, "changed downloaded case list")
    observed = results.observations(payloads["native.log"].decode())
    semantic = _controls(records, payloads)
    return {
        "source": source,
        "runtime": runtime,
        "wheel_sha256": outcome["wheel_sha256"],
        "hosting": expected["hosting"],
        "terminal_cases": cases,
        "observed_cases": len(observed),
        "semantic_controls": semantic,
        "bundle_verified": True,
    }


def _subject(records: dict, expected: dict, runtime: str, committed: dict) -> None:
    """Require original build inputs, archive and final installed-subject pins."""
    source = expected["source"]
    subject = records["subject.json"]
    require(
        {"pyproject.toml", "uv.lock", "README.md", "rust_cleanup/__init__.py"}
        <= committed.keys()
        and subject["committed_inputs"] == committed,
        "wrong downloaded build inputs",
    )
    outcome = records["result.json"]
    archive = expected["archive"]
    for record in (subject, outcome):
        require(
            record["source"] == source
            and record["runtime"] == runtime
            and record["wheel_sha256"] == archive,
            "wrong downloaded subject",
        )
    require(
        records["after-subject.json"]
        == {
            "matches_before": True,
            "source": source,
            "runtime": runtime,
            "wheel_pins": subject["wheel_pins"],
        },
        "changed downloaded subject",
    )
    require(
        outcome["status"] == "passed-local" and outcome["stage_removed"] is True,
        "unsuccessful downloaded result",
    )


def _controls(records: dict, payloads: dict[str, bytes]) -> list[str]:
    """Recheck seven semantic terminals and all four deliberate refusals.

    Returns
    -------
    list[str]
        Complete semantic identities, after actual-result and pin controls.
    """
    controls = records["controls.json"]
    semantic = results.semantic_controls(payloads["controls.xml"], controls["status"])
    require(controls["semantic_cases"] == semantic, "changed semantic controls")
    require(
        controls["pins"]
        == [
            {
                "control": "wrong-" + name,
                "specific_refusal": refusal,
                "cases_started": 0,
            }
            for name, refusal in (
                ("source", "wrong source pin"),
                ("runtime", "wrong runtime pin"),
                ("wheel", "wheel digest mismatch"),
            )
        ],
        "missing downloaded pin controls",
    )
    protocol = records["protocol-control.json"]
    require(
        protocol["control"] == "missing-actual-terminal"
        and "missing terminal case" in protocol["refusal"]
        and protocol["removed_name"] in results.EXPECTED,
        "missing downloaded terminal control",
    )
    return semantic
