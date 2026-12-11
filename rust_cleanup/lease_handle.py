"""One acquired lease and the descriptor that keeps it alive.

The handle is deliberately tiny: closing its descriptor releases the kernel
lock only when the last holder closes, so no explicit unlock is needed or
safe. An optional release callback lets the registry drop read-only caches
that a local acquisition or release has made stale.
"""

import contextlib
import dataclasses
import os
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@dataclasses.dataclass(slots=True)
class Lease:
    """One acquired lease and the descriptor that keeps it alive.

    Attributes
    ----------
    descriptor : int
        Open file descriptor holding the ``flock``.
    unit : pathlib.Path
        Managed unit the lease covers.
    on_release : collections.abc.Callable[[], None] | None
        Callback invoked after this holder's descriptor closes.
    """

    descriptor: int
    unit: Path
    on_release: cabc.Callable[[], None] | None = None
    extra_descriptors: tuple[int, ...] = ()
    _released: bool = dataclasses.field(default=False)

    @property
    def descriptors(self) -> tuple[int, ...]:
        """Every descriptor that keeps this lease protected.

        Returns
        -------
        tuple[int, ...]
            The primary descriptor followed by any exact-path extras.
        """
        return (self.descriptor, *self.extra_descriptors)

    def release(self) -> None:
        """Close this holder's descriptor, releasing its lock when last closed.

        The descriptor belongs only to this acquisition, so closing it cannot
        release a shared lock another process legitimately holds.
        """
        if self._released:
            return
        self._released = True
        try:
            for descriptor in self.descriptors:
                # The descriptor number is released even when the kernel
                # reports a close error; one failure must not strand the rest.
                with contextlib.suppress(OSError):
                    os.close(descriptor)
        finally:
            if self.on_release is not None:
                self.on_release()

    def __enter__(self) -> Lease:
        """Return this already-acquired lease.

        Returns
        -------
        Lease
            This lease.
        """
        return self

    def __exit__(self, *_exc_info: object) -> None:
        """Release the lease however the guarded block ends."""
        self.release()
