"""The artefact options of ``rust-cleanup``, run through the command.

Expected values are literals written from the precedence table of the 2.2.1
plan. Nothing here removes an artefact: this release cannot.
"""

import os
import time
import typing as typ
from unittest import mock

import pytest
import upstream_corpus_support as corpus

from rust_cleanup import CleanupOutcome, cli, sweep
from rust_cleanup.cargo_layout import CACHEDIR_TAG

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cli_support import Observed

_LONGEST = 2**1024 - 2**970 - 1
_ON = "--artefacts"
_OFF = "--no-artefacts"
_AGE = "--artefact-stale-after"


def _command(tmp_path: Path, body: str, *options: str) -> list[str]:
    """Write ``body`` as the configuration file and build the command line.

    Returns
    -------
    list[str]
        The arguments for a sweep of ``tmp_path`` with that file.
    """
    path = tmp_path / "config.toml"
    path.write_text(f"{body}\n", encoding="utf-8")
    return ["--config", str(path), *options, str(tmp_path)]


def _old_target(root: Path) -> Path:
    """Create a target that the sweep removes whole.

    Returns
    -------
    pathlib.Path
        The target directory.
    """
    target = root / "stale" / "target"
    target.mkdir(parents=True)
    (target / CACHEDIR_TAG).touch()
    built = target / "old.o"
    built.touch()
    old = time.time() - 30 * 86_400
    os.utime(built, (old, old))
    return target


def _policy_of(argv: cabc.Sequence[str]) -> tuple[bool, int]:
    """Run the command up to its sweep and report the artefact policy it used.

    Returns
    -------
    tuple[bool, int]
        Whether the strategy is enabled, and the age in days.
    """
    empty = CleanupOutcome(
        scanned=0, deleted=0, unresolved_pressure=False, filesystems=()
    )
    with mock.patch.object(cli, "cleanup_scan_roots", return_value=empty) as sweep:
        assert cli.main(list(argv)) == 0, "the command failed"
    policy = sweep.call_args.args[1].config.artefacts
    return policy.enabled, policy.stale_after_days


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    ("switches", "file_line", "enabled"),
    [
        ((), "", True),
        ((), "enabled = true", True),
        ((), "enabled = false", False),
        ((_ON,), "", True),
        ((_ON,), "enabled = true", True),
        ((_ON,), "enabled = false", True),
        ((_OFF,), "", False),
        ((_OFF,), "enabled = true", False),
        ((_OFF,), "enabled = false", False),
        ((f"{_ON}=true",), "enabled = false", True),
        ((f"{_OFF}=true",), "enabled = true", False),
        ((_ON, _ON), "enabled = false", True),
        ((f"{_ON}=true", _ON), "enabled = false", True),
        ((_OFF, _OFF), "enabled = true", False),
    ],
)
def test_the_switches_outrank_the_file(
    tmp_path: Path, switches: tuple[str, ...], file_line: str, *, enabled: bool
) -> None:
    """Each row of the table, from the command line through to the sweep."""
    body = f"[cleanup.artefacts]\n{file_line}"

    used = _policy_of(_command(tmp_path, body, *switches))

    assert used == (enabled, 2), f"{switches} over {file_line!r}"


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    ("option", "file_line", "days"),
    [
        ((), "", 2),
        ((), 'stale_after = "3d"', 3),
        (("--artefact-stale-after", "7d"), "", 7),
        (("--artefact-stale-after=7d",), 'stale_after = "3d"', 7),
        ((_AGE, "9d", f"{_AGE}=4d"), 'stale_after = "3d"', 4),
    ],
)
def test_the_age_option_outranks_the_file_and_enables_nothing(
    tmp_path: Path, option: tuple[str, ...], file_line: str, days: int
) -> None:
    """The age is resolved on its own, even while the strategy is off."""
    body = f"[cleanup.artefacts]\nenabled = false\n{file_line}"

    used = _policy_of(_command(tmp_path, body, *option))

    assert used == (False, days), f"{option} over {file_line!r}"


