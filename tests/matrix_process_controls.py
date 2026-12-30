"""Qualify the serial receipt boundary in isolated, two-test pytest processes.

Run with -p pytester. Only the product-specific denominator and manifest
are replaced. Every process exercises the real plugin hooks and publication.
Any successful document is a synthetic lifecycle control, never coverage.
"""

import json
import os
from pathlib import Path

import pytest
from matrix_contract import require

_CONFIG = """
import os
from pathlib import Path
import pytest
import matrix_receipt as receipt

CASE = os.environ["CONTROL_421"]
PRIMARY = "test_combined_matrix.py::test_combined_matrix[control]"
OTHER = "test_matrix_review.py::test_only_control"

def synthetic_model(plan, observed):
    assert list(observed) == ["control"]
    assert observed["control"] == {"setup": {}, "trace": {}}
    return {"synthetic_lifecycle_control_only": True}

@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    receipt.expected_nodes = lambda: {PRIMARY, OTHER}
    receipt.verify = synthetic_model

@pytest.hookimpl(wrapper=True)
def pytest_sessionfinish(session, exitstatus):
    result = yield
    if CASE == "late":
        print("CONTROL late failure")
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    return result

@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if CASE == "duplicate" and call.when == "teardown" and item.nodeid == OTHER:
        report.when = "call"
    return report

@pytest.fixture(autouse=True)
def lifetime(request):
    if request.node.nodeid == OTHER and CASE == "setup":
        pytest.fail("CONTROL setup failure")
    if request.node.nodeid == OTHER and CASE == "setup-skip":
        pytest.skip("CONTROL skipped setup")
    yield
    if request.node.nodeid == OTHER and CASE == "teardown":
        pytest.fail("CONTROL teardown failure")
"""

_PRIMARY = """
import os
import pytest
@pytest.mark.parametrize("name", ["control"])
def test_combined_matrix(request, name):
    if os.environ["CONTROL_421"] == "absent":
        return
    request.node.user_properties.append(("matrix", {
        "name": name, "setup": {}, "trace": {}, "status": 0,
        "reads": [], "confirmed": 0, "policy": {}, "guards": [], "terminal": [],
    }))
    if os.environ["CONTROL_421"] == "repeated":
        request.node.user_properties *= 2
"""

_OTHER = """
import os
from pathlib import Path
import pytest
@pytest.mark.xfail(os.environ["CONTROL_421"]=="xpass", reason="unexpected")
def test_only_control():
    case = os.environ["CONTROL_421"]
    if case == "abrupt":
        print("CONTROL abrupt", flush=True)
        os._exit(7)
    if case == "skip":
        pytest.skip("CONTROL skipped")
    if case == "xfail":
        pytest.xfail("CONTROL expected failure")
    if case == "call":
        pytest.fail("CONTROL call failure")
    if case == "interrupt":
        raise KeyboardInterrupt("CONTROL interrupted")
    if case == "drift":
        Path(os.environ["MATRIX_SOURCE"]).write_text("changed", encoding="utf-8")
"""

_CASES = [
    ("positive", (), 0, "2 passed"),
    ("missing-context", (), 4, "MATRIX_SOURCE must name"),
    ("xdist", ("-p", "xdist.plugin", "-n1"), 4, "requires serial execution"),
    ("collection", ("--collect-only",), 4, "requires serial execution"),
    ("ignored", ("--ignore=test_matrix_review.py",), 1, "wrong collected count"),
    ("deselected", ("-k", "not only_control"), 1, "1 deselected"),
    ("empty", ("-k", "nonexistent"), 5, "2 deselected"),
    ("abrupt", ("-s",), 7, "CONTROL abrupt"),
    ("setup-skip", (), 1, "1 skipped"),
    ("skip", (), 1, "1 skipped"),
    ("absent", (), 1, "missing matrix observation"),
    ("repeated", (), 1, "duplicate evidence"),
    ("substitute", (), 1, "wrong collection"),
    ("xpass", (), 1, "1 xpassed"),
    ("xfail", (), 1, "1 xfailed"),
    ("setup", (), 1, "CONTROL setup failure"),
    ("call", (), 1, "CONTROL call failure"),
    ("teardown", (), 1, "CONTROL teardown failure"),
    ("interrupt", (), 2, "CONTROL interrupted"),
    ("drift", (), 1, "2 passed"),
    ("duplicate", (), 1, "wrong phase"),
    ("late", (), 1, "CONTROL late failure"),
    ("existing", (), 4, "must be fresh"),
    ("optimized", (), 4, "requires serial execution"),
]


