"""Each sign of an exit is seen, seen to be missing, or could not be read."""

from pathlib import Path
from unittest import mock

import proc_exit_support as support
import pytest

from rust_cleanup import exit_retry
from rust_cleanup.exit_retry import Sign
from rust_cleanup.proc_reader import KERNEL


@pytest.mark.parametrize(
    ("failure", "sign"),
    [
        (FileNotFoundError, Sign.LACKING),
        (PermissionError, Sign.UNREADABLE),
        (None, Sign.HELD),
    ],
    ids=["no-link", "refused", "linked"],
)
def test_only_a_missing_link_counts_as_lacking(
    tmp_path: Path, failure: type[OSError] | None, sign: Sign
) -> None:
    """A refused read says nothing, and the descriptor is closed either way."""
    process = support.write_exited(tmp_path)
    held = len(list(Path("/proc/self/fd").iterdir()))

    read_link = mock.Mock(side_effect=failure, return_value="/")
    reader = KERNEL._replace(read_link=read_link)

    assert exit_retry.cwd_link_sign(process, reader) is sign, "misread"
    assert len(list(Path("/proc/self/fd").iterdir())) == held, "left open"


@pytest.mark.parametrize(
    ("command_line", "statm", "sign"),
    [
        (b"", b"0 0 0 0 0 0 0\n", Sign.LACKING),
        (b"cargo\0", b"0 0 0 0 0 0 0\n", Sign.HELD),
        (b"", b"900 80 40 1 0 60 0\n", Sign.HELD),
        (b"", b"", Sign.UNREADABLE),
        (b"", None, Sign.UNREADABLE),
        (None, b"0 0 0 0 0 0 0\n", Sign.UNREADABLE),
        (b"", b"0 0 0\n", Sign.UNREADABLE),
        (b"", b"0 0 0 0 0 0 x\n", Sign.UNREADABLE),
    ],
    ids=[
        "gone",
        "has-arguments",
        "has-pages",
        "empty",
        "no-statm",
        "no-cmdline",
        "short",
        "not-counts",
    ],
)
def test_memory_is_lacking_only_on_both_signs(
    tmp_path: Path,
    command_line: bytes | None,
    statm: bytes | None,
    *,
    sign: Sign,
) -> None:
    """An empty command line and no pages; anything less is not evidence."""
    process = support.write_exited(tmp_path)
    for name, content in (("cmdline", command_line), ("statm", statm)):
        if content is None:
            (process / name).unlink(missing_ok=True)
        else:
            (process / name).write_bytes(content)
    held = len(list(Path("/proc/self/fd").iterdir()))

    assert exit_retry.memory_sign(process) is sign, "misread"
    assert len(list(Path("/proc/self/fd").iterdir())) == held, "left open"
