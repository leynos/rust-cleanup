"""Record what the command line does with one argument vector.

The cleanup sweep, the advisory lock, and the configuration loader are replaced
by recorders, so the parser and the code that reads its result are the only
things exercised.
"""

import contextlib
import os
import typing as typ
from unittest import mock

import pytest

import rust_cleanup.render as render_module
from rust_cleanup import CleanupOutcome, cli
from rust_cleanup.config import DEFAULT_CONFIG

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_EMPTY_SWEEP = CleanupOutcome(
    scanned=0, deleted=0, unresolved_pressure=False, filesystems=()
)


class Observed(typ.NamedTuple):
    """What one invocation did with its arguments.

    Attributes
    ----------
    status : int
        The returned status, or the code of the ``SystemExit`` that ended it.
    config_path : Path | None
        The ``--config`` value the loader received.
    overrides : dict[str, object]
        The policy overrides the loader received, without unset entries.
    roots : tuple[str, ...] | None
        The scan roots the sweep received, relative to the working directory,
        or ``None`` when no sweep ran.
    dry_run : bool | None
        Whether the sweep was a dry run, or ``None`` when no sweep ran.
    verbose : bool | None
        Whether the outcome was rendered verbosely, or ``None`` without a sweep.
    stdout : str
        Everything written to standard output.
    stderr : str
        Everything written to standard error.
    """

    status: int
    config_path: Path | None
    overrides: dict[str, object]
    roots: tuple[str, ...] | None
    dry_run: bool | None
    verbose: bool | None
    stdout: str
    stderr: str


def make_invoker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> cabc.Callable[..., Observed]:
    """Return a function that runs the command line and reports what it did.

    The working directory holds ``root``, ``other`` and ``-dash`` directories.

    Returns
    -------
    collections.abc.Callable[..., Observed]
        A function taking the argument vector.
    """
    for variable, name in (
        ("XDG_CONFIG_HOME", "config"),
        ("XDG_STATE_HOME", "state"),
        ("XDG_RUNTIME_DIR", "runtime"),
    ):
        (tmp_path / name).mkdir()
        monkeypatch.setenv(variable, str(tmp_path / name))
    for name in ("root", "other", "-dash"):
        (tmp_path / name).mkdir()
    monkeypatch.chdir(tmp_path)

    def run(*argv: str) -> Observed:
        """Run the command with ``argv``.

        Returns
        -------
        Observed
            The status, parsed values, and captured output.
        """
        loads: list[tuple[Path | None, dict[str, object]]] = []

        def load(path: Path | None, overrides: cabc.Mapping[str, object]) -> object:
            """Record what the loader was asked for.

            Returns
            -------
            object
                The default configuration.
            """
            loads.append((path, {k: v for k, v in overrides.items() if v is not None}))
            return DEFAULT_CONFIG

        with (
            mock.patch.object(cli, "load_config", side_effect=load),
            mock.patch.object(
                cli,
                "advisory_lock",
                return_value=contextlib.nullcontext(enter_result=True),
            ),
            mock.patch.object(
                cli, "cleanup_selected_roots", return_value=_EMPTY_SWEEP
            ) as sweep,
            mock.patch.object(render_module, "render_outcome") as render,
        ):
            try:
                status = cli.main(list(argv))
            except SystemExit as stop:
                status = int(stop.code or 0)
        captured = capfd.readouterr()
        path, overrides = loads[-1] if loads else (None, {})
        return Observed(
            status=status,
            config_path=path,
            overrides=overrides,
            roots=(
                tuple(os.path.relpath(r) for r in sweep.call_args.args[0].roots)
                if sweep.called
                else None
            ),
            dry_run=sweep.call_args.args[1].dry_run if sweep.called else None,
            verbose=render.call_args.kwargs["verbose"] if render.called else None,
            stdout=captured.out,
            stderr=captured.err,
        )

    return run


@pytest.fixture
def invoke(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> cabc.Callable[..., Observed]:
    """Return a function that runs the command line and reports what it did.

    Returns
    -------
    collections.abc.Callable[..., Observed]
        A function taking the argument vector.
    """
    return make_invoker(tmp_path, monkeypatch, capfd)
