"""Decode local receipt files for the receipt and workflow suites.

Both suites assert against the same on-disk receipt format, so the decoder
lives here rather than being copied into each test module.
"""

import json
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


def decode_receipts(directory: Path) -> list[dict[str, object]]:
    """Decode every receipt line below ``directory``.

    Parameters
    ----------
    directory : pathlib.Path
        Directory holding one ``.jsonl`` receipt file per sweep.

    Returns
    -------
    list[dict[str, object]]
        Decoded receipt lines in file order.
    """
    records: list[dict[str, object]] = []
    for path in sorted(directory.glob("*.jsonl")):
        records.extend(
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line
        )
    return records
