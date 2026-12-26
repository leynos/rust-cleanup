"""Default scan roots with the home directory given as a function.

The command line passes ``home`` lazily, while the other root tests pass a
path.
"""

import typing as typ

from rust_cleanup.roots import select_scan_roots

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_default_roots_come_from_one_call_to_a_lazy_home(tmp_path: Path) -> None:
    """Both built-in roots are found under the directory the function returns."""
    expected = (tmp_path / ".lody" / "repos", tmp_path / "Projects")
    for root in expected:
        root.mkdir(parents=True)
    calls: list[Path] = []

    def _home() -> Path:
        """Record the call and name the temporary home.

        Returns
        -------
        pathlib.Path
            The temporary home directory.
        """
        calls.append(tmp_path)
        return tmp_path

    selection = select_scan_roots(explicit=(), configured=None, home=_home)

    assert selection.roots == tuple(root.resolve() for root in expected), (
        "the default roots were not taken from the lazy home"
    )
    assert calls == [tmp_path], f"the home function ran {len(calls)} times"
