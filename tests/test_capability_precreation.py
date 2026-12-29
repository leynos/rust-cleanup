"""Exercise owned source/home inputs and pre-creation refusal without root work."""

import copy
import functools
import os
import types
from pathlib import Path
from unittest import mock

import managed_capability as capability
import managed_capability_identity as identity
import managed_capability_precreation as precreation
import pytest
from cuprum import ExecutionContext
from fault_support import replace_owned_marker
from installed_capture import captured, python_command
from managed_capability_commands import Commands


def _home(path: Path) -> Path:
    """Create a test-owned, readable inert home.

    Returns
    -------
    Path
        Its real directory, containing exactly the pinned small marker.
    """
    path.mkdir(mode=0o755, parents=True)
    path.chmod(0o755)
    marker = path / precreation.MARKER
    marker.write_bytes(precreation.CONTENT)
    marker.chmod(0o644)
    return path


def _mutate(home: Path, fault: str) -> None:
    """Apply one bounded actual filesystem fault to this disposable home."""
    path = home / precreation.MARKER
    mutations = {
        "extra": lambda: (home / "unknown").write_bytes(b"preserve"),
        "missing": path.unlink,
        "bytes": lambda: path.write_bytes(b"x" * len(precreation.CONTENT)),
        "oversized": lambda: path.write_bytes(precreation.CONTENT + b"x"),
        "mode": lambda: path.chmod(0o666),
        "hardlink": lambda: os.link(path, home.parent / "alias"),
        "directory": functools.partial(
            replace_owned_marker, path, "directory", home.parent / "protected"
        ),
        "fifo": functools.partial(
            replace_owned_marker, path, "fifo", home.parent / "protected"
        ),
        "link": functools.partial(
            replace_owned_marker, path, "link", home.parent / "protected"
        ),
    }
    mutations[fault]()


@pytest.mark.timeout(5)
@pytest.mark.parametrize(
    "fault",
    [
        None,
        "extra",
        "missing",
        "bytes",
        "oversized",
        "mode",
        "hardlink",
        "directory",
        "fifo",
        "link",
    ],
)
def test_actual_marker_requires_exact_owned_members(
    tmp_path: Path, fault: str | None
) -> None:
    """Unknown members and unsupported identities cannot qualify a copied home."""
    home = _home(tmp_path / "home")
    protected = tmp_path / "protected"
    protected.write_bytes(b"outside marker stays private")
    if fault:
        _mutate(home, fault)
        reason = {
            "extra": "unexpected fixture home members",
            "missing": "unexpected fixture home members",
            "bytes": "different fixture marker bytes",
            "link": "Too many levels of symbolic links",
        }.get(fault, "unsafe fixture marker identity")
        with pytest.raises((OSError, ValueError), match=reason):
            precreation.marker(home, os.getuid(), os.getgid())
    else:
        observed = precreation.marker(home, os.getuid(), os.getgid())
        assert observed["members"] == [".rust-cleanup-capability"], (
            "initial members were not observed"
        )
        identity.marker_record(observed, os.getuid(), os.getgid())
    assert protected.read_bytes() == b"outside marker stays private", (
        "a protected path was followed or changed"
    )


@pytest.mark.parametrize(
    "fault", ["owner", "group", "parent-link", "unreadable", "attributes"]
)
def test_foreign_or_unavailable_marker_evidence_refuses(
    tmp_path: Path, fault: str
) -> None:
    """Actual aliases, permissions and attributes stay outside the fixture boundary."""
    home = _home(tmp_path / "home")
    uid, gid = os.getuid(), os.getgid()
    match fault:
        case "owner":
            uid += 1
        case "group":
            gid += 1
        case "parent-link":
            alias = tmp_path / "alias"
            alias.symlink_to(tmp_path, target_is_directory=True)
            home = alias / "home"
        case "unreadable":
            home.chmod(0)
        case _:
            try:
                os.setxattr(home, "user.rust_cleanup_fixture", b"unknown")
            except OSError:
                pytest.skip("native user xattrs unavailable on this fixture filesystem")
    try:
        reason = {
            "owner": "unsafe fixture directory",
            "group": "different fixture marker group",
            "parent-link": "Not a directory",
            "unreadable": "Permission denied",
            "attributes": "unknown fixture directory attributes",
        }[fault]
        with pytest.raises((OSError, ValueError), match=reason):
            precreation.marker(home, uid, gid)
    finally:
        if fault == "unreadable":
            home.chmod(0o755)


