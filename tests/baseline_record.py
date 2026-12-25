"""Read the baseline record, and append an observation to it."""

import json
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


def read(path: Path) -> dict[str, typ.Any]:
    """Read the record.

    Returns
    -------
    dict[str, typing.Any]
        The whole document, with its ``records`` list.
    """
    return json.loads(path.read_text("utf-8"))


def append(path: Path, record: dict[str, typ.Any], entry: dict[str, typ.Any]) -> None:
    """Add ``entry`` to a record read from ``path``, and write it back."""
    record["records"].append(entry)
    path.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
