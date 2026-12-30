"""What marks a tree of its own inside a group's roots keeps the whole group."""

import resource
import typing as typ

import group_removal_support as removal
import pytest
import relisting_support as planning
from profile_guard_support import held_guard

from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup, revalidate

if typ.TYPE_CHECKING:
    import collections.abc as cabc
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
def test_the_remover_takes_nothing_of_a_unit_that_lists_one(
    tmp_path: Path, name: str
) -> None:
    """Whatever the listing says, it never enters such a tree."""
    profile = removal.make_unit(tmp_path / "target")
    (profile / "unit/out").mkdir()
    _plant(profile / "unit/out", name)

    with held_guard(profile.parent) as held:
        answer, unchanged = removal.refused(removal.listed(held))

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer
    assert unchanged, "something changed"


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_a_fingerprint_linked_outside_the_group_keeps_it(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """The digest holds no link count, and planning's record agrees with it."""
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    judged = planning.invocation()
    (group,) = planning.planned(target, judged)
    fingerprint = next(target.rglob("lib-p"))
    (target / "debug/second-name").hardlink_to(fingerprint)

    seen = planning.checked(planning.as_listed(group), judged)

    assert seen == Reason.SHARED_FINGERPRINT, seen


@pytest.fixture
def few_descriptors() -> cabc.Generator[cabc.Callable[[], None]]:
    """Offer a low limit on open files, and put the old one back.

    Yields
    ------
    collections.abc.Callable[[], None]
        Lowers the limit of this process to 256.
    """
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    yield lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (256, hard))
    resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def _deepen(start: Path, depth: int) -> None:
    """Nest ``depth`` directories below ``start``."""
    for _ in range(depth):
        start /= "d"
        start.mkdir()


def test_the_remover_holds_one_handle_for_each_directory(
    tmp_path: Path, few_descriptors: cabc.Callable[[], None]
) -> None:
    """A hundred nested directories do not need five thousand handles."""
    profile = removal.make_unit(tmp_path / "target")
    _deepen(profile / "unit", 100)

    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        few_descriptors()
        reason, _ = removal.remove(checked)

    assert reason is None, reason
    assert not (profile / "unit").exists(), "the unit stayed"


def test_a_group_too_deep_to_list_is_kept(
    tmp_path: Path, few_descriptors: cabc.Callable[[], None]
) -> None:
    """Listing again holds a handle a level, and says when it cannot."""
    target = tmp_path / "target"
    planning.write_unit(target, GroupLayout.PER_UNIT)
    _deepen(target / DEEP[GroupLayout.PER_UNIT], 300)
    judged = planning.invocation()
    (group,) = planning.planned(target, judged)

    with held_guard(target) as held:
        few_descriptors()
        seen = revalidate(held, group, judged)

    assert seen == Reason.INVENTORY_UNAVAILABLE, seen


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
