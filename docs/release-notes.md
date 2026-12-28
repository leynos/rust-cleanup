# Unreleased combined cleanup

This candidate adds opt-in group removal in retained Rust targets. Preview with
`rust-cleanup --dry-run --artefacts PATH`. To apply the policy to the same
roots, use `rust-cleanup --artefacts PATH`. The second command makes a new
selection. Check that the selected roots belong to you. Use `--no-artefacts`
for whole targets only.

Whole targets take precedence. An invalidated whole operation never opens that
target to a second attempt through its descendants. The default group age is
two days even in critical mode. A build script run unit, ambiguous layout or
unavailable last-use evidence keeps the group. A busy unit or profile can
prevent any progress.

Both strategies stop at the same measured recovery threshold on each
filesystem. A partially removed group can contribute to recovery while still
counting as failed. Follow a partial failure with an ordinary Cargo build.
Status 3 signals unresolved pressure, including a lost usage reading. Existing
target counts exclude groups. See the [users' guide](users-guide.md) for
diagnostics and limits.

The [installed recovery trials](design/installed-cargo-2026-12-28.md) passed on
five Cargo versions on XFS with relatime. Concurrent writers and scheduled
service acceptance remain separate release gates. This candidate has not been
published or deployed.
