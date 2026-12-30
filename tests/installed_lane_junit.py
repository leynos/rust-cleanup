"""Stream bounded JUnit with pytest 9.2's original outcome reporters.

This opt-in plugin replaces only the pinned final serialization boundary.
Report construction guards and strict byte writes refuse excess evidence;
partial files are retained and never promoted to successful complete reports.
It is not an arbitrary-plugin memory bound or a production runtime dependency.
"""

import hashlib
import os
import platform
import typing as typ
from pathlib import Path
from xml.etree import ElementTree  # ruff: ignore[suspicious-xml-etree-import] - construction/streaming only

import pytest
from _pytest import junitxml
from installed_junit_budget import Budget
from installed_lane_output import record
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from _pytest._code.code import ExceptionRepr
    from _pytest.reports import CollectReport, TestReport


MAX_CASES = 17


class Writer:
    """Refuse before writing a byte that would exceed the report's disk budget."""

    def __init__(self, stream: typ.BinaryIO, limit: int) -> None:
        """Bind an owned new partial report, for example native.xml.partial."""
        self.stream = stream
        self.limit = limit
        self.written = 0
        self.digest = hashlib.sha256()

    def write(self, data: bytes) -> int:
        """Write a finite serializer chunk or refuse the complete chunk.

        Returns
        -------
        int
            Bytes written; no truncated report can be accepted.
        """
        require(len(data) <= self.limit - self.written, "JUnit byte overflow")
        count = self.stream.write(data)
        require(count == len(data), "incomplete JUnit write")
        self.written += count
        self.digest.update(data)
        return count


class BoundedXML(junitxml.LogXML):
    """Preserve original pytest reports while bounding their retained evidence."""

    def __init__(self, original: junitxml.LogXML, limit: int, cases: int) -> None:
        """Retain all configuration from the original pinned plugin."""
        super().__init__(
            original.logfile,
            original.prefix,
            original.suite_name,
            original.logging,
            original.report_duration,
            original.family,
            original.log_passing_tests,
        )
        self.limit = limit
        self.cases = cases
        self.budget = Budget(limit)
        self.reports = 0
        self.finalizations = 0
        self.failed_budget = False
        self.parent = identity(Path(self.logfile).parent, private=True)

    def _guard(self, value: object) -> None:
        """Retain failure state even if pytest turns a refusal into an error report."""
        try:
            self.budget.add(value)
        except BaseException:
            self.failed_budget = True
            raise

    def pytest_runtest_logreport(self, report: TestReport) -> None:
        """Check all retained fields before original setup/call/teardown handling."""
        self.reports += 1
        if self.reports > 3 * self.cases:
            self.failed_budget = True
        require(not self.failed_budget, "JUnit report overflow")
        self._guard((
            str(report.id),
            report.longrepr,
            report.sections,
            report.user_properties,
        ))
        super().pytest_runtest_logreport(report)

    def pytest_collectreport(self, report: CollectReport) -> None:
        """Preserve actual collection errors within the same evidence budget."""
        if not report.passed:
            self._guard((str(report.id), report.longrepr, report.sections))
        super().pytest_collectreport(report)

    def pytest_internalerror(self, excrepr: ExceptionRepr) -> None:
        """Refuse a large internal exception before the JUnit plugin formats it."""
        self._guard(excrepr)
        super().pytest_internalerror(excrepr)

    def add_global_property(self, name: str, value: object) -> None:
        """Guard global properties before the original conversion or retention."""
        self._guard((name, value))
        super().add_global_property(name, value)

    def _suite(self) -> ElementTree.Element:
        """Use original outcome reporters and the pinned suite accounting.

        Returns
        -------
        Element
            The same setup/call/teardown schema as pytest9.2's finalizer.
        """
        require(
            len(self.node_reporters_ordered) <= 2 * self.cases + 4,
            "JUnit node overflow",
        )
        duration = self.suite_start.elapsed()
        count = sum(self.stats.values()) - self.cnt_double_fail_tests
        suite = ElementTree.Element(
            "testsuite",
            name=self.suite_name,
            errors=str(self.stats["error"]),
            failures=str(self.stats["failure"]),
            skipped=str(self.stats["skipped"]),
            tests=str(count),
            time=f"{duration.seconds:.3f}",
            timestamp=self.suite_start.as_utc().astimezone().isoformat(),
            hostname=platform.node(),
        )
        properties = self._get_global_properties_node()
        if properties is not None:
            suite.append(properties)
        for reporter in self.node_reporters_ordered:
            suite.append(
                typ.cast("cabc.Callable[[], ElementTree.Element]", reporter.to_xml)()
            )
        document = ElementTree.Element("testsuites", name="pytest tests")
        document.append(suite)
        # Recheck final nodes, including attributes installed through other
        # supported pytest fixtures, before streaming or XML escaping.
        Budget(self.limit).add(document)
        return document

    def pytest_sessionfinish(self) -> None:
        """Publish once after bounded serialization, flush and identity checks."""
        self.finalizations += 1
        require(
            self.finalizations == 1 and not self.failed_budget,
            "incomplete JUnit finalization",
        )
        target = Path(self.logfile)
        require(
            identity(target.parent, private=True) == self.parent,
            "replaced JUnit parent",
        )
        require(not os.path.lexists(target), "JUnit destination already exists")
        document = self._suite()
        partial = target.with_name(target.name + ".partial")
        with partial.open("xb") as stream:
            writer = Writer(stream, self.limit)
            ElementTree.ElementTree(document).write(
                writer, encoding="utf-8", xml_declaration=True
            )
            stream.flush()
            os.fsync(stream.fileno())
            before = os.fstat(stream.fileno())
        require(
            identity(target.parent, private=True) == self.parent,
            "replaced JUnit parent",
        )
        after = partial.lstat()
        require(
            (after.st_dev, after.st_ino, after.st_size)
            == (before.st_dev, before.st_ino, writer.written),
            "replaced JUnit report",
        )
        os.link(partial, target, follow_symlinks=False)
        final = target.lstat()
        require(
            (final.st_dev, final.st_ino, final.st_size)
            == (before.st_dev, before.st_ino, writer.written),
            "replaced final JUnit report",
        )
        partial.unlink()
        record(
            target.with_name(target.name + ".complete.json"),
            {
                "finalizations": self.finalizations,
                "size": writer.written,
                "sha256": writer.digest.hexdigest(),
                "limit": self.limit,
            },
        )


def pytest_addoption(parser: pytest.Parser) -> None:
    """Keep report budgets explicit and independent from arbitrary environment input."""
    parser.addoption("--qualification-junit-maxbytes", type=int)
    parser.addoption("--qualification-junit-cases", type=int)


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Replace the registered original plugin before it receives any report."""
    require(pytest.__version__ == "9.2.0", "unsupported pytest JUnit adapter")
    limit = config.getoption("--qualification-junit-maxbytes")
    cases = config.getoption("--qualification-junit-cases")
    require(type(limit) is int and 0 < limit <= 4 * 1024**2, "invalid JUnit budget")
    require(type(cases) is int and 0 < cases <= MAX_CASES, "invalid JUnit case budget")
    original = config.stash.get(junitxml.xml_key, None)
    require(original is not None, "missing original JUnit plugin")
    bounded = BoundedXML(typ.cast("junitxml.LogXML", original), limit, cases)
    config.pluginmanager.unregister(original)
    config.stash[junitxml.xml_key] = bounded
    config.pluginmanager.register(bounded)
