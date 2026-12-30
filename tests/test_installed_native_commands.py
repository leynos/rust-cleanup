"""Check exact native command and programme records before report acceptance.

Independent observation fixtures exercise installed_native_commands ordering,
version and identity refusals. Execution and validation share only the neutral
revision table; these synthetic controls never invoke native compilers.
"""

import installed_lane_results as lane
import pytest
from test_installed_lane_results import _observations, _stream


@pytest.mark.parametrize(
    "defect",
    [
        "sequence",
        "arguments",
        "missing-program",
        "changed-program",
        "wrong-host",
        "wrong-release",
        "wrong-commit",
    ],
)
def test_native_command_and_program_records_are_required(defect: str) -> None:
    """Equal command totals cannot conceal a lost workload or substituted tool."""
    rows = _observations()
    programs = [row for row in rows if "program" in row]
    match defect:
        case "sequence":
            commands = [row for row in rows if "argv" in row]
            commands[0]["argv"][1] = "check"
        case "arguments":
            next(row for row in rows if "argv" in row)["argv"].append(
                "--target-dir=/foreign"
            )
        case "missing-program":
            rows.remove(programs[0])
        case "changed-program":
            programs[0]["digest"] = "not-a-hash"
        case _:
            old, new = {
                "wrong-host": ("x86_64-unknown-linux-gnu", "foreign"),
                "wrong-release": ("release: 1.96.0", "release: 9.0.0"),
                "wrong-commit": ("commit-hash: 30a34c682", "commit-hash: 999999999"),
            }[defect]
            programs[0]["version"] = programs[0]["version"].replace(old, new)
    with pytest.raises(ValueError, match=r"Cargo command|programme"):
        lane.observations(_stream(rows))


@pytest.mark.parametrize("field", ["version", "digest"])
def test_valid_program_substitution_between_cases_is_rejected(field: str) -> None:
    """A second individually valid identity cannot qualify the same toolchain."""
    rows = _observations()
    programs = [row for row in rows if row.get("program") == "rustc"]
    # The sixth workspace case reuses 1.96.0 under the custom profile.
    if field == "digest":
        programs[5][field] = "e" * 64
    else:
        programs[5][field] = programs[5][field].replace("synthetic", "changed")
    with pytest.raises(ValueError, match="changed native programme identity"):
        lane.observations(_stream(rows))


def test_present_but_wrong_mount_provenance_is_not_redundant() -> None:
    """Programme identity alone cannot establish a valid per-case mount record."""
    rows = _observations()
    record = next(
        row["native_provenance"] for row in rows if "native_provenance" in row
    )
    record["mount"]["id"] = 99
    with pytest.raises(ValueError, match="wrong provenance mount"):
        lane.observations(_stream(rows))
