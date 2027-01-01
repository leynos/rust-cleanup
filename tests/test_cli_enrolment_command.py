"""Resolving a sweep request writes nothing; enrolment is its own command."""

import typing as typ

import pytest

from rust_cleanup import cli
from rust_cleanup.cli_arguments import parse_arguments
from rust_cleanup.provenance_store import default_provenance_path
from tests.ext4_support import ext4_or_skip

if typ.TYPE_CHECKING:
    from pathlib import Path


def _records() -> list[Path]:
    """List whatever the provenance store holds.

    Returns
    -------
    list[pathlib.Path]
        Files at or below the store's default location.
    """
    store = default_provenance_path()
    return [path for path in (store, *store.rglob("*")) if path.is_file()]


@pytest.mark.usefixtures("isolate_xdg")
def test_resolving_a_request_writes_no_provenance_record(tmp_path: Path) -> None:
    """The query reads the configuration and chooses the roots, no more."""
    args = parse_arguments([str(tmp_path)])

    _, selection = cli._resolve_request(args, (tmp_path,))

    assert selection.roots == (tmp_path,), "the request was not resolved"
    assert not _records(), "resolution wrote a provenance record"


@pytest.mark.usefixtures("isolate_xdg")
def test_trust_output_records_through_the_enrolment_command(tmp_path: Path) -> None:
    """The command writes the record and never resolves a sweep."""
    output = tmp_path / "output"
    output.mkdir()
    ext4_or_skip(output)
    assert not _records(), "the store must start empty"

    assert cli.main(["--trust-output", str(output)]) == 0, "enrolment failed"

    assert _records(), "enrolment recorded nothing"
