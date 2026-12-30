# Repository layout

`rust_cleanup/` contains the cleanup tool, whose only direct runtime dependency
is Cyclopts. The public exports in `__init__.py` preserve the imported API.
`cli.py` implements the installed `rust-cleanup` command, and
`cli_arguments.py` holds its Cyclopts grammar, imported only when a command
runs, and `cli_converters.py` the option types that must see every occurrence
of an option.

- `scan_config.py`, `scan_root_expressions.py`, `roots.py`, and `xdg.py` resolve
  configuration and scan roots.
- `discovery.py`, `cargo_layout.py`, and `sweep_discovery.py` identify
  disposable Cargo output and refuse source trees. `discovery.scan_target_dirs`
  is the only public tree query and always reports its failure count. See
  [Discovery queries must expose failure](developers-guide.md#discovery-queries-must-expose-failure).
- `fallback.py`, `fallback_survey.py`, `fallback_git.py`, `cargo_artefacts.py`,
  `bounded_reads.py`, and `git_evidence.py` recognize partially cleaned output
  from independent evidence: Git ownership, content-validated Cargo artefact
  families, and a tree-shape veto.
- `provenance.py`, `provenance_store.py`, and `provenance_identity.py` record
  positively verified output directories and revalidate their identity before a
  record is used.
- `pressure.py`, `planning.py`, `plans.py`, and `state.py` select and persist
  filesystem pressure policy.
- `atime_mounts.py` determines whether a mount records access times.
- `artefact_collect.py`, `artefact_layout.py`, `artefact_members.py`, and
  `artefact_manifest.py` find a target's fingerprint groups and date them;
  `artefact_kinds.py` and `artefact_inventory.py` say which may be removed. In
  a combined sweep, `artefact_preview.py` runs them on the walk that plans
  whole targets, `artefact_selection.py` settles each reclaim unit and orders
  what the run's budget keeps, and `render_artefacts.py` prints group summaries.
- `artefact_reporting.py` projects the frozen inventory and terminal records
  into separate counts for operators and library callers. It also brackets each
  real group stage with bounded events through the sweep trace.
- `profile_guard.py` holds one profile's Cargo locks, and `anchored.py` walks
  below a directory by handle; `group_relisting.py` lists a planned group again
  under that guard, and `group_surroundings.py` asks again about the
  directories above its members; `group_removal.py` removes what was listed.
  `group_execution.py` dispatches the fixed plan through `group_batch.py`,
  which binds each group to the acquired unit and enforces stop scopes.
- `active_build.py`, `proc_inspection.py`, `proc_exit.py`,
  `proc_reader.py`, `exec_or_exit.py`, `exit_retry.py`, `path_containment.py`,
  `path_resolution.py`, and `cargo_locks.py` protect live build output.
  `running_programs.py` says whether a program below a directory is running.
  `group_attempt.py` composes that and the other checks with the removal of one
  artefact group.
- `sweep.py`, `sweep_registry.py`, `reclaim.py`, `reclamation.py`,
  `deletion_checks.py`, and `filesystem.py` coordinate and revalidate deletion.
  `filesystem.py` also declares the two deletion ports, `DirectoryDeleter` and
  `LeftoverDeleter`. `removal.py` implements both so that stopping partway is
  recoverable, using `durability.py` (marker, moves and syncs), `freeing.py`
  (the full-disk route) and `holding.py` (recognition); `leftovers.py` finishes
  stopped removals through the second port. `evidence.py` adapts discovery's
  acceptance rule to the reclaimer's evidence port, and `run.py` carries the
  injected run options.
- `lease_identity.py`, `cargo_settings.py`, `cargo_env.py`,
  `cargo_wrapper.py`, `cargo_supervision.py`, `cargo_config.py`,
  `cargo_overrides.py`, `cargo_command.py`, `cargo_workspace.py`,
  `cargo_paths.py`, `cargo_dirs.py`, `lease_policy.py`, `lease_marker.py`,
  `lease_registry.py`, `lease_batch.py`, `lease_inspection.py`,
  `lease_handle.py`, `lease_sidecar.py`, `private_directory.py`, and
  `lease_launcher.py` implement process-lifetime build-tree leases and the
  `rust-cleanup-lease` command; `lease_refusal.py` gives that command its
  bounded refusal marker for callers that wrap it, `lease_workload.py` execs
  the wrapped workload, and `lease_streams.py` owns its standard streams;
  `lease_arguments.py` parses the command line. When the caller asks to run
  past a refusal, `lease_unleased.py` starts the workload, with
  `lease_lock_targets.py`, `lease_unleased_locks.py` and `lease_journal.py`
  naming the trees, holding their locks and recording the run.
- `artefact_contracts.py` and `artefact_vocabulary.py` define the records and
  fixed tokens of combined cleanup. Preview and explicitly enabled removal
  share the retained-target inventory. `group_execution.py` records guarded
  attempts and refreshes usage through the filesystem policy.
- `receipts.py` writes bounded local decision receipts, `render.py` owns human
  rendering, and `trust_output.py` implements `--trust-output`.
- `observability.py`, `sweep_telemetry.py`, and `timing.py` report bounded
  lifecycle telemetry. `metrics.py` composes the optional StatsD sink over the
  same port and applies its warn-once policy, `statsd_lines.py` derives its
  series from the record vocabulary, `statsd_endpoint.py` parses the deployment
  setting into an unset, malformed, or usable outcome, and
  `statsd_transport.py` resolves the endpoint and sends the datagrams.

`tests/` holds imported unit, property, snapshot, and workflow tests alongside
existing repository automation tests and the independent sweep model.
`tests/history_rules.py` predicts expected outcomes; `tests/history_labels.py`
classifies recorded coverage observations. Both are test-only, and production
must not depend on either oracle. `tests/contracts/` holds the symbolic
contracts that `scripts/verify_contracts.py` searches with CrossHair; pytest
does not collect them. In `scripts/`, `contract_source.py` checks harness
declarations, `crosshair_process.py` runs the external tool under a deadline and
`contract_report.py` judges its output. These modules serve the verification
runner only. The workload baseline is `tests/workload_baseline.py`, with
`tests/baseline_admission.py` (which tree its child may sweep),
`tests/baseline_record.py` (the record and the commit it names), and
`tests/baseline_share.py` (the run-unit share of a target);
`tests/test_baseline_record.py` and `tests/test_atime_observe.py` check the
record's writes and the access-time observation. `tests/preview_baseline.py`
measures a dry run with the artefact preview, and
`tests/test_preview_baseline.py` checks its workload, child, and record.
`tests/test_artefact_preview_units.py` holds the preview's settling of reclaim
units over generated targets in any order.
`tests/test_baseline_share_properties.py` checks the run-unit share over
generated targets, and `tests/test_cargo_removal_properties.py` checks that
removing a unit whole takes that unit and nothing else. `tests/fixed_host.py`
starts the command in a child that is given the disk's usage and the process
inspection, for tests that assert what a run does.
`tests/fixtures/rust-cleanup.timer.j2` is a copy of the upstream Ansible timer
template for opt-in host acceptance tests. `examples/systemd/` contains
copyable user service and timer units based on the dev-env-rocky deployment;
installation and operation are documented in the
[users' guide](users-guide.md#install-a-systemd-user-timer). It also holds the
optional metrics collector unit and the service drop-in that enables the export.
`examples/statsd_exporter/mapping.yml` maps the exported series to Prometheus
names; see
[publish metrics for monitoring](users-guide.md#publish-metrics-for-monitoring).
`scripts/` and `.github/` retain the repository's generated automation.

Import provenance and validation conventions are recorded in the
[Developers' guide](developers-guide.md#source-import).

The installed acceptance helpers live under `tests/`. `installed_wheel.py`
binds the source revision, archive and installed code. `installed_support.py`
restricts command invocations to disposable cases and checks the observed
filesystem decision. Only qualification tests use these ports.

The installed corpus and recovery tests share `test_installed_files.py` for
identity, timestamp and exact path comparisons. The Cargo command port,
compiler record parser and mixed-age checks in `test_installed_cargo_*.py`
serve only the serial, offline recovery scenarios. The command port uses the
wheel helper for separate output streams and a private environment. The
production command imports none of these helpers.

The supervised lease path uses `lease_custody.py` for process supervision,
`custody_protocol.py` for offer translation, `custody_policy.py` for pure
compatibility decisions, `custody_arm.py` for arm packet receipt and descriptor
ownership, `custody_scope.py` for cgroup validation and `custody_fences.py` for
durable registry interlocks. Kernel operations are provided by
`custody_environment.py`. `custody_process.py` groups injectable fork, session,
descriptor-discovery and report operations, while `custody_diagnostics.py`
records bounded diagnostic categories. `lease_preflight.py` decides whether a
launch can proceed before refusal markers are written.

The `tests/installed_lane_*.py` helpers and `tests/installed_qualification.py`
drive the isolated installed Cargo lane; see
[its scope and reuse policy](developers-guide.md#isolated-installed-cargo-qualification).
The workflow is `.github/workflows/installed-cargo.yml`. Its native run uses
one hosted runner and the existing installed recovery tests. Curated evidence
is uploaded from an expiring scratch task; build output stays in the worktree.
The qualification-only `installed_native_commands`, `installed_utf8`,
`installed_lane_junit` and `installed_junit_budget` helpers retain exact
command protocols and bound intermediate capture and pinned pytest report
production. They reuse the existing command deadline and outcome reporters,
without adding a cleaner runtime dependency or a general process port.

The neutral installed-test foundation is `installed_contract` (refusals and
byte limits), `installed_stream` (bounded text) and `installed_capture`
(catalogued isolated commands). Both the wheel verifier and lane use it; the
wheel verifier imports no lane module. `installed_native_versions` owns the
unchanged revision table shared by execution and validation.
`test_installed_dependencies` checks these directions in fresh interpreters.
`test_installed_qualification_cli` and its feature exercise actual CLI
refusals, including real filesystem retirement failure followed by publication
refusal. `test_installed_bound_properties` records finite generated contracts.

The compiler-free capability slice of installed qualification lives in
`tests/managed_capability*.py`, with bounded command, identity, resource,
fixture and separate packet responsibilities described in the
[developer guide](developers-guide.md#compiler-free-managed-qualification-capability).
Its matching tests, behavioural feature and explicitly synthetic JSON inputs
remain in the top-level test tree. No helper is a production account manager or
a second compiler-admission convention.

The compiler-free capability helpers also include managed_creation_diagnostic
for the fixed initial no-output observation and capability_command_support for
verified CmdMox interception. Their controls remain under tests. Existing
isolation_support owns the private missing launcher; Commands execution is
disabled by default outside the admitted composition. See the
[containment decision](design/capability-command-containment.md) for scope and
reuse rules. None of these test helpers is an application cleaner extension.

`managed_capability_precreation` gathers the small source/home, image and
standalone-controller observations. The existing managed_capability_identity
module owns their pure record predicates alongside hosted provenance. Their
matching owned-file and trapped-command controls live in
`test_capability_precreation.py`; interrupted recovery controls live in
`test_capability_recovery.py`. The minimal skeleton marker is committed below
`tests/fixtures/managed-capability/home-skeleton/`. No helper supplies a
generic privileged reader or a new application cleanup strategy.
