"""Unit tests for directory operations and activity inspection.

The tests cover marker handling, unreadable entries, and the conservative
activity result that protects a target whose contents cannot be established.
"""

import os
import time
from pathlib import Path
from unittest import mock

import pytest
from conftest import InactiveBuilds, synthetic_identity

from rust_cleanup import (
    CACHEDIR_TAG,
    CUTOFF_SECONDS,
    SKIP_DIRS,
    TARGET_DIR,
    CleanupError,
    CleanupRun,
    cleanup_scan_roots,
    delete_directory,
    is_cache_dir,
    should_skip_dir,
)
from rust_cleanup.discovery import inspect_activity, scan_target_dirs
from rust_cleanup.state import StateStore


class TestShouldSkipDir:
    """Tests for should_skip_dir."""

    @pytest.mark.parametrize("dirname", sorted(SKIP_DIRS))
    def test_should_skip_dir_accepts_skip_dirs(self, dirname: str) -> None:
        """Verify that every SKIP_DIRS member is classified as skippable."""
        assert should_skip_dir(dirname) is True, (
            f"should_skip_dir should classify {dirname}"
        )

    @pytest.mark.parametrize("dirname", ["target", "src"])
    def test_should_skip_dir_rejects_non_skip_dirs(self, dirname: str) -> None:
        """Verify that directories outside SKIP_DIRS are not skipped."""
        assert should_skip_dir(dirname) is False, (
            f"should_skip_dir should classify {dirname}"
        )


class TestIsCacheDir:
    """Tests for is_cache_dir."""

    def test_returns_true_when_cachedir_tag_exists(self, tmp_path: Path) -> None:
        """Verify that returns true when cachedir tag exists."""
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        (cache_dir / CACHEDIR_TAG).touch()
        assert is_cache_dir(cache_dir) is True, (
            "is_cache_dir should accept CACHEDIR.TAG file"
        )

    def test_returns_false_when_cachedir_tag_missing(self, tmp_path: Path) -> None:
        """Verify that returns false when cachedir tag missing."""
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        assert is_cache_dir(cache_dir) is False, (
            "is_cache_dir should reject missing tag"
        )

    def test_returns_false_when_cachedir_tag_is_directory(self, tmp_path: Path) -> None:
        """Verify that returns false when cachedir tag is directory."""
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        (cache_dir / CACHEDIR_TAG).mkdir()
        assert is_cache_dir(cache_dir) is False, (
            "is_cache_dir should reject tag directory"
        )


