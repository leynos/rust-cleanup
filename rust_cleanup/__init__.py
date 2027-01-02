"""Public facade for the rust-cleanup package.

The implementation lives in focused submodules: :mod:`rust_cleanup.cli`
provides the command-line entry point, :mod:`rust_cleanup.locking` serializes
overlapping invocations, and :mod:`rust_cleanup.sweep` coordinates discovery,
planning, and reclamation. This module re-exports the stable API those modules
and the compatibility facade expose.

:func:`cleanup_scan_roots` takes bare paths. A caller that chose them with
:func:`rust_cleanup.roots.select_scan_roots` must not sweep a selection whose
``inspection_failed`` is set.
"""

from rust_cleanup.cli import UNRESOLVED_PRESSURE_EXIT_STATUS, main
from rust_cleanup.config import CUTOFF_SECONDS
from rust_cleanup.diagnostics import CleanupOutcome
from rust_cleanup.discovery import (
    CACHEDIR_TAG,
    SKIP_DIRS,
    TARGET_DIR,
    is_cache_dir,
    newest_mtime,
    should_skip_dir,
)
from rust_cleanup.errors import CleanupError
from rust_cleanup.locking import advisory_lock
from rust_cleanup.removal import delete_directory
from rust_cleanup.run import CleanupRun
from rust_cleanup.sweep import cleanup_scan_roots

__all__ = [
    "CACHEDIR_TAG",
    "CUTOFF_SECONDS",
    "SKIP_DIRS",
    "TARGET_DIR",
    "UNRESOLVED_PRESSURE_EXIT_STATUS",
    "CleanupError",
    "CleanupOutcome",
    "CleanupRun",
    "advisory_lock",
    "cleanup_scan_roots",
    "delete_directory",
    "is_cache_dir",
    "main",
    "newest_mtime",
    "should_skip_dir",
]
