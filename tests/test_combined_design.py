"""Drift checks of the policy file and design section 11 against the contracts.

The worked cases are checked in ``test_combined_contracts.py``.
"""

import re
import tomllib
from pathlib import Path

import pytest

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.config import ConfigError
from rust_cleanup.config_loading import load_config

DOCS = Path(__file__).parents[1] / "docs"
POLICY_TEXT = (DOCS / "design/artefact-policy-proposal.toml").read_text("utf-8")
DESIGN = (DOCS / "design-doc.md").read_text("utf-8")


def test_policy_file_shows_the_contract_defaults(tmp_path: Path) -> None:
    """The proposed settings match the types and are still not accepted."""
    policy = contracts.DEFAULT_ARTEFACT_POLICY
    table = tomllib.loads(POLICY_TEXT)["cleanup"]["artefacts"]
    default_line = f'# stale_after = "{policy.stale_after_days}d"'
    snippet = DESIGN.split("### 11.3.")[1].split("```toml\n")[1].split("```")[0]

    assert table == {"enabled": policy.enabled}, "policy file differs"
    assert default_line in POLICY_TEXT, "policy file shows another default"
    assert default_line in snippet, "design shows another default"
    assert tomllib.loads(snippet)["cleanup"]["artefacts"] == table, "snippet"
    config = tmp_path / "config.toml"
    config.write_text(POLICY_TEXT, "utf-8")
    with pytest.raises(ConfigError):
        load_config(config)


def _codes(text: str) -> set[str]:
    """Return the backticked words of ``text``.

    Returns
    -------
    set[str]
        The codes the passage names.
    """
    return set(re.findall(r"`([^`]+)`", text))


def _passage(start: str, end: str) -> str:
    """Return the design section 11 text between two markers, on one line.

    Returns
    -------
    str
        The passage after ``start`` and before ``end``.
    """
    section = DESIGN.split("\n## 11.")[1].split("\n## 12.")[0]
    flat = " ".join(section.split())
    return flat.split(start, 1)[1].split(end, 1)[0]


def test_design_defines_the_same_guard_results_and_atime_classes() -> None:
    """The defining passages and the enums name the same tokens."""
    results = _passage("Introduce an explicit", "profile guard result")
    classes = _passage("The result is:", "Human-readable output")
    listed = set(re.findall(r"- `([a-z]+)` (?:when|otherwise|\()", classes))

    assert _codes(results) == {result.value for result in vocabulary.GuardResult}, (
        "guard results differ"
    )
    assert listed == {item.value for item in vocabulary.AtimeClass}, "atime classes"


def test_design_defines_the_same_preservation_reasons() -> None:
    """A code in either the design's lists or the enum alone is a failure."""
    atime = _passage("The reason codes are", "`nodiratime`")
    others = _passage("the reasons are:", "Retain the current exit-status")
    enum = {reason.value for reason in vocabulary.PreservationReason}

    assert _codes(atime) | _codes(others) == enum, "preservation reasons differ"


def _batch_bounds(passage: str) -> tuple[float, float]:
    """Read the group and time bounds a passage states.

    Returns
    -------
    tuple[float, float]
        The whole numbers before ``groups`` and ``seconds``.
    """
    (groups,) = re.findall(r"([\d.,]+) groups", passage)
    (seconds,) = re.findall(r"([\d.,]+) seconds", passage)
    return float(groups.replace(",", "")), float(seconds.replace(",", ""))


def test_design_states_the_batch_bounds() -> None:
    """Design section 11 states both batch bounds."""
    stated = _batch_bounds(_passage("The batch bounds are", "checked only between"))

    bounds = (contracts.BATCH_MAX_GROUPS, contracts.BATCH_MAX_HOLD_SECONDS)
    assert stated == bounds, "batch bounds differ"


def test_batch_bounds_are_read_as_whole_numbers() -> None:
    """A bound that only ends in the right digits is a different bound."""
    assert _batch_bounds("1512 groups and 15 seconds,") == (1512, 15), "digits lost"
    assert _batch_bounds("1,512 groups and 0.5 seconds,") == (1512, 0.5), "separators"
