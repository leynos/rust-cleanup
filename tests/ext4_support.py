"""Platform guards for contracts that need a generation-bearing identity.

The provenance record's strongest fact is the ext4 inode generation, which only
a Linux kernel with the ``name_to_handle_at`` binding can supply. Every suite
that depends on it shares these guards, so a platform without the binding skips
consistently rather than each suite inventing its own condition.

Loading the binding is not the same as being able to use it: a sandbox or a
seccomp policy can refuse ``name_to_handle_at`` at runtime even though the
symbol resolves. ``ext4_or_skip`` therefore also proves the directory's identity
can actually be read, so a case that needs a record skips instead of failing
when the kernel says no.
"""

import os
import shutil
import typing as typ

import pytest

from rust_cleanup import provenance_identity
from rust_cleanup.provenance_identity import EXT4_SUPER_MAGIC, directory_identity

if typ.TYPE_CHECKING:
    from pathlib import Path

_SUPPORTED = (
    os.uname().sysname == "Linux" and provenance_identity._handles() is not None
)

# Skip a case when the kernel binding is unavailable.
requires_ext4 = pytest.mark.skipif(
    not _SUPPORTED, reason="the generation-bearing identity is unavailable here"
)

# Skip a case when Git is not installed.
requires_git = pytest.mark.skipif(
    shutil.which("git") is None, reason="git is required for the fallback"
)


def ext4_or_skip(path: Path) -> None:
    """Skip unless ``path`` has a readable generation-bearing identity.

    Both conditions are checked: the filesystem must be the ext family the
    adapter recognizes, and the kernel must actually return the directory's
    identity. The second check catches a sandbox or seccomp policy that refuses
    the query even though the binding loaded.

    Parameters
    ----------
    path : pathlib.Path
        Directory the case needs a readable identity for.
    """
    if provenance_identity._filesystem_type(path) != EXT4_SUPER_MAGIC:
        pytest.skip("the test directory is not on ext4")
    if directory_identity(path) is None:
        pytest.skip("the kernel refused the generation-bearing identity query")
