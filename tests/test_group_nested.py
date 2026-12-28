"""What marks a tree of its own inside a group's roots keeps the whole group."""

import typing as typ

import pytest
import relisting_support as planning

from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup

if typ.TYPE_CHECKING:
    from pathlib import Path

NAMES = (".rustc_info.json", "CACHEDIR.TAG", f".rust-cleanup-removing-{'0' * 32}")
DEEP = {
    GroupLayout.LEGACY: "debug/build/p-0123456789abcdef/out/deep",
    GroupLayout.PER_UNIT: "debug/build/p/0123456789abcdef/out/deep",
}


def _plant(directory: Path, name: str) -> None:
    """Make one of the three; a holding directory is made with a file in it."""
    if name.startswith(".rust-cleanup"):
        (directory / name).mkdir()
        (directory / name / "held").touch()
    else:
        (directory / name).touch()


CASES = [(layout, name) for layout in GroupLayout for name in NAMES]


@pytest.mark.parametrize("when", ["never-planned", "appeared"])
@pytest.mark.parametrize("case", CASES)
def test_a_tree_of_its_own_inside_a_root_keeps_the_group(
    tmp_path: Path, case: tuple[GroupLayout, str], when: str
) -> None:
    """Whether planning's record holds it or not, at any depth."""
    layout, name = case
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    judged = planning.invocation()
    (group,) = planning.planned(target, judged)
    _plant(target / DEEP[layout], name)
    if when == "never-planned":
        group = planning.as_listed(group)

    seen = planning.checked(group, judged)

    expected = Reason.NESTED_TARGET_ROOT
    if when == "appeared":
        # Planning's record says otherwise, which is enough.
        expected = Reason.REVALIDATION_CHANGED
    assert seen == expected, name


@pytest.mark.parametrize("name", NAMES)
def test_a_new_mark_in_the_package_keeps_the_unit(tmp_path: Path, name: str) -> None:
    """A package mark lies outside the unit recorded by the digest."""
    target = tmp_path / "target"
    planning.write_unit(target, GroupLayout.PER_UNIT, "tri/release")
    package = target / "tri/release/build/p"
    (target / "tri/CACHEDIR.TAG").touch()
    (package / ".rust-cleanup-removing-file").touch()
    (group,) = planning.planned(target, planning.invocation())
    assert isinstance(planning.checked(group), CheckedGroup), "ordinary Cargo cache"

    _plant(package, name)

    assert planning.checked(group) == Reason.NESTED_TARGET_ROOT, name
