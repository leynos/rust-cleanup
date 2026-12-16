"""Contracts for the historical ``rust_cleanup.cleanup`` import path.

The implementation was split into focused modules, but callers and scripts
still import the facade. These contracts keep every advertised name resolvable
and pointing at the implementation object it re-exports, so the compatibility
path cannot drift into a second, stale surface.
"""

import rust_cleanup
import rust_cleanup.cleanup as facade
from rust_cleanup import cleanup_scan_roots, discovery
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


def test_no_public_query_returns_a_bare_target_list() -> None:
    """The failure-dropping discovery helper stays removed.

    ``find_target_dirs`` returned ``DiscoveryScan.targets`` alone, so a caller
    could not tell a complete scan from one that failed part way. It was
    exported from the ``rust_cleanup`` package, the historical
    ``rust_cleanup.cleanup`` path, and the ``rust_cleanup.discovery`` module
    that defined it, so all three are checked. Pinning its absence keeps the
    lossy convenience form from returning without a deliberate decision and a
    matching documentation change.
    """
    for module in (rust_cleanup, facade, discovery):
        assert not hasattr(module, "find_target_dirs"), (
            f"{module.__name__} still exposes the failure-dropping query"
        )
    for module in (rust_cleanup, facade):
        assert "find_target_dirs" not in module.__all__, (
            f"{module.__name__} still advertises the failure-dropping query"
        )
