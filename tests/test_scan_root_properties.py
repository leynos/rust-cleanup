"""Properties of scan-root selection over nested, aliased directory trees.

The trees are up to four directories deep, use names that are prefixes of one
another, and may be declared through symbolic links. These relations hold
between a selection and its declarations, or between two selections, so none
of them computes the outermost set. The accounting of roots and skips does
determine it: no root lies inside another, and every other declared directory
lies inside a root.
"""

import collections
import contextlib
import tempfile
import typing as typ
from pathlib import Path

from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from rust_cleanup.roots import RootSelection, select_scan_roots

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# ``a`` is a text prefix of ``ab``, which containment by components ignores.
_SEGMENT = st.sampled_from(("a", "ab", "b"))


class _Declaration(typ.NamedTuple):
    """One declared root: a directory, named directly or through a link."""

    parts: tuple[str, ...]
    is_link: bool = False


@st.composite
def _declarations(draw: st.DrawFn) -> list[_Declaration]:
    """Draw declarations from a few branches and all of their ancestors.

    Drawing from ancestors of the same branches makes nesting and repetition
    ordinary rather than rare.

    Returns
    -------
    list[_Declaration]
        At least one declaration, in the order an operator wrote them.
    """
    branches = draw(
        st.lists(st.lists(_SEGMENT, min_size=1, max_size=4), min_size=1, max_size=4)
    )
    pool = sorted({
        tuple(branch[:depth])
        for branch in branches
        for depth in range(1, len(branch) + 1)
    })
    declaration = st.builds(_Declaration, st.sampled_from(pool), st.booleans())
    return draw(st.lists(declaration, min_size=1, max_size=8))


@st.composite
def _extensions(draw: st.DrawFn) -> tuple[list[_Declaration], list[_Declaration]]:
    """Draw declarations, then repeats and descendants of them.

    Returns
    -------
    tuple[list[_Declaration], list[_Declaration]]
        The declarations, and additions that each lie at or below one of them.
    """
    declared = draw(_declarations())
    addition = st.builds(
        lambda base, tail, is_link: _Declaration((*base.parts, *tail), is_link),
        st.sampled_from(declared),
        st.lists(_SEGMENT, max_size=3),
        st.booleans(),
    )
    return declared, draw(st.lists(addition, min_size=1, max_size=4))


@contextlib.contextmanager
def _tree(
    declarations: cabc.Sequence[_Declaration],
) -> cabc.Generator[tuple[Path, list[Path]]]:
    """Create the declared directories and links in a temporary tree.

    Parameters
    ----------
    declarations : collections.abc.Sequence[_Declaration]
        Directories to create.

    Yields
    ------
    tuple[pathlib.Path, list[pathlib.Path]]
        The tree's home, and the path each declaration names.
    """
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory).resolve()
        links = home / "links"
        links.mkdir()
        paths = []
        for declaration in declarations:
            target = home.joinpath("tree", *declaration.parts)
            target.mkdir(parents=True, exist_ok=True)
            if declaration.is_link:
                link = links / "-".join(declaration.parts)
                if not link.is_symlink():
                    link.symlink_to(target, target_is_directory=True)
                target = link
            paths.append(target)
        yield home, paths


def _select(home: Path, paths: cabc.Sequence[Path]) -> RootSelection:
    """Select scan roots from a configured list.

    Returns
    -------
    RootSelection
        The production selection.
    """
    return select_scan_roots(explicit=(), configured=tuple(paths), home=home)


@example(
    declared=[_Declaration(("b",)), _Declaration(("a", "a", "a")), _Declaration(("a",))]
)
@example(declared=[_Declaration(("ab",)), _Declaration(("a",))])
# One alias declared twice, then the directory it names: both repeats.
@example(
    declared=[
        _Declaration(("a",), is_link=True),
        _Declaration(("a",), is_link=True),
        _Declaration(("a",)),
    ]
)
@given(declared=_declarations())
@settings(max_examples=100)
def test_selection_accounts_for_every_declaration_in_first_declared_order(
    declared: list[_Declaration],
) -> None:
    """Survivors keep their first-declared order and every other entry is named.

    A selection is also a fixed point, and explicit roots select the same
    directories as configured ones.
    """
    with _tree(declared) as (home, paths):
        canonical = [path.resolve() for path in paths]

        selection = _select(home, paths)
        again = _select(home, selection.roots)
        explicit = select_scan_roots(explicit=paths, configured=None, home=home)

        places = [canonical.index(root) for root in selection.roots]
        assert places == sorted(places), "survivors left their first-declared order"
        assert again.roots == selection.roots, "selecting the survivors changed them"
        assert not again.skipped, "a surviving root was skipped the second time"
        assert explicit.roots == selection.roots, "explicit roots selected differently"
        assert explicit.skipped == selection.skipped, (
            "explicit entries lost during deduplication"
        )
        _selection_partition(selection, canonical)
    _declaration_classes(declared)


def _declaration_classes(declared: list[_Declaration]) -> None:
    """Emit link and deep-nesting labels from the original declarations."""
    if any(item.is_link for item in declared):
        event("a declaration through a link")
    if any(_deeply_inside(inner, outer) for inner in declared for outer in declared):
        event("nesting two or more levels apart")


def _deeply_inside(inner: _Declaration, outer: _Declaration) -> bool:
    """Recognize component nesting with at least one intervening directory.

    Returns
    -------
    bool
        For example, a/b/c is deeply inside a, whereas a/b is not.
    """
    return (
        len(inner.parts) - len(outer.parts) >= 2
        and inner.parts[: len(outer.parts)] == outer.parts
    )


def _selection_partition(selection: RootSelection, canonical: list[Path]) -> None:
    """Account for every declaration, retaining duplicate multiplicity."""
    repeats = [s.path for s in selection.skipped if s.reason == "duplicate"]
    nested = [s.path for s in selection.skipped if s.reason == "nested"]
    assert len(repeats) + len(nested) == len(selection.skipped), (
        f"an unexpected reason: {selection.skipped}"
    )
    later = collections.Counter(canonical) - collections.Counter(set(canonical))
    assert collections.Counter(repeats) == later, (
        "duplicates are not exactly the declarations after each first one"
    )
    assert collections.Counter([*selection.roots, *nested]) == (
        collections.Counter(set(canonical))
    ), "a declared directory is not exactly once a root or nested"
    for path in (*selection.roots, *nested):
        inside = any(
            path != root and path.is_relative_to(root) for root in selection.roots
        )
        assert inside == (path in nested), f"wrongly kept or nested: {path}"
    if repeats:
        event("a repeated declaration")


@example(
    extension=(
        [_Declaration(("b",)), _Declaration(("a",))],
        [_Declaration(("b",)), _Declaration(("a", "ab", "b"))],
    )
)
@given(extension=_extensions())
@settings(max_examples=100)
def test_repeats_and_descendants_declared_later_change_no_root(
    extension: tuple[list[_Declaration], list[_Declaration]],
) -> None:
    """Whatever already lies inside the declarations is absorbed by them."""
    declared, additions = extension
    with _tree([*declared, *additions]) as (home, paths):
        before = _select(home, paths[: len(declared)])
        after = _select(home, paths)

        assert after.roots == before.roots, f"additions changed the roots: {additions}"
    if any(_deeply_inside(added, base) for added in additions for base in declared):
        event("a descendant added two or more levels down")