@pytest.fixture
def source_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict]:
    """Bind owned files through an explicit fake of the existing Git command port.

    Returns
    -------
    tuple
        Real source directory and bound metadata. Only the later hosted lane
        witnesses actual Git selection and privileged account creation.
    """
    home = _home(tmp_path / precreation.SKELETON)
    for directory in home.parents:
        if directory == tmp_path:
            break
        directory.chmod(0o755)
    git = mock.Mock(
        return_value=types.SimpleNamespace(stdout=precreation.CONTENT.decode())
    )
    monkeypatch.setattr(precreation.wheel, "checked", git)
    bound = precreation.source(tmp_path, "a" * 40)
    git.assert_called_once_with(
        tmp_path,
        precreation.wheel.SYSTEM,
        "/usr/bin/git",
        "show",
        "a" * 40
        + ":tests/fixtures/managed-capability/home-skeleton/.rust-cleanup-capability",
    )
    return tmp_path, bound


def test_source_replacement_refuses_before_execution(
    source_home: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Matching copied bytes cannot conceal replacement of the original source."""
    root, bound = source_home
    home = root / precreation.SKELETON
    home.rename(home.with_name("retained"))
    _home(home)
    trap = mock.Mock(side_effect=AssertionError("privileged dispatcher reached"))
    monkeypatch.setattr(capability, "bounded_execution", trap)
    port = capability._admitted_execution(Commands(root, "123", "1"), {"source": bound})
    with pytest.raises(ValueError, match="changed fixture skeleton"):
        port(mock.Mock(), ExecutionContext(cwd=root), "creation", {})
    trap.assert_not_called()
    assert (
        home.with_name("retained") / precreation.MARKER
    ).read_bytes() == precreation.CONTENT, "the retained original was changed"


def test_absent_selected_git_marker_cannot_use_a_lookalike(
    source_home: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existing valid-looking source files do not replace selected tracked bytes."""
    root, _ = source_home
    git = mock.Mock(side_effect=ValueError("selected marker absent"))
    monkeypatch.setattr(precreation.wheel, "checked", git)
    with pytest.raises(ValueError, match="selected marker absent"):
        precreation.source(root, "b" * 40)
    git.assert_called_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("python_threads", 2),
        ("tasks", [42, 43]),
        ("children", ["43"]),
        ("sigchld", 1),
        ("python_threads", True),
    ],
)
def test_controller_conflicts_never_become_single_consumer(
    field: str, value: object
) -> None:
    """Independent synthetic conflicts must each reject the binding precondition."""
    observed = {
        "pid": 42,
        "python_threads": 1,
        "tasks": [42],
        "children": [],
        "sigchld": 0,
    }
    observed[field] = value
    with pytest.raises(ValueError, match="fixture controller"):
        identity.controller_record(observed)


def test_actual_standalone_python_reports_one_controller(tmp_path: Path) -> None:
    """A separate harmless interpreter establishes the real controller-read path."""
    command = python_command()(
        "-I",
        "-c",
        "import sys,json; sys.path.insert(0,sys.argv[1]); "
        "import managed_capability_precreation as p; print(json.dumps(p.controller()))",
        str(Path(__file__).parent),
    )
    result = captured(command, ExecutionContext(cwd=tmp_path), seconds=5)
    import json

    assert result.exit_code == 0, "standalone observation failed"
    assert result.stdout is not None, "standalone observation has no output"
    observed = json.loads(result.stdout)
    assert observed["tasks"] == [observed["pid"]], (
        "an unexpected native task was present"
    )
    assert observed["children"] == [], "a pre-existing child was present"
    assert observed["python_threads"] == 1, "an unexpected Python thread was present"
    assert observed["sigchld"] == 0, "a competing child signal handler was present"


@pytest.mark.parametrize("enabled", [False, True])
def test_substituted_session_fallback_has_no_default_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, enabled: bool
) -> None:
    """Default denial survives a substituted fallback; explicit ports reach a trap."""
    import managed_capability_commands as commands
    from isolation_support import _capability_launcher_binding

    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    trap = mock.Mock(side_effect=AssertionError("explicit port reached"))
    monkeypatch.setattr(commands, "creation", trap)
    with _capability_launcher_binding(private):
        (private / "missing-env").write_bytes(b"never executed")
        selected = Commands(tmp_path, "123", "1")
        if enabled:
            selected.execution = commands.bounded_execution
        with pytest.raises(AssertionError if enabled else ValueError):
            selected.create()
    assert trap.call_count == int(enabled), (
        "the fallback's limit or default denial was misrepresented"
    )


