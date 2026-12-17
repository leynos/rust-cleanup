# rust-cleanup users' guide

This guide is for Linux developers and operators who want to remove stale Rust
build output across repositories or worktrees. It covers installation, preview,
configuration, diagnostics, and scheduled use. Maintainers should also read the
[developer guide](developers-guide.md)
and [technical design](design-doc.md).

The current command removes whole target directories. Artefact-level pruning
inside retained targets is
[proposed](design-doc.md#11-proposed-combined-target-and-artefact-cleanup) and
tracked in the [draft implementation roadmap](roadmap.md); the proposed
configuration keys and flags are not available yet.

## Install from a checkout

The package requires Python 3.14 or newer on Linux. It reads `/proc` to inspect
build processes and uses advisory filesystem locks. Its runtime dependencies
are all in Python's standard library; Cargo is not required to run the cleaner.
The commands below install the local checkout rather than a published package.

With [uv](https://docs.astral.sh/uv/), run from the repository root:

```bash
uv tool install --python 3.14 .
rust-cleanup --help
```

If the command is not on `PATH`, run `uv tool update-shell` and follow its
instructions, or invoke the executable from the directory printed by
`uv tool dir --bin`.

Alternatively, install into a Python virtual environment:

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/rust-cleanup --help
```

Use the executable from that environment in subsequent examples when choosing
this installation method.

## Preview a cleanup

Start with a specific root. From a project checkout, this previews the current
directory without deleting its build output:

```bash
rust-cleanup --dry-run --verbose .
```

Replace `.` with the directory containing the projects to scan. Several roots
can be supplied in one invocation:

```bash
rust-cleanup --dry-run --verbose "$HOME/Projects" "$HOME/.lody/repos"
```

Each explicitly supplied root must exist and be a readable directory. Omit a
path that is absent on the host. Relative command-line paths resolve against
the current directory.

A dry run reports every currently eligible target in oldest-first order within
each filesystem. It writes neither target deletions nor mode changes. It still
inspects the host and acquires the invocation lock, so it can create a lock
file and its parent directory. A real run performs fresh checks and can stop
when usage recovers, so it can delete fewer targets than the preview lists.

## Run a cleanup

Remove `--dry-run` to apply the policy:

```bash
rust-cleanup --verbose .
```

With no positional roots, the command uses `[scan].roots` from configuration,
or the built-in `~/.lody/repos` and `~/Projects` roots when no list is
configured. A supplied root list replaces the configured roots for that
invocation.

The cleaner permanently removes accepted directory trees. It provides no
recycle bin or undo. Run it as the account that owns the disposable output;
process inspection and deletion permissions affect which targets it preserves.

## Choose scan roots

The optional configuration file is `$XDG_CONFIG_HOME/rust-cleanup/config.toml`,
falling back to `$HOME/.config/rust-cleanup/config.toml`. Only non-empty
absolute `XDG_CONFIG_HOME` values override the fallback. If `HOME` is unusable,
the tool tries the account's home-directory entry.

```toml
[scan]
roots = ["~/.lody/repos", "~/Projects", "/srv/work"]
```

The configured list replaces the defaults, so repeat any default that should
remain covered. `roots = []` requests no discovery. Duplicate and overlapping
roots collapse to the outermost canonical directory.

Configured expressions accept absolute paths and leading `~` or `~/`. They
reject relative paths, empty expressions, and another user's home shorthand.
There is no shell evaluation: `/srv/$WORK` keeps `$WORK` literally, and `*`
does not expand into a wildcard selection.

| Root condition                              | Behaviour                                    |
| ------------------------------------------- | -------------------------------------------- |
| Explicit path missing or not a directory    | Fail with status 1.                          |
| Configured path missing or not a directory  | Report and skip it; scan the other roots.    |
| Built-in default missing                    | Skip it; report it only with `--verbose`.    |
| Root cannot be inspected                    | Refuse the sweep.                            |
| Repeated, nested, or equivalent linked root | Keep the outermost canonical selection once. |

A symbolic link supplied as a root can resolve to a directory. Links found
inside the walk are not traversed for cleanup. The root directory itself is
never a deletion candidate.

## Recognize disposable output

A directory is considered when it is named `target` or contains
`.rustc_info.json`. It is accepted as build output when either:

- It has a recognized `CACHEDIR.TAG` file.
- It contains `.rustc_info.json` and a Cargo profile layout with at least one
  of `.cargo-lock`, `.fingerprint`, `deps`, or `build`.

A custom output name therefore needs `.rustc_info.json` to be considered. A
bare directory name or a marker on an unrelated cache does not automatically
put it in scope. Direct `Cargo.toml` or `.git` entries identify a source tree
and override cache evidence. The marker check does not validate a cache-tag
signature or prove ownership.

Discovery omits symbolic links, source trees, unmarked candidates without
evidence, and lookalikes. Verbose output shows their fixed reasons: `symlink`,
`source-tree`, `unmarked-no-evidence`, and `lookalike`. A run that finds no
target but declined candidates says how many on standard output, and
`--verbose` lists them. The count covers only candidates that discovery
considered and declined; it does not show whether discovery missed disposable
output. A custom output directory without `.rustc_info.json` is never
considered, so it appears in no count.

The walk skips `.git`, `.svn`, `.hg`, `node_modules`, `__pycache__`,
`.pytest_cache`, `.cargo`, and `.rustup`. It does not clean Cargo's downloaded
package cache or installed Rust toolchains.

### Partially cleaned output

A partial cleanup can delete `.rustc_info.json` and Cargo's profile names while
leaving dependency output behind. The base rule above then declines the
directory as `unmarked-no-evidence` or `lookalike`, even though it may still
hold gigabytes of build output. A conservative fallback reconsiders those two
declines; a base decline for a symbolic link or a source tree stays final.

The fallback applies only to candidates discovery already considers, so the
directory must be named `target` or hold `.rustc_info.json`. A custom-named
output directory with neither is still never considered. When the fallback
applies, acceptance requires all of:

- An enclosing Git repository ignores the directory and tracks nothing beneath
  it. A host without Git, a directory outside any repository, or a query that
  fails declines it.
- One bounded walk finds no `Cargo.toml` or `Cargo.lock`, no `.git`, `.hg`,
  `.svn`, or `.bzr`, no symbolic link, and no directory on another device. The
  walk must also list every directory it reaches without exhausting its entry
  budget.
- Content validation proves at least two distinct Cargo artefact families.

The three families are proved by content rather than by name. `fingerprint` is
a Cargo fingerprint record carrying the keys `deps`, `local`, `path`, `profile`,
`rustc`, and `target`. `rustc-output` is a `.rmeta` file with rustc's metadata
magic, or a dep-info `.d` file whose target line names a `.rs` source.
`incremental` is a rustc incremental cache with the `RSIC` magic in
`dep-graph.bin` or `query-cache.bin`.

A revalidated provenance record may replace one missing family, so one live
family plus a fresh record is enough; see
[record verified output](#record-verified-output). Every other safeguard still
runs before deletion, and a declined candidate is left untouched.

The fallback is deliberately conservative and makes no promise of zero false
positives. It declines these real Cargo trees, which are remaining omissions
rather than faults:

- A tree containing `Cargo.toml` anywhere, such as `cargo package` output under
  `target/package/` or trybuild fixtures under `target/tests/`.
- A tree containing any symbolic link, as real PostgreSQL install trees under
  `target/tmp/` do.
- A tree containing a nested repository or any other repository metadata.
- Every candidate on a host without Git, and every candidate outside a
  repository.
- A tree holding only one live family on a filesystem other than ext2, ext3,
  or ext4. Only that family supplies the generation-bearing identity a record
  needs, so no record can be written there to supply the second evidence unit.

`--verbose` names each declined candidate with one fixed reason. When several
rules fail, the reported reason is the structural veto first, then the evidence
count, then Git's answer. A candidate the fallback admitted here but that loses
its evidence before deletion is preserved with the existing `evidence-lost`
reason instead.

| Reason                           | Meaning                                                                    |
| -------------------------------- | -------------------------------------------------------------------------- |
| `fallback-not-git-ignored`       | No repository encloses it, Git is absent, or the query failed.             |
| `fallback-tracked-descendant`    | Git does not ignore it, or cannot confirm it tracks nothing beneath it.    |
| `fallback-source-marker`         | A `Cargo.toml` or `Cargo.lock` lies anywhere beneath the directory.        |
| `fallback-repository`            | Repository metadata (`.git`, `.hg`, `.svn`, or `.bzr`) lies beneath it.    |
| `fallback-symlink`               | A symbolic link lies beneath it.                                           |
| `fallback-cross-device`          | A directory beneath it lives on another device.                            |
| `fallback-unreadable`            | Part of the tree could not be inspected, or the walk budget was exhausted. |
| `fallback-insufficient-evidence` | Fewer than two evidence units, or no validated live artefact family.       |

## Configure retention and pressure

Copy [the configuration example](../examples/config.toml) to the configuration
path, or select it explicitly:

```bash
rust-cleanup --config examples/config.toml --dry-run --verbose .
```

The example contains the built-in retention settings:

```toml
[cleanup.normal]
stale_after = "2h"

[cleanup.pressure]
enter_percent = 80
exit_percent = 75
stale_after = "10m"

[cleanup.critical]
enter_percent = 95
exit_percent = 90
stale_after = "2m"
```

| Mode     | Initial entry           | Recovery requires usage below | Inactive for more than |
| -------- | ----------------------- | ----------------------------- | ---------------------- |
| Normal   | Below 80%               | No recovery target            | 2 hours                |
| Pressure | At least 80%, below 95% | 75%                           | 10 minutes             |
| Critical | At least 95%            | 90%                           | 2 minutes              |

Used capacity is the filesystem's used bytes divided by total bytes. A prior
mode affects the next selection: pressure remains active until usage falls
below its exit threshold, and critical mode remains active at or above its own
exit threshold. Reaching exactly 75% or 90% is insufficient to recover under
the defaults. See the
[transition table](design-doc.md#5-pressure-policy-and-persisted-state) for the
complete default state machine.

Each filesystem has its own plan. Eligible targets are ordered by newest
observed modification time, oldest first, with canonical path breaking ties.
Pressure and critical runs remeasure usage after each successful deletion and
stop when the recovery threshold is crossed. Normal runs apply retention to all
eligible targets. Only filesystems containing discovered output are assessed.

Durations require a positive integer followed by `s`, `m`, or `h`; examples are
`90s`, `10m`, and `2h`. Percentages must be integers from 0 through 100.
Recovery thresholds must be lower than their respective entry thresholds, and
the critical entry threshold must exceed the pressure entry threshold. Activity
at exactly the cutoff remains protected.

Command-line settings override TOML settings, which override defaults:

```bash
rust-cleanup --dry-run --normal-stale-after 4h --pressure-stale-after 20m .
```

Unknown TOML keys fail before deletion. Malformed values also fail unless an
explicit command-line setting replaces them first, because command-line
overrides are applied before the merged settings are validated; an unknown key
is always rejected. A missing config file uses defaults, including when its
path was supplied with `--config`; check the file exists when selecting a
custom policy.

## Record verified output

Use `--trust-output PATH` to vouch for Cargo output the fallback would
otherwise decline for lack of a second family. The command records each named
directory and exits without sweeping:

```bash
rust-cleanup --trust-output /srv/work/crate/target
```

It prints `Recorded verified output: PATH` for each directory it records and
returns 0. It reports `Error: cannot record verified output: PATH` and returns
1 for a directory the platform cannot identify or write; a path that does not
exist, is not a directory, or cannot be inspected fails earlier with the same
status. Any positional roots are validated but not swept when the flag is
given. The record is never a deletion permit. Reclamation still re-runs the Git
rule, every veto, the live-family minimum, and every existing safeguard before
removing anything.

Records live in `$XDG_STATE_HOME/rust-cleanup/provenance`, with the home
fallback to `$HOME/.local/state/rust-cleanup/provenance`. Each canonical path
has one digest-named JSON file in that owner-only directory. A record for a
directory that was removed or replaced no longer matches and is ignored; the
next successful verification of that path rewrites it. A record supplies one
evidence unit only, so it changes the fallback's count and never makes
discovery consider a directory it would otherwise skip. Records are written
with mode `0600` and are created only on a filesystem that can identify a
directory by generation.

A real sweep also records each target it discovers and can identify, because
accepting the layout is itself the first verification. A dry run writes
nothing, including a provenance record.

## Understand preserved targets

The cleaner inspects Linux build processes and probes existing Cargo profile
locks. Immediately before a real deletion it checks build ownership, the lock,
activity, Cargo evidence, and root containment again. An uncertain process
snapshot can preserve every target. Output named by Cargo environment variables
or `--target-dir` is included in ownership detection.

| Protection reason      | Meaning                                                                               |
| ---------------------- | ------------------------------------------------------------------------------------- |
| `active-build`         | A recognized build process may own the output, or process inspection is uncertain.    |
| `cargo-lock`           | A Cargo lock is held or cannot be safely probed.                                      |
| `unknown-activity`     | The newest modification time cannot be established.                                   |
| `revalidation-changed` | Activity changed after planning.                                                      |
| `recent-activity`      | Activity is at or newer than the selected cutoff.                                     |
| `evidence-lost`        | Cargo evidence disappeared, or the path became linked, unresolvable, or out of scope. |
| `usage-unavailable`    | Initial filesystem usage could not be measured.                                       |

A missing lock does not prove that output is idle. These checks reduce races;
they cannot prevent a build starting or a directory changing after the last
check. The tool does not guarantee safety against deliberately concurrent tree
mutation. Dry runs do not perform the final destructive-path checks.

## Read output and exit statuses

Standard output contains the cleanup summary, planned deletions, and verbose
target details. Standard error contains filesystem decisions, warnings, and
JSON events prefixed with `rust-cleanup-event` and a space. `--verbose`
controls target detail; it does not enable or disable the structured events.

Filesystem diagnostics report the mount, usage before and after, previous and
selected modes, cutoff, candidate counts, deletion failures, and recovery
status. In a dry run, deletion counts represent planned removals and recovery
is reported as skipped. When initial usage is unavailable, zero-valued usage
fields are placeholders; the warning and `usage-unavailable` reason explain
that no measurement was obtained.

The structured events contain bounded tokens and counters rather than target
paths or raw exceptions. Human diagnostics can contain paths and error text.
Filtering event records does not make the complete stderr stream path-free.

| Status | Meaning                                                                                                    |
| ------ | ---------------------------------------------------------------------------------------------------------- |
| `0`    | Invocation completed without a fatal error or reported unresolved recovery; also used for lock contention. |
| `1`    | Invalid explicit root, incomplete scan, or a fatal cleanup, lock, or state-save error.                     |
| `2`    | Argument parsing, configuration, or home/configured-root resolution error.                                 |
| `3`    | A processed pressure or critical plan could not establish recovery below its watermark.                    |

Lock contention prints
`rust-cleanup: another invocation already holds the lock`. Status 3 is the
journal-visible emergency condition: the sweep did not reach the recovery
watermark, or could not measure usage after deletion. It can follow the
deletion of safe targets. It reduces exhaustion risk but is not a substitute
for placing disposable build output on a separate filesystem with a hard
capacity boundary.

Status 0 does not guarantee a deletion occurred or that every attempted removal
succeeded. Review the diagnostic `failed` count and warnings. Initial usage
failure can preserve all candidates while returning 0. A failed usage reread
after a deletion leaves recovery unresolved and can return 3. Deletions
completed before an error are not rolled back.

## State, locking, and scheduling

Selected modes persist at `$XDG_STATE_HOME/rust-cleanup/state.json`, falling
back to `$HOME/.local/state/rust-cleanup/state.json`. Empty or relative
`XDG_STATE_HOME` values use the fallback. The file records one selected mode
for each canonical mount point and device identity. Missing state derives fresh
modes; malformed state warns and is ignored. State is private mode `0600` after
a successful replacement. Dry runs do not save state.

A host that has never completed a real sweep has no state file, and that needs
no manual setup. The first completed real sweep derives each filesystem's mode
from its current utilization and saves the file; hysteresis applies from the
following sweep onward. The save does not depend on recovery: a sweep that
returns status 3 because it did not reach a recovery watermark still saves that
filesystem's selected mode, and the next sweep starts from it. A filesystem
whose usage could not be measured keeps no new mode, so a status 3 caused by an
unmeasurable usage reading does not save one.

The invocation lock is `$XDG_RUNTIME_DIR/rust-cleanup.lock` when that variable
is non-empty. Otherwise it is `rust-cleanup.lock` beside the state file. Unlike
config and state overrides, the runtime-directory value is currently used as
supplied: provide an absolute, private directory. A competing command using the
same lock path reports contention and returns 0 without a sweep.

Build-tree leases live in `$XDG_STATE_HOME/rust-cleanup/leases` (with the same
home fallback), and local decision receipts live in
`$XDG_STATE_HOME/rust-cleanup/receipts`. Both are private, owner-controlled
directories outside the default scan roots. See
[coordinate builds with process-lifetime leases](#coordinate-builds-with-process-lifetime-leases).

### Install a systemd user timer

The [service example](../examples/systemd/rust-cleanup.service) and
[timer example](../examples/systemd/rust-cleanup.timer) follow a deployment
role that runs the cleaner from a systemd user timer.[^deployment-role] They
run as the owning user, with the deployment's five-minute interval and reduced
CPU and I/O priority. Installing the Python package alone does not install or
enable these units.

The service assumes the executable is `~/.local/bin/rust-cleanup`. Check
`uv tool dir --bin` and adjust the example if installation used another
location. `%h` is systemd's specifier for the user manager's home directory; it
replaces the absolute home path that Ansible renders.[^systemd-unit]

The example service is:

```ini
[Unit]
Description=Clean stale Rust target directories across configured scan roots

[Service]
Type=oneshot
Nice=10
IOSchedulingClass=idle
ExecStart=/bin/sh -lc 'exec "%h/.local/bin/rust-cleanup"'
```

The login shell matches the deployment, and `exec` makes the cleaner the
service's main process. No positional root or directory-existence guard is
passed: each invocation resolves the configured root list or the built-in
defaults. Keep the shell's `HOME` and XDG values consistent with manual runs so
they share policy history and an invocation lock.

The timer is:

```ini
[Unit]
Description=Run rust-cleanup every 5min

[Timer]
OnActiveSec=5min
OnUnitActiveSec=5min
Unit=rust-cleanup.service

[Install]
WantedBy=timers.target
```

`OnActiveSec` supplies the first deadline after the timer starts;
`OnUnitActiveSec` schedules later deadlines relative to the service's last
activation. These are monotonic deadlines, subject to systemd's timer accuracy,
not wall-clock appointments or a delay measured from cleanup completion.
`Persistent=true` is omitted because catch-up persistence applies to
`OnCalendar` timers.[^systemd-timer]

From the checkout, first preview the same root-selection policy as the service:

```bash
"$HOME/.local/bin/rust-cleanup" --dry-run --verbose
```

After reviewing the preview, install the examples and arm the timer. These
commands enable real cleanup, with the first deadline about five minutes after
timer activation:

```bash
install -Dm644 examples/systemd/rust-cleanup.service "$HOME/.config/systemd/user/rust-cleanup.service"
install -Dm644 examples/systemd/rust-cleanup.timer "$HOME/.config/systemd/user/rust-cleanup.timer"
systemctl --user daemon-reload
systemctl --user enable rust-cleanup.timer
systemctl --user restart rust-cleanup.timer
```

Use `--user` as the owning account, without `sudo`. The example uses the same
unit names as the Ansible role: installing it replaces those files if the host
already has that deployment. On an Ansible-managed host, change the role's
variables or templates instead of maintaining competing copies. A running user
manager is required; whether it remains available after logout depends on host
session and lingering policy. Enabling the timer alone does not establish that
policy.

### Inspect a scheduled run

Check the deadline, service result, and journal:

```bash
systemctl --user list-timers --all rust-cleanup.timer
systemctl --user status rust-cleanup.service rust-cleanup.timer
journalctl --user -u rust-cleanup.service -n 100 --no-pager
```

The journal captures both diagnostics and structured events. A successful
`Type=oneshot` run normally becomes inactive after completing; inspect its
recorded result and the timer's next deadline. Exit status 3 deliberately
remains a service failure signalling unresolved pressure. Do not add
`SuccessExitStatus=3` to hide it. Status 0 can also mean lock contention or
preserved targets, as described under
[exit statuses](#read-output-and-exit-statuses).

### Adjust or disable the schedule

Change both timer intervals together to match the deployment's
`rust_cleanup_timer_interval` setting. After editing either installed unit,
reload and restart the timer:

```bash
systemctl --user daemon-reload
systemctl --user restart rust-cleanup.timer
```

Restarting rearms the activation-relative deadline. Check `list-timers` for a
future deadline after a user-manager restart or a unit update. The Ansible role
restarts an active timer when its units change, starts a stopped timer, and
leaves an unchanged active schedule alone; do not restart it on every status
check.

To bind the service to a specific configuration file, replace its `ExecStart`
line before installation:

```ini
ExecStart=/bin/sh -lc 'exec "%h/.local/bin/rust-cleanup" --config "%h/.config/rust-cleanup/config.toml"'
```

Adjust that path for a custom `XDG_CONFIG_HOME`. This matches the role when
`rust_cleanup_manage_scan_roots` is enabled: the role passes its resolved
`rust_cleanup_config_path` and manages only `scan.roots`, preserving retention
tables. Turning management off leaves the file untouched, so a previously
managed root list continues to override built-in defaults.

To disable future activations:

```bash
systemctl --user disable --now rust-cleanup.timer
```

Stopping the timer does not cancel a cleanup already running. To stop that
service as well:

```bash
systemctl --user stop rust-cleanup.service
```

Cancellation cannot restore deleted output and can interrupt a recursive
removal partway through. A later dry run or timer activation observes the host
again rather than replaying the earlier plan. The timer under `tests/fixtures/`
remains an acceptance-test fixture; use the examples above for installation.

[^deployment-role]: The role is maintained outside this repository and is not
                    publicly available. The examples record its unit shape: a
                    five-minute timer interval and reduced CPU and I/O priority.
[^systemd-unit]: [systemd unit specifiers](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html#Specifiers).
[^systemd-timer]: [systemd timer semantics](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html#OnActiveSec=).

## Coordinate builds with process-lifetime leases

A Cargo build can own its tree for a long time without writing to it, for
example while it waits behind a shared compiler-admission limit. A sweep that
used only inactivity would delete that tree. The `rust-cleanup-lease` command
lets a managed build hold a shared kernel lease on its tree for as long as any
process using the output runs; the cleaner then takes the matching exclusive
lease before deletion.

### Run a workload under a lease

Wrap the build or gate command at its outer launcher, not at each
`RUSTC_WRAPPER` invocation:

```bash
rust-cleanup-lease -- make lint
rust-cleanup-lease -- cargo test --workspace
```

The launcher resolves output settings from its own environment and the wrapped
Cargo command. A Makefile that assigns `CARGO_TARGET_DIR` or passes
`--target-dir` only inside its recipe is invisible to the launcher. Pass the
same directory to the launcher, for example
`CARGO_TARGET_DIR=/work/out rust-cleanup-lease -- make lint`, or keep the
workspace default; otherwise cleanup may treat the recipe's directory as
unleased. Cargo command aliases from `[alias]` or `CARGO_ALIAS_<NAME>` are
refused, because Cargo can expand one to an output directory the launcher never
sees; invoke the expanded command instead. A command that nests Cargo behind
another wrapper, such as `timeout`, `nice`, `setsid`, or `rustup run`, is also
refused, as is a shell command string that runs Cargo through `-c`. Git is
refused as an opaque command runner: its configuration, attributes, and hooks
can run clean filters, external diffs, or aliases that invoke Cargo, so the
launcher cannot establish the output set from the arguments. Run Cargo directly
under the launcher, or use `env` for environment changes and set the output
directory explicitly. A Makefile that invokes Cargo internally remains the
documented recipe-local limitation above.

The launcher resolves Cargo's target directory and, when separate, its build
directory before starting anything. It reads Cargo configuration from
`$CARGO_HOME` and every `.cargo` directory between the filesystem root and the
working directory, then applies command-line, environment, and workspace
defaults. A `--config` option that could redirect output, an unresolvable
workspace, or an unavailable registry refuses the workload before it touches
the tree. `--print-units` shows the resolved units without running anything.

The default waits for a cleaner's exclusive lease. `--no-wait` refuses instead.
Both behaviours are deliberate: a managed builder must not touch the tree until
a deletion it raced has finished.

The registry is `$XDG_STATE_HOME/rust-cleanup/leases`. There is no
per-invocation registry override: participants must share one user, `HOME`, and
`XDG_STATE_HOME`, and therefore one registry marker version. Do not run a
launcher and a cleaner with different environments and expect protection.

### Lifetime and supervisors

The launcher leases the target and build directories together with every
ancestor, so a marker that appears later cannot move the tree outside the
protected set. It passes its lease descriptors into the workload, so the lease
survives an admission wait, compilation, and any supervised tool that still
reads the artefacts. A normal exit releases the lease when the last process
holding a descriptor exits. Killing the launcher does not release it while a
supervised child still runs, and killing every holder releases it immediately;
no PID, timestamp, or heartbeat is consulted.

A systemd supervisor should keep the workload and its output consumers in one
cgroup and use group-wide cancellation. A wrapper that starts the real workload
with `close_fds=True` must pass the descriptors named in
`RUST_CLEANUP_LEASE_FDS`. A detached consumer that outlives the lease without
an explicit handoff breaks the guarantee; fix the supervisor rather than
shortening the lease.

### Cleaner decisions and receipts

Planning and reclamation record `lease-held` when another holder owns the tree
and `lease-unknown` when the identity, registry, or lock capability cannot be
established. Either reason preserves the candidate. Pressure and critical modes
change which unleased trees are eligible, never whether a leased tree may be
removed. Existing process, Cargo-lock, activity, evidence, and scope checks
continue to apply; they are the only protection for unmanaged writers.

Each sweep writes bounded local receipts naming the sweep, candidate path,
selected mode, and decision. Targets preserved before planning are recorded
with decision `target-unresolved` and mode `unknown`. Candidates that a real
run never attempted because the recovery watermark stopped the pass are
recorded with decision `recovery-watermark`; candidates left after usage became
unreadable use `usage-unavailable`. A dry run records every eligible candidate
as `would-delete`, and a completed real run records each removal as `deleted`:

```json
{"decision": "lease-held", "mode": "pressure", "path": "/work/crate/target", "sweep": "run_abc123", "version": 1}
```

Each file is size-capped and only the newest files are retained; a sweep that
reaches the cap writes one truncation marker and omits its later decisions. A
repeated sweep token never reuses a file; a numeric suffix keeps each sweep's
byte cap independent. Receipts never contain command lines, environment values,
or exception text. Exported telemetry keeps path-free counters, including
`protected_lease_held`, `protected_lease_unknown`, and
`protected_path_replaced`.

### Deploy and rehearse

For `dev-env-rocky`, wrap one opted-in gate workload in the deployed launcher
and identify both the installed package revision and the launcher revision.
Rehearse with one queued managed build beside an equally old unleased control:
the build's receipt must say `lease-held` while the control's says `deleted`.
Widen coverage only after the rehearsal succeeds.

Do not disable the timer globally, raise a threshold, or depend on the
admission service as the correctness fix. Roll back the paired launcher and
cleaner integration only after participating work drains; deployment and
publication remain separate operator actions.

The strict guarantee applies only to trees whose writers and cleaner all use
this protocol. Unmanaged writers remain covered by the snapshot checks, and an
ambiguous identity, unsupported filesystem lock capability, or different
registry marker always preserves the tree. Planning reads the kernel lock
table, so the launcher and cleaner must share a PID namespace for a dry run to
observe a shared holder; deletion still takes the exclusive lock.

## Use the Python API

The runtime is importable. The stable surface is the export list of the
`rust_cleanup` package, which includes `main`, `cleanup_scan_roots`,
`CleanupRun`, `CleanupOutcome`, `advisory_lock`, `find_target_dirs`,
`delete_directory`, and `CUTOFF_SECONDS`. `cleanup_scan_roots` does not acquire
the command's invocation lock; pass a path to `advisory_lock` when overlap
matters.

`rust_cleanup.cleanup` is a compatibility facade that preserves the historical
import path. It re-exports only the names in its own `__all__`, which omit
`CUTOFF_SECONDS`: import that constant from `rust_cleanup` or
`rust_cleanup.config`, where it is the normal-mode cutoff, in seconds. The tool
no longer has a fixed staleness window, so `is_stale` and `handle_stale_target`
do not exist. Each sweep selects a retention mode for every filesystem, and
`rust_cleanup.pressure.mode_cutoff` derives that mode's inactivity cutoff.

## Troubleshoot a run

| Symptom                                    | Next action                                                                                                            |
| ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| No candidates found                        | Use `--verbose`; check effective roots and omission reasons. Bare names and unsupported layouts remain untouched.      |
| Every candidate is protected               | Inspect the reasons; restricted `/proc` access can make build ownership uncertain.                                     |
| Status 3                                   | Read the mount's diagnostics, investigate protected output, and free space outside eligible targets if necessary.      |
| Missing custom configuration seems ignored | Check the path exists; missing files deliberately use defaults.                                                        |
| Malformed-state warning                    | Inspect the state file and permissions. Moving it aside discards hysteresis history and derives fresh modes next time. |
| State-save error after cleanup             | Correct directory permissions or storage failure; already removed targets cannot be restored by retrying.              |
| Initial usage unavailable                  | Investigate the filesystem or mount; all its candidates are preserved until usage can be measured.                     |
| Deletion failure                           | Inspect the reported target and error; recursive removal can have partially removed its contents.                      |

For implementation constraints and the remaining concurrency interval, read
[Failure modes and limits](design-doc.md#8-failure-modes-and-limits).

## Command reference

```text
rust-cleanup [OPTIONS] [PATH ...]
```

| Option                             | Purpose                                                                                                                          |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `--help`, `-h`                     | Display the installed command's help.                                                                                            |
| `--dry-run`, `-n`                  | Report the eligible plan without deleting targets or saving modes.                                                               |
| `--verbose`, `-v`                  | Print per-target details and additional root notices.                                                                            |
| `--config PATH`                    | Select an optional TOML configuration file.                                                                                      |
| `--trust-output PATH`              | Record the path as verified output and exit without sweeping; repeat for several paths, and do not combine with sweep arguments. |
| `--normal-stale-after DURATION`    | Override normal-mode inactivity.                                                                                                 |
| `--pressure-enter-percent INTEGER` | Override the pressure entry threshold.                                                                                           |
| `--pressure-exit-percent INTEGER`  | Override the pressure recovery threshold.                                                                                        |
| `--pressure-stale-after DURATION`  | Override pressure-mode inactivity.                                                                                               |
| `--critical-enter-percent INTEGER` | Override the critical entry threshold.                                                                                           |
| `--critical-exit-percent INTEGER`  | Override the critical recovery threshold.                                                                                        |
| `--critical-stale-after DURATION`  | Override critical-mode inactivity.                                                                                               |

Run `rust-cleanup --help` to check the exact surface of the installed version.

The managed launcher has its own reference:

```text
rust-cleanup-lease [OPTIONS] -- COMMAND [ARG ...]
```

| Option          | Purpose                                                              |
| --------------- | -------------------------------------------------------------------- |
| `--help`, `-h`  | Display the installed launcher's help.                               |
| `--no-wait`     | Refuse when the cleaner holds an exclusive lease instead of waiting. |
| `--print-units` | Print the resolved lease units and exit without running the command. |

The launcher exits 0 for success, the workload's status when it ran, 2 for a
refusal before the workload started, and the shell's 126 or 127 statuses for an
executable that cannot be run or found.
