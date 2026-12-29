"""Qualify streamed JUnit publication using actual nested pytest processes.

The installed_lane_junit adapter and installed_junit_budget must refuse excess
fields or bytes before a complete marker exists. Small Python-only cases keep
these writer controls separate from the native Cargo acceptance lane.
"""

import hashlib
import io
import json
import sys
import typing as typ

import installed_lane_output as output
import installed_wheel as wheel
import pytest
from cuprum import ExecutionContext, sh
from defusedxml import ElementTree
from installed_lane_junit import Writer

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cuprum import CommandResult


def _child(
    root: Path, body: str, limit: int = 4096, *, configuration: str = ""
) -> tuple[CommandResult, Path]:
    """Run fixed pytest arguments with a fresh owned report destination.

    Returns
    -------
    tuple
        The actual status and intended report, even when qualification refuses.
    """
    root.mkdir(mode=0o700)
    source = root / "test_case.py"
    source.write_text(body)
    if configuration:
        (root / "conftest.py").write_text(configuration)
    report = root / "result.xml"
    environment = wheel.SYSTEM | {"PYTHONPATH": str(wheel.REPO / "tests")}
    assignments = tuple(f"{key}={value}" for key, value in environment.items())
    command = sh.make(wheel.ENV, catalogue=wheel.CATALOGUE)(
        "-i",
        *assignments,
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-n",
        "0",
        "-p",
        "installed_lane_junit",
        "--qualification-junit-maxbytes=" + str(limit),
        "--qualification-junit-cases=3",
        "--basetemp=" + str(root / "temp"),
        "--junitxml=" + str(report),
        str(source),
    )
    return output.captured(command, ExecutionContext(cwd=root), 15), report


def test_oversized_junit_never_publishes_a_complete_report(tmp_path: Path) -> None:
    """A large actual property is refused before an oversized XML is published."""
    result, report = _child(
        tmp_path / "overflow",
        (
            "def test_property(record_property):\n"
            "    record_property('large', 'x' * 100_000)\n"
        ),
    )
    assert result.exit_code != 0, "oversized JUnit was published"
    assert not report.exists(), (
        "A large actual property is refused before an oversized XML is published."
    )


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        (
            "def test_ok(record_property):\n    record_property('escaped', '<&\"€')\n",
            None,
        ),
        ("def test_fails():\n    assert False, 'actual bounded failure'\n", "failure"),
        (
            (
                "import pytest\n"
                "@pytest.fixture\n"
                "def setup():\n"
                "    raise ValueError('actual setup error')\n"
                "def test_setup(setup):\n"
                "    pass\n"
            ),
            "error",
        ),
        (
            (
                "import pytest\n"
                "@pytest.fixture\n"
                "def teardown():\n"
                "    yield\n"
                "    raise ValueError('actual teardown error')\n"
                "def test_teardown(teardown):\n"
                "    pass\n"
            ),
            "error",
        ),
        ("raise ValueError('actual collection error')\n", "error"),
        (
            (
                "import pytest\n"
                "@pytest.fixture\n"
                "def teardown():\n"
                "    yield\n"
                "    raise ValueError('actual teardown error')\n"
                "def test_both(teardown):\n"
                "    assert False, 'actual call error'\n"
            ),
            "both",
        ),
    ],
)
def test_original_pytest_outcomes_survive_streamed_publication(
    tmp_path: Path, body: str, kind: str | None
) -> None:
    """The real plugin preserves setup, call, teardown and collection failures."""
    result, path = _child(tmp_path / "outcome", body, 64 * 1024)
    assert result.exit_code == (
        0 if kind is None else (2 if "collection" in body else 1)
    ), (result.stdout, result.stderr)
    root = ElementTree.fromstring(path.read_bytes())
    if kind == "both":
        assert len(list(root.iter("failure"))) == len(list(root.iter("error"))) == 1, (
            "The real plugin preserves setup, call, teardown and collection failures."
        )
    elif kind is not None:
        assert len(list(root.iter(kind))) == 1, (
            "The real plugin preserves setup, call, teardown and collection failures."
        )
    else:
        assert next(root.iter("property")).get("value") == '<&"€', (
            "XML escaping changed the actual property"
        )
    marker = json.loads(path.with_name(path.name + ".complete.json").read_text())
    assert set(marker) == {"finalizations", "size", "sha256", "limit"}, (
        "completion schema changed"
    )
    assert marker["finalizations"] == 1, "the finalizer did not run exactly once"
    assert marker["size"] == path.stat().st_size, "completion byte count differs"
    assert marker["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest(), (
        "completion digest differs"
    )
    assert marker["limit"] == 64 * 1024, "completion report budget differs"
    assert not path.with_name(path.name + ".partial").exists(), (
        "The real plugin preserves setup, call, teardown and collection failures."
    )


@pytest.mark.parametrize(
    "body",
    [
        "def test_output():\n    print('x' * 100_000)\n",
        "def test_failure():\n    assert False, 'x' * 100_000\n",
        (
            "def test_global(record_testsuite_property):\n"
            "    record_testsuite_property('large', 'x' * 100_000)\n"
        ),
        (
            "import pytest\n"
            "@pytest.fixture\n"
            "def setup():\n"
            "    raise ValueError('x' * 100_000)\n"
            "def test_setup(setup):\n"
            "    pass\n"
        ),
        "raise ValueError('x' * 100_000)\n",
    ],
)
def test_excess_report_fields_refuse_before_complete_publication(
    tmp_path: Path, body: str
) -> None:
    """Every supported error or capture path shares the aggregate field budget."""
    result, path = _child(tmp_path / "excess", body)
    assert result.exit_code != 0, (
        "Every supported error or capture path shares the aggregate field budget."
    )
    assert not path.exists(), (
        "Every supported error or capture path shares the aggregate field budget."
    )
    assert "JUnit" in (result.stdout or "") + (result.stderr or ""), (
        "Every supported error or capture path shares the aggregate field budget."
    )
    assert "overflow" in (result.stdout or "") + (result.stderr or ""), (
        "Every supported error or capture path shares the aggregate field budget."
    )
    assert not path.with_name(path.name + ".complete.json").exists(), (
        "Every supported error or capture path shares the aggregate field budget."
    )
    partial = path.with_name(path.name + ".partial")
    assert not partial.exists() or partial.stat().st_size <= 4096, (
        "Every supported error or capture path shares the aggregate field budget."
    )