def test_admitted_port_rechecks_before_its_actual_dispatcher(
    source_home: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The positive trapped path reaches its bounded dispatcher after fresh checks."""
    root, bound = source_home
    proof = {"synthetic_controller": True}
    controller = mock.Mock(side_effect=lambda *, observation: observation.update(proof))
    monkeypatch.setattr(precreation, "controller", controller)
    dispatch = mock.Mock(return_value=mock.Mock())
    monkeypatch.setattr(capability, "bounded_execution", dispatch)
    fixture = {"source": copy.deepcopy(bound), "controller_checks": []}
    port = capability._admitted_execution(Commands(root, "123", "1"), fixture)
    command, context, observation = mock.Mock(), ExecutionContext(cwd=root), {}
    assert port(command, context, "creation", observation) is dispatch.return_value, (
        "the positive dispatcher was skipped"
    )
    controller.assert_called_once_with(observation=proof)
    dispatch.assert_called_once_with(command, context, "creation", observation)
    assert fixture["controller_checks"] == [proof], (
        "dispatch lacked its fresh controller observation"
    )


@pytest.mark.parametrize(
    "fault", [None, "package", "hook", "configuration", "binary-size"]
)
def test_owned_audit_inputs_refuse_unknown_effects_and_retain_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    """Only explicit fake command/read ports address these newly owned audit files."""
    for name, content in {
        "/etc/default/useradd": b"CREATE_MAIL_SPOOL=no\n",
        "/etc/login.defs": b"MAIL_DIR /var/mail\n",
        "/usr/sbin/useradd": b"synthetic binary bytes, never executed",
    }.items():
        path = tmp_path / name.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    hook = tmp_path / precreation.HOOKS[0].lstrip("/")
    hook.mkdir(parents=True)
    match fault:
        case "hook":
            (hook / "unexecuted").write_bytes(b"preserve")
        case "configuration":
            (tmp_path / "etc/login.defs").write_bytes(b"USERADD_CMD=/unexecuted\n")
        case "binary-size":
            (tmp_path / "usr/sbin/useradd").write_bytes(b"x" * (1024**2 + 1))
    selected = "unknown" if fault == "package" else "1:4.13+dfsg1-4ubuntu3.2"
    monkeypatch.setattr(
        precreation.wheel,
        "checked",
        mock.Mock(return_value=types.SimpleNamespace(stdout=selected)),
    )
    opened, read = precreation._directory, precreation.small
    monkeypatch.setattr(
        precreation,
        "_directory",
        lambda path, handles: opened(tmp_path / path.relative_to("/"), handles),
    )
    monkeypatch.setattr(
        precreation,
        "small",
        lambda path, limit: read(tmp_path / path.relative_to("/"), limit),
    )
    observed: dict = {}
    if fault:
        reason = {
            "package": "unqualified useradd package",
            "hook": "unexpected account-creation hook",
            "configuration": "unexpected account-creation command",
            "binary-size": "unavailable or oversized useradd",
        }[fault]
        with pytest.raises(ValueError, match=reason):
            precreation.audit(tmp_path, observation=observed)
        assert observed["package"] == selected, "failed image evidence was discarded"
    else:
        result = precreation.audit(tmp_path, observation=observed)
        assert result is observed, "the bounded actual read observations were replaced"
        identity.audit_record(result)
        assert result["hooks"][precreation.HOOKS[0]] == "empty", (
            "the real empty hook directory was not read"
        )


@pytest.mark.parametrize("component", [".", "tests", "tests/fixtures"])
@pytest.mark.parametrize("fault", ["mode", "attributes"])
def test_unsafe_source_component_refuses_before_copy(
    source_home: tuple[Path, dict],
    component: str,
    fault: str,
) -> None:
    """A writable intermediate directory cannot hide behind a safe final marker."""
    root, bound = source_home
    directory = root / component
    reason = "unsafe fixture directory"
    if fault == "mode":
        directory.chmod(0o777)
    else:
        try:
            os.setxattr(directory, "user.rust_cleanup_fixture", b"unknown")
        except OSError:
            pytest.skip("native user xattrs unavailable on this fixture filesystem")
        reason = "unknown fixture directory attributes"
    with pytest.raises(ValueError, match=reason):
        precreation.recheck(root, bound)
    assert (
        root / precreation.SKELETON / precreation.MARKER
    ).read_bytes() == precreation.CONTENT, "source refusal changed the owned marker"