_NOTICE = (
    "rust-cleanup: artefact cleanup is not available in this release; "
    "only whole targets are removed\n"
)
_AGE = "--artefact-stale-after"


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    ("asked", "said"),
    [
        (("", (_ON,)), _NOTICE),
        (("", (f"{_ON}=true",)), _NOTICE),
        (("", (_AGE, "7d")), _NOTICE),
        (("", (_ON, _AGE, "7d")), _NOTICE),
        (("enabled = false", (_AGE, "7d")), _NOTICE),
        (("", (f"{_AGE}=7d",)), _NOTICE),
        (("", ()), ""),
        (('enabled = true\nstale_after = "7d"', ()), ""),
        (("", (_OFF,)), ""),
        (("", (_OFF, _AGE, "7d")), ""),
        (("", ("--dry-run", _ON)), ""),
        (("", ("--dry-run", _AGE, "7d")), ""),
    ],
)
def test_a_real_run_answers_a_request_for_artefact_cleanup(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    asked: tuple[str, tuple[str, ...]],
    said: str,
) -> None:
    """``INV-real-run``: asking is answered; a file or a dry run is not."""
    file_line, options = asked
    _policy_of(_command(tmp_path, f"[cleanup.artefacts]\n{file_line}", *options))

    lines = capsys.readouterr().err.splitlines(keepends=True)
    words = "".join(x for x in lines if not x.startswith("rust-cleanup-event "))
    assert words == said, f"{options} over {file_line!r}"