def _prepare(pytester: pytest.Pytester, patch: pytest.MonkeyPatch, case: str) -> Path:
    """Use only a disposable pytester root and suppress parent command options.

    Returns
    -------
    pathlib.Path
        Unique output directory for this isolated child invocation.
    """
    pytester.makeconftest(_CONFIG)
    pytester.makepyfile(test_combined_matrix=_PRIMARY, test_matrix_review=_OTHER)
    if case == "substitute":
        sibling = pytester.path / "other"
        sibling.mkdir()
        (pytester.path / "test_matrix_review.py").rename(
            sibling / "test_matrix_review.py"
        )
    source = pytester.path / "source"
    source.write_text("synthetic-control", encoding="utf-8")
    imports = [
        str(Path(__file__).resolve().parent),
        str(Path(__file__).resolve().parents[1]),
    ]
    patch.setenv(
        "PYTHONPATH", os.pathsep.join([*imports, os.environ.get("PYTHONPATH", "")])
    )
    settings = {
        "MATRIX_SOURCE": str(source),
        "CONTROL_421": case,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    for key, value in settings.items():
        patch.setenv(key, value)
    for key in (
        "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS",
        "MAKEFLAGS",
        "MAKELEVEL",
        "MAKEOVERRIDES",
        "MFLAGS",
    ):
        patch.delenv(key, raising=False)
    if case == "missing-context":
        patch.delenv("MATRIX_SOURCE")
    if case == "optimized":
        patch.setenv("PYTHONOPTIMIZE", "1")
    output = pytester.path / "only-control"
    if case == "existing":
        output.mkdir()
        (output / "receipt.json").write_bytes(b"old")
    return output


@pytest.mark.parametrize("trial", _CASES, ids=[r[0] for r in _CASES])
def test_serial_publication(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    trial: tuple[str, tuple[str, ...], int, str],
) -> None:
    """Confirm the intended failure reason, exit code and physical output state."""
    case, args, code, marker = trial
    output = _prepare(pytester, monkeypatch, case)
    child = pytester.runpytest_subprocess(
        "-p",
        "matrix_receipt",
        "-p",
        "no:cacheprovider",
        "-q",
        "--tb=short",
        f"--matrix-receipt={output}",
        *args,
        timeout=18,
    )
    observed = child.stdout.str() + "\n" + child.stderr.str()
    require(marker in observed, observed[-1300:])
    require(child.ret == code, observed[-1300:])
    receipt = output / "receipt.json"
    pending = output / "pending"
    if child.ret == 0:
        require(not receipt.exists(), case)
        receipt.hardlink_to(pending)

    if case == "late":
        require(pending.is_file(), case)
        require(not receipt.exists(), case)
        return
    match case:
        case "existing":
            require(receipt.read_bytes() == b"old", case)
        case "positive":
            body = json.loads(receipt.read_bytes())
            require(
                body["coverage"] == {"synthetic_lifecycle_control_only": True}, case
            )
            require(
                body["phase_counts"] == {"setup": 2, "call": 2, "teardown": 2}, case
            )
            require(sorted(body["collected"]) == body["expected"], case)
        case _:
            require(not receipt.exists(), case)
    require(
        pending.samefile(receipt) if case == "positive" else not pending.exists(), case
    )


def _make(pytester: pytest.Pytester, options: str) -> pytest.RunResult:
    """Use the actual publication recipe with a disposable project.

    Returns
    -------
    pytest.RunResult
        The Make process result, including errors after pytest exits.
    """
    import sys

    fragment = Path(__file__).with_name("matrix-controls.mk")
    (pytester.path / "Makefile").write_text(
        f"include {fragment}\nbuild:\n", encoding="utf-8"
    )
    return pytester.run(
        "make",
        "verify-matrix",
        f"MATRIX_PYTHON={sys.executable}",
        "MATRIX_ROOT=.",
        f"MATRIX_CASES=-p xdist.plugin {options}",
        timeout=18,
    )


@pytest.mark.parametrize("case", ["positive", "late", "abrupt"])
def test_make_publication(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Test the exact Make transaction without preparing a real project."""
    output = _prepare(pytester, monkeypatch, case)
    monkeypatch.setenv("MATRIX_OUTPUT", str(output))
    trap = pytester.path / "unlink"
    trap.write_text(
        "#!/bin/sh\necho unexpected-final-unlink >invoked\nexit 29\n", encoding="utf-8"
    )
    trap.chmod(0o700)
    monkeypatch.setenv("PATH", str(pytester.path) + os.pathsep + os.environ["PATH"])
    probe = _make(pytester, "-s test_combined_matrix.py test_matrix_review.py")
    text = probe.stdout.str() + "\n" + probe.stderr.str()
    receipt = output / "receipt.json"
    if case == "positive":
        require(not (pytester.path / "invoked").exists(), "unexpected final unlink")
        require(probe.ret == 0, text)
        require(
            json.loads(receipt.read_bytes())["coverage"]
            == {"synthetic_lifecycle_control_only": True},
            case,
        )
        require((output / "pending").samefile(receipt), case)
    else:
        require(probe.ret != 0, text)
        require("CONTROL " + case in text, text)
        require(not receipt.exists(), case)


@pytest.mark.parametrize("kind", ["pending", "dangling"])
def test_make_refuses_reused_output_before_configuration(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """An early zero exit must never publish an earlier session's evidence."""
    output = _prepare(pytester, monkeypatch, kind)
    if kind == "pending":
        output.mkdir()
        (output / "pending").write_bytes(b"earlier session")
    else:
        output.symlink_to(pytester.path / "absent")
    monkeypatch.setenv("MATRIX_OUTPUT", str(output))
    result = _make(pytester, "--version --version")
    require(not (output / "receipt.json").exists(), kind)
    require(result.ret != 0, kind)
    require("receipt directory must be fresh" in result.stderr.str(), kind)
    if kind == "pending":
        require((output / "pending").read_bytes() == b"earlier session", kind)
    else:
        require(output.is_symlink() and not output.exists(), kind)
