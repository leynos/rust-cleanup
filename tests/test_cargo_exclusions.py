"""Contracts for workspace exclusion matching.

Cargo matches exclusion entries as workspace-relative path prefixes and gives
literal member entries precedence. These cases pin both rules alongside the
glob-member limitation.
"""

import typing as typ

import pytest
from cargo_resolution_support import cargo_environment, make_workspace

from rust_cleanup.cargo_dirs import resolve_build_directories

if typ.TYPE_CHECKING:
    from pathlib import Path


class ExclusionCase(typ.NamedTuple):
    """One workspace-exclusion arrangement and the target owner it selects.

    Attributes
    ----------
    members : str
        TOML array literal for the workspace's ``members`` key.
    exclude : str
        TOML array literal for the workspace's ``exclude`` key.
    package : str
        Workspace-relative path of the package under test.
    is_standalone : bool
        Whether the package keeps its own target instead of the workspace's.
    """

    members: str
    exclude: str
    package: str
    is_standalone: bool


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            ExclusionCase(
                "[]",
                '["tools/standalone"]',
                "tools/standalone",
                is_standalone=True,
            ),
            id="excluded",
        ),
        pytest.param(
            ExclusionCase(
                '["tools/demo"]',
                '["demo"]',
                "tools/demo",
                is_standalone=False,
            ),
            id="relative-not-matched",
        ),
        pytest.param(
            ExclusionCase(
                '["tools/demo"]',
                '["tools"]',
                "tools/demo",
                is_standalone=False,
            ),
            id="explicit-member-wins",
        ),
        pytest.param(
            ExclusionCase(
                "[]",
                '["tools"]',
                "tools/demo",
                is_standalone=True,
            ),
            id="prefix-excluded",
        ),
        pytest.param(
            ExclusionCase(
                '["demo"]',
                '["tools"]',
                "tools/demo",
                is_standalone=True,
            ),
            id="unanchored-member-does-not-win",
        ),
        pytest.param(
            ExclusionCase(
                '["crates/*"]',
                '["crates/foo"]',
                "crates/foo",
                is_standalone=True,
            ),
            id="glob-member-does-not-win",
        ),
    ],
)
def test_workspace_exclusions_match_workspace_relative_paths(
    tmp_path: Path, case: ExclusionCase
) -> None:
    """An exclusion matches the relative path Cargo uses, not a basename."""
    workspace = make_workspace(tmp_path / "ws")
    (workspace / "Cargo.toml").write_text(
        f"[workspace]\nmembers = {case.members}\nexclude = {case.exclude}\n",
        encoding="utf-8",
    )
    member = workspace / case.package
    member.mkdir(parents=True)
    (member / "Cargo.toml").write_text(
        '[package]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
    )

    expected = member / "target" if case.is_standalone else workspace / "target"
    assert directories.target_dir == expected, (
        "the workspace exclusion did not follow Cargo's relative-path rule"
    )
