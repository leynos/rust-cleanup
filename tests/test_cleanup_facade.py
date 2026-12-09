"""Contracts for the historical ``rust_cleanup.cleanup`` import path.

The implementation was split into focused modules, but callers and scripts
still import the facade. These contracts keep every advertised name resolvable
and pointing at the implementation object it re-exports, so the compatibility
path cannot drift into a second, stale surface.
"""

import rust_cleanup.cleanup as facade
from rust_cleanup import cleanup_scan_roots
from rust_cleanup.diagnostics import CleanupOutcome


def test_every_advertised_facade_name_is_resolvable() -> None:
    """The historical path exposes the public surface it advertises."""
    missing = [name for name in facade.__all__ if not hasattr(facade, name)]

    assert not missing, f"facade names do not resolve: {missing}"


def test_the_facade_reexports_the_decomposed_implementations() -> None:
    """Facade names are the implementation objects, not copies that can drift."""
    assert facade.cleanup_scan_roots is cleanup_scan_roots, (
        "the facade re-exported a different sweep entry point"
    )
    assert facade.CleanupOutcome is CleanupOutcome, (
        "the facade re-exported a different outcome type"
    )
