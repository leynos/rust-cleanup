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
  is the only public tree query and always reports its failure count.
  `omissions.py` reports the candidates declined, links among them.
  `candidates.py` judges one candidate directory. `scan_errors.py` classifies
  traversal errors into vanished paths and classed failures, and
  `scan_tally.py` totals them for one walk. See
  [Discovery queries must expose failure](developers-guide.md#discovery-queries-must-expose-failure).
- `fallback.py`, `fallback_survey.py`, `fallback_entries.py`, `read_notices.py`,
  `fallback_git.py`, `cargo_units.py`, `unit_evidence.py`, `cargo_artefacts.py`,
  `bounded_reads.py`, and `git_evidence.py` recognize partially cleaned output
  from independent evidence: Git ownership, content-validated Cargo artefact
  families, and a tree-shape veto.
- `provenance.py`, `provenance_store.py`, and `provenance_identity.py` record
  positively verified output directories and revalidate their identity before a
  record is used.
- `pressure.py`, `planning.py`, `plans.py`, and `state.py` select and persist
  filesystem pressure policy.
- `atime_mounts.py` reads what the kernel says of the mount holding a
  directory and `atime_policy.py` decides whether it records access times, for
  the unimplemented combined cleanup.
- `active_build.py`, `proc_inspection.py`, `proc_exit.py`,
  `proc_reader.py`, `exec_or_exit.py`, `exit_retry.py`, `path_containment.py`,
  `path_resolution.py`, and `cargo_locks.py` protect live build output.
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
  fixed tokens of the unimplemented combined cleanup. The command uses only
  `TargetInventory`, for a target's activity, with the reason why it lists no
  groups. The group records are not used yet.
- `receipts.py` writes bounded local decision receipts, `render.py` owns human
  rendering, and `trust_output.py` implements `--trust-output`.
- `observability.py`, `event_vocabulary.py`, `sweep_telemetry.py`, and
  `timing.py` report bounded lifecycle telemetry. `metrics.py` composes the
  optional StatsD sink over the same port and applies its warn-once policy,
  `statsd_lines.py` derives its series from the record vocabulary,
  `statsd_endpoint.py` parses the deployment setting into an unset, malformed,
  or usable outcome, and `statsd_transport.py` resolves the endpoint and sends
  the datagrams.

`tests/` holds imported unit, property, snapshot, and workflow tests alongside
existing repository automation tests and the independent sweep model.
`tests/history_rules.py` predicts expected outcomes; `tests/history_labels.py`
classifies recorded coverage observations. Both are test-only, and production
must not depend on either oracle. `tests/contracts/` holds the symbolic
contracts that `scripts/contract_manifest.py` lists and CrossHair searches;
pytest does not collect them. In `scripts/`, `contract_source.py` checks
harness declarations, `contract_search.py` searches a harness or one claim,
`crosshair_process.py` runs the external tool and `contract_report.py` judges
its output. `verify_contracts.py` is the runner, and `spread_contracts.py`
searches each required claim at many environment sizes. These modules serve
symbolic verification only. `process_run.py` runs one command under a deadline,
for that runner and for the test harness's `tests/checked_run.py`. The workload
baseline is `tests/workload_baseline.py`, with `tests/baseline_admission.py`
(which tree its child may sweep), `tests/baseline_record.py` (the record and
the commit it names), and `tests/baseline_share.py` (the run-unit share of a
target); `tests/test_baseline_record.py` and `tests/test_atime_observe.py`
check the record's writes and the access-time observation.
`tests/test_baseline_share_properties.py` checks the run-unit share over
generated targets, and `tests/test_cargo_removal_properties.py` checks that
removing a unit whole takes that unit and nothing else. `tests/fixed_host.py`
starts the command in a child that is given a half-full disk and an empty
process detector, which finds no build and reads no processes, for tests that
assert what a run does. `tests/fixtures/rust-cleanup.timer.j2` is a copy of the
upstream Ansible timer template for opt-in host acceptance tests.
`examples/systemd/` contains copyable user service and timer units based on the
dev-env-rocky deployment; installation and operation are documented in the
[users' guide](users-guide.md#install-a-systemd-user-timer). It also holds the
optional metrics collector unit and the service drop-in that enables the export.
`examples/statsd_exporter/mapping.yml` maps the exported series to Prometheus
names; see
[publish metrics for monitoring](users-guide.md#publish-metrics-for-monitoring).
`scripts/` and `.github/` retain the repository's generated automation.

Import provenance and validation conventions are recorded in the
[Developers' guide](developers-guide.md#source-import).

The supervised lease path uses `lease_custody.py` for process supervision,
`custody_protocol.py` for offer translation, `custody_policy.py` for pure
compatibility decisions, `custody_arm.py` for arm packet receipt and descriptor
ownership, `custody_scope.py` for cgroup validation and `custody_fences.py` for
durable registry interlocks. Kernel operations are provided by
`custody_environment.py`. `custody_process.py` groups injectable fork, session,
descriptor-discovery and report operations, while `custody_diagnostics.py`
records bounded diagnostic categories. `lease_preflight.py` decides whether a
launch can proceed before refusal markers are written.
