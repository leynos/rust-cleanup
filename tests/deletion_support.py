"""Deletion ports shared by the reclamation and sweep contracts.

Tests that exercise reclamation need a deletion port that records what the
reclaimer offered without touching the filesystem, and tests that exercise a
failed removal need one that raises. Keeping both beside the other test support
modules leaves ``conftest.py`` to isolation fixtures and run builders.
"""

import typing as typ

from rust_cleanup import CleanupError

if typ.TYPE_CHECKING:
    from pathlib import Path


class RecordingDeleter:
    """Record deletion attempts while leaving every target on disk.

    Attributes
    ----------
    deleted : list[Path]
        Directories passed to the deleter, in call order.
    """

    def __init__(self) -> None:
        """Start with no recorded deletions."""
        self.deleted: list[Path] = []

    def __call__(self, directory: Path, /) -> bool:
        """Record ``directory`` and report it as removed.

        Parameters
        ----------
        directory : Path
            Target directory appended to ``deleted``.

        Returns
        -------
        bool
            Always ``True``.
        """
        self.deleted.append(directory)
        return True


class FailingDeleter:
    """Fail every deletion the way an undeletable mount does."""

    def __init__(self, message: str = "disk on fire") -> None:
        """Fail with ``message`` as the raised error text.

        Parameters
        ----------
        message : str, default="disk on fire"
            Error text carried by every raised ``CleanupError``.
        """
        self.message = message
        self.deleted: list[Path] = []

    def __call__(self, directory: Path, /) -> bool:
        """Raise the configured failure for ``directory``.

        Parameters
        ----------
        directory : Path
            Target directory whose deletion was requested; unused.

        Raises
        ------
        CleanupError
            For every directory, carrying the configured message.
        """
        raise CleanupError(self.message)
