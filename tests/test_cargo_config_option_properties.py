"""Property: ``--config`` keeps Cargo's precedence and never narrows a lease."""

import dataclasses
import tempfile
from pathlib import Path

from cargo_resolution_support import cargo_environment, make_workspace, write_config
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories

_NAMES = st.sampled_from(["a", "b", "nested/a", "target"])
_OPTIONAL = st.none() | _NAMES


@dataclasses.dataclass(frozen=True, slots=True)
class _Sources:
    """The directory each source of one invocation names, if it names one."""

    option: str | None
    strong: str | None
    given: list[str]
    weak: str | None
    configured: str | None

    def variables(self) -> dict[str, str]:
        """Return the directory variables that are set.

        Returns
        -------
        dict[str, str]
            Name and value pairs.
        """
        named = {
            "CARGO_TARGET_DIR": self.strong,
            "CARGO_BUILD_TARGET_DIR": self.weak,
        }
        return {name: value for name, value in named.items() if value is not None}

    def plain_words(self) -> list[str]:
        """Return the command line without ``--config``.

        Returns
        -------
        list[str]
            Command words.
        """
        words = ["cargo", "build"]
        return words if self.option is None else [*words, "--target-dir", self.option]

    def words(self) -> list[str]:
        """Return the command line with every ``--config``.

        Returns
        -------
        list[str]
            Command words.
        """
        words = self.plain_words()
        for value in self.given:
            words += ["--config", f"build.target-dir='{value}'"]
        return words

    def winner(self) -> str:
        """Return the directory Cargo's order selects.

        Returns
        -------
        str
            The first source that names one.
        """
        given_last = self.given[-1] if self.given else None
        ranked = (self.option, self.strong, given_last, self.weak, self.configured)
        return next((value for value in ranked if value is not None), "target")


@given(
    sources=st.builds(
        _Sources,
        option=_OPTIONAL,
        strong=_OPTIONAL,
        given=st.lists(_NAMES, max_size=3),
        weak=_OPTIONAL,
        configured=_OPTIONAL,
    )
)
@settings(max_examples=60, deadline=None)
def test_the_highest_source_wins_and_nothing_is_dropped(sources: _Sources) -> None:
    """Compare the resolver with Cargo's order over any mix of sources."""
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        workspace = make_workspace(root / "ws")
        if sources.configured is not None:
            write_config(workspace, f"build.target-dir = '{sources.configured}'\n")
        environment = cargo_environment(root, **sources.variables())
        words = sources.words()

        directories = resolve_build_directories(workspace, words, environment)
        units = build_lease_units(workspace, words, environment)
        plain = build_lease_units(workspace, sources.plain_words(), environment)

        assert directories.target_dir == workspace / sources.winner(), "precedence"
        assert set(plain) <= set(units), "--config narrowed the lease"
