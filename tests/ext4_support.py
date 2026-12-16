"""Platform guards for contracts that need a generation-bearing identity.

The provenance record's strongest fact is the ext4 inode generation, which only
a Linux kernel with the ``name_to_handle_at`` binding can supply. Every suite
that depends on it shares these guards, so a platform without the binding skips
consistently rather than each suite inventing its own condition.
"""

import os
import shutil
import typing as typ

import pytest

from rust_cleanup import provenance_identity
from rust_cleanup.provenance_identity import EXT4_SUPER_MAGIC

if typ.TYPE_CHECKING:
    from pathlib import Path

_SUPPORTED = os.uname().sysname == "Linux" and provenance_identity._HANDLES is not None

# Skip a case when the kernel binding is unavailable.
requires_ext4 = pytest.mark.skipif(
    not _SUPPORTED, reason="the generation-bearing identity is unavailable here"
)

# Skip a case when Git is not installed.
requires_git = pytest.mark.skipif(
    shutil.which("git") is None, reason="git is required for the fallback"
)


def ext4_or_skip(path: Path) -> None:
    """Skip when ``path`` is not on a filesystem the adapter can identify.

    Parameters
    ----------
    path : pathlib.Path
        Directory whose filesystem must be ext4 for the case to be meaningful.
    """
    if provenance_identity._filesystem_type(path) != EXT4_SUPER_MAGIC:
        pytest.skip("the test directory is not on ext4")