@pytest.mark.usefixtures("isolate_xdg")
def test_the_environment_supplies_no_artefact_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No variable named for an option reaches the parser."""
    for prefix in ("", "RUST_CLEANUP_", "RUST_CLEANUP_CLEANUP_ARTEFACTS_"):
        monkeypatch.setenv(f"{prefix}ARTEFACTS", "true")
        monkeypatch.setenv(f"{prefix}ARTEFACT_STALE_AFTER", "7d")

    used = _policy_of(_command(tmp_path, "[cleanup.artefacts]\nenabled = false"))

    assert used == (False, 2), "a variable set a value"
    assert "artefact cleanup" not in capsys.readouterr().err, "a notice"


@pytest.mark.parametrize(
    ("switches", "message"),
    [
        ((_ON, _OFF), "cannot be used together"),
        ((_OFF, _ON), "cannot be used together"),
        ((f"{_ON}=false",), "take no value; give the switch alone"),
        ((f"{_OFF}=false",), "take no value; give the switch alone"),
        ((f"{_ON}=false", _ON), "take no value; give the switch alone"),
        ((_ON, f"{_ON}=false"), "take no value; give the switch alone"),
        ((f"{_OFF}=false", _OFF), "take no value; give the switch alone"),
        ((_OFF, f"{_OFF}=false"), "take no value; give the switch alone"),
    ],
)
def test_unclear_switches_are_a_usage_error(
    tmp_path: Path,
    invoke: cabc.Callable[..., Observed],
    switches: tuple[str, ...],
    message: str,
) -> None:
    """Nothing is read or swept when the request cannot be told."""
    seen = invoke(*switches, str(tmp_path))

    expected = f"rust-cleanup: error: {_ON} and {_OFF} {message}\n"
    assert (seen.status, seen.stderr) == (2, expected), "not a usage error"
    assert seen.roots is None, "a sweep ran"


@pytest.mark.parametrize(
    "option", [(_ON,), (_OFF,), ("--artefact-stale-after", "7d")], ids=str
)
def test_an_artefact_option_cannot_accompany_trust_output(
    tmp_path: Path,
    invoke: cabc.Callable[..., Observed],
    option: tuple[str, ...],
) -> None:
    """Enrolment sweeps nothing, so a sweep setting beside it is refused."""
    seen = invoke("--trust-output", str(tmp_path), *option)

    assert seen.status == 2, "the combination was accepted"
    assert "cannot be combined with retention overrides" in seen.stderr, "text"


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    ("body", "options"),
    [
        ('[cleanup.artefacts]\nstale_after = "48h"', ()),
        ('[cleanup.artefacts]\nstale_after = "48h"', (_OFF,)),
        ('[cleanup.artefacts]\nenabled = "no"', ()),
        ("", ("--artefact-stale-after", "48h")),
        ("", ("--artefact-stale-after", "0d")),
        ("", (_OFF, "--artefact-stale-after", "5h")),
        ("", ("--normal-stale-after", f"{_LONGEST + 1}s")),
        ("", (_AGE, "48h", _AGE, "7d")),
        ("", (_AGE, "7d", _AGE, "48h")),
        ("", (_AGE, "7d", f"{_AGE}=0d", _AGE, "3d")),
        ("", (f"{_ON}=false", _ON)),
        ("", (_OFF, f"{_OFF}=false")),
        ("", (f"{_ON}=none",)),
    ],
    ids=[
        *("file-age", "file-age-off", "file-switch", "hours", "zero", "off", "long"),
        *("age-first", "age-last", "age-middle", "on-false", "off-false", "none"),
    ],
)
def test_an_invalid_setting_stops_the_command_before_anything_changes(
    tmp_path: Path, body: str, options: tuple[str, ...]
) -> None:
    """The removable target survives and no mode state is written."""
    target = _old_target(tmp_path)

    try:
        status = cli.main(_command(tmp_path, body, *options))
    except SystemExit as stop:  # a usage error leaves the parser this way
        status = stop.code

    assert status == 2, "not the configuration status"
    assert target.exists(), "a target was removed"
    assert not list((tmp_path / "state").iterdir()), "state was written"


@pytest.mark.usefixtures("isolate_xdg")
def test_the_longest_cutoffs_survive_a_real_sweep(tmp_path: Path) -> None:
    """Planning subtracts them from the clock without overflowing."""
    target = _old_target(tmp_path)
    options = [
        word
        for mode in ("normal", "pressure", "critical")
        for word in (f"--{mode}-stale-after", f"{_LONGEST}s")
    ]

    assert _sweep_quiet_disk([*options, str(tmp_path)]) == 0, "the sweep failed"
    assert target.exists(), "a target newer than the cutoff was removed"


def _sweep_quiet_disk(argv: list[str]) -> int:
    """Run the command with its filesystem under no pressure, whatever the host's.

    Returns
    -------
    int
        The exit status of the command.
    """
    with mock.patch.object(sweep, "usage_percent", return_value=50.0):
        return cli.main(argv)


def _files(target: Path) -> set[str]:
    """List every file under a target.

    Returns
    -------
    set[str]
        Paths relative to the target.
    """
    return {str(p.relative_to(target)) for p in target.rglob("*") if p.is_file()}


@pytest.mark.usefixtures("isolate_xdg")
def test_this_release_removes_no_artefact_group_from_a_kept_target(
    tmp_path: Path,
) -> None:
    """Old groups of both layouts survive; replace this when they are pruned.

    A real sweep, with the shortest age, over targets kept for their recent
    activity. The groups are ones the age rule selects, and an old target
    beside them shows that the sweep did remove what it can.
    """
    kept: dict[Path, set[str]] = {}
    selected: set[str] = set()
    for tree in corpus.CORPUS["trees"]:
        target = corpus.build_tree(tree, tmp_path / tree["name"], time.time())
        selected |= corpus.select(target, time.time())
        (target / "recent").touch()
        (target / CACHEDIR_TAG).touch()
        kept[target] = _files(target)
    control = _old_target(tmp_path)
    assert any("/.fingerprint/" in entry for entry in selected), "no legacy group"
    assert any(
        entry.startswith("debug/build/") and entry.count("/") == 3 for entry in selected
    ), "no per-unit group"

    status = _sweep_quiet_disk(["--artefact-stale-after", "1d", _ON, str(tmp_path)])

    assert status == 0, "the sweep failed"
    assert not control.exists(), "the sweep removed nothing, so proves nothing"
    assert {target: _files(target) for target in kept} == kept, "a file was removed"