class TestInspectActivity:
    """Tests for inspect_activity."""

    def test_reports_a_recent_artefact(self, tmp_path: Path) -> None:
        """A recent artefact is reported with its mtime."""
        test_file = tmp_path / "recent.txt"
        test_file.write_text("content")
        cutoff_time = time.time() - CUTOFF_SECONDS

        inspection = inspect_activity(tmp_path)

        assert not inspection.uncertain, "a readable target was reported uncertain"
        assert inspection.newest_mtime is not None, "a recent inspection lost its mtime"
        assert inspection.newest_mtime >= cutoff_time, (
            "a recent artefact was not at or after the cutoff"
        )

    def test_reports_an_old_artefact(self, tmp_path: Path) -> None:
        """An old artefact keeps its observed mtime below the cutoff."""
        test_file = tmp_path / "old.txt"
        test_file.write_text("content")
        old_time = time.time() - CUTOFF_SECONDS - 3600
        os.utime(test_file, times=(old_time, old_time))
        cutoff_time = time.time() - CUTOFF_SECONDS

        inspection = inspect_activity(tmp_path)

        assert not inspection.uncertain, "an old artefact was reported uncertain"
        assert inspection.newest_mtime is not None, "an old inspection lost its mtime"
        assert inspection.newest_mtime < cutoff_time, (
            "an old artefact was not before the cutoff"
        )

    def test_reports_an_empty_directory_as_established(self, tmp_path: Path) -> None:
        """An empty target is established, not uncertain."""
        inspection = inspect_activity(tmp_path)

        assert not inspection.uncertain, "an empty target was reported uncertain"
        assert inspection.newest_mtime == float("-inf"), (
            "an empty target did not report negative infinity"
        )

    def test_checks_nested_files(self, tmp_path: Path) -> None:
        """Activity includes every nested artefact."""
        nested = tmp_path / "a" / "b" / "c"
        nested.mkdir(parents=True)
        (nested / "deep.txt").write_text("content")
        cutoff_time = time.time() - CUTOFF_SECONDS

        inspection = inspect_activity(tmp_path)

        assert not inspection.uncertain, "a nested target was reported uncertain"
        assert inspection.newest_mtime is not None, "a nested inspection lost its mtime"
        assert inspection.newest_mtime >= cutoff_time, (
            "a nested recent artefact was not at or after the cutoff"
        )

    def test_checks_files_in_nested_directories(self, tmp_path: Path) -> None:
        """Activity includes files under a nested ``.git`` directory."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        (git_dir / "recent.txt").write_text("content")
        cutoff_time = time.time() - CUTOFF_SECONDS

        inspection = inspect_activity(tmp_path)

        assert not inspection.uncertain, "a git-contained target was reported uncertain"
        assert inspection.newest_mtime is not None, (
            "a git-contained inspection lost its mtime"
        )
        assert inspection.newest_mtime >= cutoff_time, (
            "a git-contained recent artefact was not at or after the cutoff"
        )

    def test_a_file_that_disappears_after_enumeration_is_uncertain(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A file removed after enumeration leaves activity uncertain."""
        test_file = tmp_path / "temp.txt"
        test_file.write_text("content", encoding="utf-8")
        real_stat = Path.stat

        def disappearing(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            """Fail the stat for ``test_file`` after the walk listed it.

            Parameters
            ----------
            path : Path
                Entry whose metadata is requested.
            follow_symlinks : bool, default=True
                Whether a link target's metadata is requested.

            Returns
            -------
            os.stat_result
                The real metadata for every other path.

            Raises
            ------
            FileNotFoundError
                When ``path`` is the file that vanished.
            """
            if path == test_file:
                raise FileNotFoundError(path)
            return real_stat(path, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(Path, "stat", disappearing)

        inspection = inspect_activity(tmp_path)

        assert inspection.uncertain is True, (
            "a file that vanished after enumeration must count as uncertain"
        )
        assert inspection.newest_mtime is None, (
            "a vanished file must not leave a measured mtime"
        )


class TestDeleteDirectory:
    """Tests for delete_directory."""

    def test_deletes_directory_and_contents(self, tmp_path: Path) -> None:
        """Verify that deletes directory and contents."""
        target = tmp_path / "to_delete"
        target.mkdir()
        (target / "file.txt").write_text("content")
        (target / "subdir").mkdir()
        (target / "subdir" / "another.txt").write_text("more content")

        assert delete_directory(target) is True, (
            "delete_directory should delete existing directory"
        )
        assert not target.exists(), "delete_directory should remove directory contents"

    def test_raises_for_nonexistent_directory(self, tmp_path: Path) -> None:
        """Verify that raises for nonexistent directory."""
        target = tmp_path / "does_not_exist"
        with pytest.raises(CleanupError, match="failed to delete"):
            delete_directory(target)

    def test_raises_without_logging_on_rmtree_error(
        self, tmp_path: Path, capfd: pytest.CaptureFixture[str]
    ) -> None:
        """Verify that raises without logging on rmtree error."""
        target = tmp_path / "to_delete"
        target.mkdir()
        error_message = "permission denied"

        with (
            mock.patch(
                "rust_cleanup.filesystem.shutil.rmtree",
                side_effect=OSError(error_message),
            ),
            pytest.raises(CleanupError, match="failed to delete"),
        ):
            delete_directory(target)

        captured = capfd.readouterr()
        assert not captured.err, (
            "delete_directory should leave stderr logging to callers"
        )

    def test_cleanup_returns_delete_error_through_the_outcome(
        self, tmp_path: Path, capfd: pytest.CaptureFixture[str]
    ) -> None:
        """Verify that a failed deletion is returned rather than printed."""
        target = tmp_path / TARGET_DIR
        target.mkdir()
        (target / CACHEDIR_TAG).touch()
        error_message = "permission denied"

        with mock.patch(
            "rust_cleanup.filesystem.shutil.rmtree", side_effect=OSError(error_message)
        ):
            outcome = cleanup_scan_roots(
                (tmp_path,),
                CleanupRun(
                    state_store=StateStore(tmp_path / "state.json"),
                    active_build_detector=InactiveBuilds(),
                    usage_getter=lambda _path: 1.0,
                    identity_getter=lambda _path: synthetic_identity(tmp_path),
                    now=10000,
                ),
            )

        captured = capfd.readouterr()
        assert outcome.scanned == 1, "cleanup_scan_roots should scan target with error"
        assert outcome.deleted == 0, "cleanup_scan_roots should not count failure"
        assert len(outcome.deletion_failures) == 1, (
            "the failed deletion was not returned to the caller"
        )
        failure = outcome.deletion_failures[0]
        assert failure.path == target.resolve(), "the failure named the wrong target"
        assert error_message in failure.message, "the failure dropped its reason"
        assert not captured.out, "the sweep should leave rendering to its caller"
        assert not captured.err, "the sweep should leave rendering to its caller"


class TestScanTargetDirs:
    """Marker-based discovery through the complete, failure-bearing scan."""

    def test_finds_target_with_cachedir_tag(self, tmp_path: Path) -> None:
        """Verify that a cache-marked target is discovered and complete."""
        target = tmp_path / TARGET_DIR
        target.mkdir()
        (target / CACHEDIR_TAG).touch()

        scan = scan_target_dirs(tmp_path)
        assert scan.complete, "the scan reported an inspection failure"
        assert scan.targets == (target,), "the tagged target was not discovered"

    def test_ignores_target_without_cachedir_tag(self, tmp_path: Path) -> None:
        """Verify that an unmarked, evidence-free target is declined."""
        target = tmp_path / TARGET_DIR
        target.mkdir()

        scan = scan_target_dirs(tmp_path)
        assert scan.complete, "the scan reported an inspection failure"
        assert not scan.targets, "an untagged target without evidence was discovered"

    def test_finds_multiple_targets(self, tmp_path: Path) -> None:
        """Verify that every tagged target below the root is discovered."""
        expected = []
        for i in range(3):
            project = tmp_path / f"project{i}"
            project.mkdir()
            target = project / TARGET_DIR
            target.mkdir()
            (target / CACHEDIR_TAG).touch()
            expected.append(target)

        scan = scan_target_dirs(tmp_path)
        assert scan.complete, "the scan reported an inspection failure"
        assert set(scan.targets) == set(expected), "not all tagged targets were found"

    def test_skips_node_modules(self, tmp_path: Path) -> None:
        """Verify that node_modules is not traversed."""
        node_modules = tmp_path / "node_modules"
        node_modules.mkdir()
        target = node_modules / TARGET_DIR
        target.mkdir()
        (target / CACHEDIR_TAG).touch()

        scan = scan_target_dirs(tmp_path)
        assert scan.complete, "the scan reported an inspection failure"
        assert not scan.targets, "node_modules was traversed for targets"

    def test_skips_git_directory(self, tmp_path: Path) -> None:
        """Verify that the .git directory is not traversed."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        target = git_dir / TARGET_DIR
        target.mkdir()
        (target / CACHEDIR_TAG).touch()

        scan = scan_target_dirs(tmp_path)
        assert scan.complete, "the scan reported an inspection failure"
        assert not scan.targets, "the .git directory was traversed for targets"

    def test_does_not_traverse_into_target(self, tmp_path: Path) -> None:
        """Verify that an accepted target ends the search below it."""
        outer_target = tmp_path / TARGET_DIR
        outer_target.mkdir()
        (outer_target / CACHEDIR_TAG).touch()
        inner_target = outer_target / TARGET_DIR
        inner_target.mkdir()
        (inner_target / CACHEDIR_TAG).touch()

        scan = scan_target_dirs(tmp_path)
        assert scan.complete, "the scan reported an inspection failure"
        assert scan.targets == (outer_target,), (
            "the scan traversed into an accepted target"
        )
