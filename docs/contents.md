# Documentation contents

[Documentation contents](contents.md) indexes the rust-cleanup guides and
engineering references.

## Project guides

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

- [Proposed RFC 0001](rfcs/rfc-0001-cleaner-plugins.md) proposes plugins that
  clean other kinds of disposable data in the same sweep; it is not implemented.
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
- [Execution plan for roadmap 1.3.2](execplans/roadmap-1-3-2.md) records how
  the default-threshold and age claims and the environment-size spread were
  built.
- [Execution plan for roadmap 2.1.1](execplans/roadmap-2-1-1.md) records how
  the reusable target inventory was built.
- [Execution plan for roadmap 2.2.1](execplans/roadmap-2-2-1.md) records how
  the artefact settings and day durations were built.
- [Execution plan for roadmap 2.1.2](execplans/roadmap-2-1-2.md) records how
  the fingerprint group inventory is being built.
- [Artefact policy](design/artefact-policy-proposal.toml) shows the artefact
  TTL in whole days, default `2d`; the settings are accepted and checked but
  have no effect yet.
- [Combined-sweep contract cases](design/combined-sweep-cases.json) specify
  TTL, timestamp, name, planning, and recovery witnesses for implementation.
- [Producer custody acceptance](design/current-producer-custody-2026-12-28.md)
  records the checkout and installed-wheel custody witness and its limits.
- [Repaired producer custody](design/repaired-producer-custody-2026-12-28.md)
  records the repaired runtime, source observations and installed acceptance.

## Engineering practice

- [Complexity antipatterns and refactoring strategies](complexity-antipatterns-and-refactoring-strategies.md)
  explains cognitive complexity, the bumpy-road antipattern, and refactoring
  approaches for maintainable code.
- [Local validation of GitHub Actions with act and pytest](local-validation-of-github-actions-with-act-and-pytest.md)
  explains how to validate workflow behaviour locally before relying on remote
  Continuous Integration (CI) runs.
- [Scripting standards](scripting-standards.md) explains the preferred Python
  scripting stack, command execution patterns, and test expectations for helper
  scripts.

- [Strict lease migration](users-guide.md#trial-supervised-leases) describes
  cleaner-first rollout, matched adapters and rollback after custody drains.