def test_junit_serialization_streams_without_tostring(tmp_path: Path) -> None:
    """A complete real report must not materialize the XML through tostring."""
    body = (
        "def test_stream(monkeypatch):\n"
        "    from xml.etree import ElementTree\n"
        "    def forbidden(*args, **kwargs):\n"
        "        raise RuntimeError('tostring is not streamed')\n"
        "    monkeypatch.setattr(ElementTree, 'tostring', forbidden)\n"
    )
    # The fixture restores the patch before session finish, so retain it for
    # that finalization boundary explicitly in this owned short-lived child.
    body = body.replace(
        "monkeypatch.setattr(ElementTree, 'tostring', forbidden)",
        "ElementTree.tostring = forbidden",
    )
    result, path = _child(tmp_path / "stream", body)
    assert result.exit_code == 0, (result.stdout, result.stderr)
    assert path.is_file(), (
        "A complete real report must not materialize the XML through tostring."
    )


def test_writer_refuses_before_crossing_its_exact_disk_boundary() -> None:
    """A failed serializer chunk adds no bytes and cannot claim completion."""
    stream = io.BytesIO()
    writer = Writer(stream, 4)
    assert writer.write(b"four") == 4, (
        "A failed serializer chunk adds no bytes and cannot claim completion."
    )
    with pytest.raises(ValueError, match="JUnit byte overflow"):
        writer.write(b"x")
    assert stream.getvalue() == b"four", (
        "A failed serializer chunk adds no bytes and cannot claim completion."
    )
    assert writer.written == 4, (
        "A failed serializer chunk adds no bytes and cannot claim completion."
    )


def test_writer_failure_retains_partial_without_a_completion_marker(
    tmp_path: Path,
) -> None:
    """A real failing finalization cannot bless an empty or partial report."""
    body = (
        "def test_fail_writer():\n"
        "    import installed_lane_junit\n"
        "    def refuse(self, data):\n"
        "        raise OSError('owned injected writer failure')\n"
        "    installed_lane_junit.Writer.write = refuse\n"
    )
    result, path = _child(tmp_path / "writer", body)
    assert result.exit_code != 0, (
        "A real failing finalization cannot bless an empty or partial report."
    )
    assert not path.exists(), (
        "A real failing finalization cannot bless an empty or partial report."
    )
    assert "owned injected writer failure" in (result.stderr or "") + (
        result.stdout or ""
    ), "A real failing finalization cannot bless an empty or partial report."
    assert path.with_name(path.name + ".partial").is_file(), (
        "A real failing finalization cannot bless an empty or partial report."
    )
    assert not path.with_name(path.name + ".complete.json").exists(), (
        "A real failing finalization cannot bless an empty or partial report."
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("finalizations", 0),
        ("finalizations", True),
        ("size", 0),
        ("sha256", "f" * 64),
        ("limit", 1),
    ],
)
def test_completion_marker_binds_exact_finalized_bytes(
    field: str, value: object
) -> None:
    """A forged completion flag cannot substitute another report or budget."""
    from installed_lane_results import junit_completion

    data = b"bounded XML"
    marker = {
        "finalizations": 1,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "limit": 4096,
    }
    junit_completion(data, json.dumps(marker).encode(), 4096)
    marker[field] = value
    with pytest.raises(ValueError, match="incomplete JUnit publication"):
        junit_completion(data, json.dumps(marker).encode(), 4096)


@pytest.mark.parametrize("large", [False, True])
def test_actual_internal_errors_are_bounded_before_junit_retention(
    tmp_path: Path, *, large: bool
) -> None:
    """Pytest's actual internal-error hook cannot bypass field or byte limits."""
    size = 10_000 if large else 1
    configuration = (
        "def pytest_runtest_protocol(item, nextitem):\n"
        f"    raise ValueError('owned internal' * {size})\n"
    )
    result, path = _child(
        tmp_path / "internal",
        "def test_internal():\n    pass\n",
        64 * 1024,
        configuration=configuration,
    )
    assert result.exit_code != 0, (
        "Pytest's actual internal-error hook cannot bypass field or byte limits."
    )
    if large:
        assert not path.exists(), (
            "Pytest's actual internal-error hook cannot bypass field or byte limits."
        )
        assert not path.with_name(path.name + ".complete.json").exists(), (
            "Pytest's actual internal-error hook cannot bypass field or byte limits."
        )
    else:
        assert (
            len(list(ElementTree.fromstring(path.read_bytes()).iter("error"))) == 1
        ), "Pytest's actual internal-error hook cannot bypass field or byte limits."


def test_unsupported_property_is_refused_without_its_string_conversion() -> None:
    """An arbitrary object cannot allocate through a conversion during guarding."""
    from unittest import mock

    from installed_junit_budget import Budget

    value = mock.MagicMock(
        __str__=mock.Mock(
            side_effect=AssertionError("unsupported property was formatted")
        )
    )
    with pytest.raises(ValueError, match="unsupported JUnit field"):
        Budget(4096).add(value)
    value.__str__.assert_not_called()
