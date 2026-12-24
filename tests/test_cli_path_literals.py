"""Pin that a scan path is always taken literally, never decoded as JSON.

Cyclopts decodes a value that looks like a JSON list into several arguments
when the target type is not a string, and ``Path`` is not. A directory named
``[cache]`` would then fail to parse, and one named ``["other"]`` would be
scanned as ``other``, which is a different directory the operator did not name.
Every other path-typed or repeatable option is held to the same rule here.
"""

import typing as typ
from pathlib import Path

import pytest

from rust_cleanup.cli_arguments import parse_arguments

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cli_support import Observed

JSON_LOOKALIKES = ("[cache]", '["other"]', '["a","b"]', "[1]", "[]")


@pytest.mark.parametrize("name", JSON_LOOKALIKES)
@pytest.mark.parametrize("separator", [(), ("--",)], ids=["plain", "after-dashes"])
def test_a_directory_named_like_a_json_list_is_scanned_as_named(
    invoke: cabc.Callable[..., Observed], name: str, separator: tuple[str, ...]
) -> None:
    """The directory with that exact name is scanned; a sibling is not."""
    Path(name).mkdir()

    seen = invoke(*separator, name)

    assert seen.status == 0, seen.stderr
    assert seen.roots == (name,), "the path was decoded instead of taken literally"


def test_a_decoded_sibling_is_not_scanned_instead(
    invoke: cabc.Callable[..., Observed],
) -> None:
    """``["other"]`` must not resolve to the existing ``other`` directory."""
    Path('["other"]').mkdir()

    seen = invoke('["other"]')

    assert seen.roots == ('["other"]',), "a different directory was scanned"


@pytest.mark.parametrize("name", JSON_LOOKALIKES)
def test_other_path_options_keep_json_lookalikes_literal(name: str) -> None:
    """``--config`` and ``--trust-output`` never decode their values."""
    parsed = parse_arguments(["--config", name, "--trust-output", name, "--", name])

    assert (parsed.config, parsed.trust_output, parsed.paths) == (
        Path(name),
        (name,),
        (Path(name),),
    ), "an option decoded its value as JSON"
