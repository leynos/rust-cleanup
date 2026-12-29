"""Keep neutral installed helpers independent of lane orchestration.

Fresh interpreters exercise installed_wheel, installed_native_commands and
installed_lane_subject so cached imports cannot hide reversed dependencies.
The canonical revision-table identity is checked separately from execution.
"""

import sys
import typing as typ

import installed_native_commands as native
import installed_native_versions as versions
import installed_wheel as wheel
import test_installed_cargo_port as port

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_base_wheel_command_does_not_import_qualification_modules(
    tmp_path: Path,
) -> None:
    """A fresh real command cannot silently restore the reversed dependency."""
    script = (
        "import sys\nfrom pathlib import Path\n"
        f"sys.path.insert(0, {str(wheel.REPO / 'tests')!r})\n"
        "import installed_wheel as wheel\n"
        "result = wheel.checked(Path.cwd(), wheel.SYSTEM, '/usr/bin/printf', 'owned')\n"
        "assert result.stdout == 'owned', 'neutral command changed its output'\n"
        "assert not any(name.startswith('installed_lane_') for name in sys.modules), "
        "'base wheel imported qualification lane'\n"
    )
    result = wheel.checked(tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", script)
    assert result.exit_code == 0, "neutral wheel command failed"


def test_execution_and_validation_share_one_canonical_revision_table() -> None:
    """Certification prefixes cannot diverge between the real port and its judge."""
    assert native.REVISIONS is versions.REVISIONS is port.REVISIONS, (
        "revision table was copied"
    )


def test_programme_validation_does_not_import_the_execution_test(
    tmp_path: Path,
) -> None:
    """A fresh actual validation cannot hide the old dependency in its function."""
    script = (
        "import sys\n"
        f"sys.path.insert(0, {str(wheel.REPO / 'tests')!r})\n"
        "import installed_native_commands as native\n"
        "from test_installed_lane_results import _observations\n"
        "rows = []\n"
        "for row in _observations():\n"
        "    rows.append(row)\n"
        "    if row.get('teardown'):\n        break\n"
        "native.programmes(rows[0]['version'], rows)\n"
        "assert 'test_installed_cargo_port' not in sys.modules, "
        "'validator imported the execution test'\n"
    )
    result = wheel.checked(tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", script)
    assert result.exit_code == 0, "neutral programme validation failed"


def test_subject_import_does_not_resolve_uv(tmp_path: Path) -> None:
    """The packaging programme is looked up at execution, not during import."""
    script = (
        "import sys, shutil\n"
        f"sys.path.insert(0, {str(wheel.REPO / 'tests')!r})\n"
        "original = shutil.which\n"
        "def refuse(program, *args, **kwargs):\n"
        "    assert program != 'uv', 'uv resolved during subject import'\n"
        "    return original(program, *args, **kwargs)\n"
        "shutil.which = refuse\n"
        "import installed_lane_subject\n"
    )
    result = wheel.checked(tmp_path, wheel.SYSTEM, sys.executable, "-I", "-c", script)
    assert result.exit_code == 0, "subject import performed packaging lookup"
