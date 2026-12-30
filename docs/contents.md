# Documentation contents

[Documentation contents](contents.md) indexes the rust-cleanup guides and
engineering references.

## Project guides

- [Five roots and pending custody](design/combined-root-matrix-2026-12-30.md)
  records the joined root controls, serial matrix and installed trials.

- [Pending custody evidence](design/combined-custody-2026-12-30.md) records
  the joined matrix and the new installed recovery trials.

- [Combined policy evidence](design/combined-matrix-2026-12-30.md) records
  reachable pairs and the limits of the serial qualification.

- [Unreleased changes](release-notes.md) describe the opt-in candidate.

- [Technical design](design-doc.md) explains the implemented architecture,
  deletion guards, verification targets, and the proposed combined sweep.

- [Repository layout](repository-layout.md) describes the cleanup modules and
  test assets.
- [Verification inventory](verification-inventory.md) maps each generated
  property to what it asserts and leaves uncovered.
- [User guide](users-guide.md) covers installation, scan roots, retention,
  diagnostics, and scheduled operation.
- [Example configuration](../examples/config.toml) provides the default roots
  and retention policy in a reusable TOML file.
- [systemd service](../examples/systemd/rust-cleanup.service) and
  [timer](../examples/systemd/rust-cleanup.timer) provide deployment examples
  explained in the user guide.
- [Developer guide](developers-guide.md) explains the contributor workflow and
  points maintainers to script automation standards.
- [Migration guide](v0-1-0-migration-guide.md) records the change from the
  generated greeting package to the imported tool.
- [Documentation style guide](documentation-style-guide.md) defines the
  spelling, structure, Markdown, Architecture Decision Record (ADR), Request
  for Comments (RFC), and roadmap conventions used by this documentation set.

## Decisions and implementation planning

- [Draft roadmap](roadmap.md) sequences combined target and artefact cleanup
  through compatibility, preview, mutation, pressure, and deployment gates.
- [Accepted ADR 003](adr-003-statsd-metrics-export.md) records the choice to
  publish bounded telemetry over StatsD to a host-local exporter.
- [Accepted ADR 002](adr-002-process-lifetime-build-tree-leases.md) records the
  process-lifetime lease protocol shared by managed builds and the cleaner.
- [Accepted ADR 001](adr-001-combined-target-and-artefact-cleanup.md) compares
  integration choices and records the accepted shared-inventory design.
- [Accepted ADR 004](adr-004-conservative-partial-output-evidence.md) records
  the conservative fallback for partially cleaned output and its provenance
  lifecycle.
- [Accepted ADR 005](adr-005-cyclopts-cleaner-command-line.md) records the
  move of the cleaner's command line to Cyclopts and the first direct runtime
  dependency.
- [Proposed artefact policy](design/artefact-policy-proposal.toml) shows TTL
  in whole days, default `2d`; it is not a current config.
- [Combined-sweep contract cases](design/combined-sweep-cases.json) specify
  TTL, timestamp, name, planning, and recovery witnesses for implementation.
- [Isolated installed Cargo qualification](developers-guide.md#isolated-installed-cargo-qualification)
  explains the exact-candidate hosted lane and independent artefact
  verification.
- [Bounded current installed recovery](design/combined-bounded-installed-2026-12-28.md)
  preserves the repaired command/report protocol and exact23-member native
  readback.
- [Joined installed recovery receipt](design/combined-bounded-installed-2026-12-30.json)
  records the hosted comparison after custody integration.
- [Earlier producer installed recovery](design/combined-current-producer-installed-2026-12-28.md)
  binds the repaired hosted candidate, native provenance and downloaded
  evidence.
- [Installed Cargo recovery](design/installed-cargo-2026-12-28.md) records
  the tested wheel, exact effects and rebuilds on both certified layouts.
- [Installed companion custody](design/installed-companion-custody-2026-12-28.md)
  records the exact source/wheel pair, real scope loss and remaining gates.
- [Joined Cargo recovery](design/installed-cargo-2026-12-30.md) records the
  repeated installed trials after the mixed-mode integration.

- [Combined producer companion custody](design/combined-current-producer-custody-2026-12-28.md)
- [Repaired producer companion custody](design/repaired-producer-custody-2026-12-28.md)
  records the repaired runtime, source observations and installed acceptance.

- [Installed neutral boundaries](design/installed-neutral-boundaries-2026-12-28.md)
  records dependency, actual failure-CLI and finite contract controls.

## Engineering practice

- [Refreshed producer companion acceptance](design/current-producer-custody-2026-12-28.md)
  records the checkout and installed-wheel custody witness and its limits.

- [Complexity antipatterns and refactoring strategies](complexity-antipatterns-and-refactoring-strategies.md)
  explains cognitive complexity, the bumpy-road antipattern, and refactoring
  approaches for maintainable code.
- [Local validation of GitHub Actions with act and pytest](local-validation-of-github-actions-with-act-and-pytest.md)
  explains how to validate workflow behaviour locally before relying on remote
  Continuous Integration (CI) runs.
- [Scripting standards](scripting-standards.md) explains the preferred Python
  scripting stack, command execution patterns, and test expectations for helper
  scripts.

The
[current-producer combined matrix repeat](design/combined-current-producer-matrix-2026-12-28.md)
records the source-only replay after the repaired producer carry.

- [Installed qualification bounds controls](design/installed-qualification-bounds-2026-12-28.json)
  and
  [qualification phase controls](design/installed-qualification-phases-2026-12-28.json)
  records the source-only protocol, capture and pinned pytest repair, with
  actual child-process controls and eight restored faults. Native qualification
  remains a separate exact-candidate receipt.

- [Joined roots and custody source candidate](design/managed-candidate-integration-2026-12-29.md):
  exact source-integration gates and the separate blocked managed-native
  boundary.

- [Shared qualification packet bookkeeping](design/qualification-packet-bookkeeping.md)
- [Compiler-free capability source controls](design/managed-capability-source-controls-2026-12-29.md)
- [Compiler-free command repair controls](design/managed-capability-command-repair-2026-12-29.md)
- [Capability command containment](design/capability-command-containment.md)
- [Minimal capability source controls](design/managed-capability-home-controls-2026-12-29.json)
- [Capability source refinements and review receipt](design/managed-capability-refinement-controls-2026-12-29.json)
- [Hosted copied-home attribute refusal](design/managed-capability-attribute-refusal-2026-12-29.json)
- [Strict lease migration](users-guide.md#trial-supervised-leases) describes
  cleaner-first rollout, matched adapters and rollback after custody drains.
