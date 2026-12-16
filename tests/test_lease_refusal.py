"""End-to-end contracts for the launcher's refusal marker.

A caller that passes ``--refusal-fd`` with a pipe's write end learns which
class of refusal stopped the launch, so it can tell a launcher refusal from a
workload that exited with the same status. Each case starts a real launcher
process, so the observable line, the status, and the absence of the workload
are asserted from the outside.
"""

import pytest
from lease_support import make_unit
from refusal_support import (
    Bench,
    LauncherRun,
    exclusive_holder,
    faulty_program,
    state_registry,
)

from rust_cleanup.lease_marker import MARKER_NAME
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

REFUSED = 2
ALIAS = "build --target-dir /cache/ci/target"


def _assert_refused(run: LauncherRun, line: bytes, bench: Bench) -> None:
    """Assert one refusal: status 2, the exact line, and no workload."""
    assert run.status == REFUSED, run.stderr
    assert run.pipe == line, "the refusal class was not reported exactly once"
    assert not bench.sentinel.exists(), "the workload started despite the refusal"


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(
            ("--", "cargo", "build", "--config", "build.target-dir=elsewhere"),
            id="config-override",
        ),
        pytest.param(("--", "setsid", "cargo", "build"), id="hidden-cargo"),
        pytest.param(("--", "cargo", "ci"), id="environment-alias"),
    ],
)
def test_an_unresolved_invocation_reports_unresolved(
    bench: Bench, arguments: tuple[str, ...]
) -> None:
    """Resolution refusals say ``unresolved`` and never start the workload."""
    environment = bench.with_variables(CARGO_ALIAS_CI=ALIAS)

    run = bench.run(arguments, environment=environment)

    _assert_refused(run, b"unresolved\n", bench)


def test_a_configured_alias_reports_unresolved(bench: Bench) -> None:
    """An ``[alias]`` table that names an output override is unresolved."""
    config = bench.workspace / ".cargo"
    config.mkdir()
    (config / "config.toml").write_text(f'[alias]\nci = "{ALIAS}"\n', encoding="utf-8")

    run = bench.run(("--", "cargo", "ci"))

    _assert_refused(run, b"unresolved\n", bench)


def test_a_missing_manifest_reports_unresolved(bench: Bench) -> None:
    """A Cargo build with no manifest or target to anchor it is unresolved."""
    empty = bench.root / "empty"
    empty.mkdir()
    environment = dict(bench.environment)
    del environment["CARGO_TARGET_DIR"]

    run = bench.run(("--", "cargo", "build"), cwd=empty, environment=environment)

    _assert_refused(run, b"unresolved\n", bench)


def test_an_incompatible_registry_reports_registry_unavailable(bench: Bench) -> None:
    """A registry written by another version is unavailable, not busy."""
    registry = state_registry(bench.root)
    registry.mkdir(parents=True, mode=0o700)
    registry.chmod(0o700)
    (registry / MARKER_NAME).write_text("another version\n", encoding="utf-8")

    run = bench.run(("--", "cargo", "build"))

    _assert_refused(run, b"registry-unavailable\n", bench)


def test_a_busy_tree_reports_busy(bench: Bench) -> None:
    """A real exclusive holder with ``--no-wait`` is reported as busy."""
    with exclusive_holder(bench):
        run = bench.run(("--no-wait", "--", "cargo", "build"))

    _assert_refused(run, b"busy\n", bench)


def test_a_change_after_acquisition_reports_environment_changed(
    bench: Bench,
) -> None:
    """Cargo configuration changed after the first lease is a changed set."""
    # An explicit target variable would outrank the configuration file the
    # fault rewrites, so the run must resolve the target from configuration.
    environment = bench.with_variables(REFUSAL_FAULT="reconfigure")
    del environment["CARGO_TARGET_DIR"]

    run = bench.run(
        ("--", "cargo", "build"), program=faulty_program(), environment=environment
    )

    _assert_refused(run, b"environment-changed\n", bench)


def test_a_new_lease_that_cannot_be_handed_over_reports_descriptor_handoff(
    bench: Bench,
) -> None:
    """A newly acquired lock that cannot be made inheritable is refused."""
    run = bench.run(
        ("--", "cargo", "build"),
        program=faulty_program(),
        environment=bench.with_variables(REFUSAL_FAULT="new-descriptor"),
    )

    _assert_refused(run, b"descriptor-handoff\n", bench)


def test_an_inherited_lease_that_cannot_be_handed_over_reports_descriptor_handoff(
    bench: Bench,
) -> None:
    """A valid inherited lock that cannot be made inheritable is refused."""
    registry = LeaseRegistry(state_registry(bench.root))
    status, outer = registry.acquire_shared(make_unit(bench.root, "outer"))
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the unit"
    assert outer is not None, "an acquired lease returned no holder"
    try:
        run = bench.run(
            ("--", "cargo", "build"),
            program=faulty_program(),
            extra_fds=(outer.descriptor,),
            environment=bench.with_variables(
                REFUSAL_FAULT="inherited-descriptor",
                RUST_CLEANUP_LEASE_FDS=str(outer.descriptor),
            ),
        )
    finally:
        outer.release()

    _assert_refused(run, b"descriptor-handoff\n", bench)


def test_the_marker_classes_are_the_documented_bounded_set() -> None:
    """Every class is plain ASCII and fits one atomic pipe write."""
    from rust_cleanup.lease_refusal import RefusalClass

    values = sorted(member.value for member in RefusalClass)

    assert values == [
        "busy",
        "descriptor-handoff",
        "environment-changed",
        "registry-unavailable",
        "unresolved",
    ], "the refusal classes drifted from the documented set"
    assert all(len(f"{value}\n".encode("ascii")) <= 21 for value in values), (
        "a marker exceeds the bounded line length"
    )
