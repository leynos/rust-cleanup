# rust-cleanup technical design

- **Status:** Implemented design in sections 1–10, 12, and 4.1; proposed
  combined cleanup in section 11.
- **Audience:** Maintainers, reviewers, and Linux operators.
- **Updated:** 2026-12-17.
- **Implementation baseline:** Source imported in `c13079c`, with spelling
  corrections in `b7b9d05`; Python 3.14 or newer. Process-lifetime build-tree
  leases are recorded in
  [ADR 002](adr-002-process-lifetime-build-tree-leases.md), and conservative
  evidence for partially cleaned output in
  [ADR 004](adr-004-conservative-partial-output-evidence.md).
- **Scope:** Discovery, planning, reclamation, persistence, reporting,
  process-lifetime build-tree leases, and a proposed combined target/artefact
  sweep.
- **Companion documents:** See [documentation contents](contents.md).

## 1. Problem and scope

Rust build output accumulates across repositories and worktrees. Cleaning one
workspace with `cargo clean` removes its generated output, but does not select
stale output across several directory trees according to filesystem capacity.
`rust-cleanup` supplies that selection policy: discover output once across the
configured roots, group it by backing filesystem, and reclaim eligible targets
oldest first. Cargo's own cleanup remains the alternative for deliberate
workspace or package cleanup.[^cargo-clean]

The tool must distinguish disposable build output from source trees, preserve
active or uninspectable targets, and explain why a candidate survived. Capacity
policy changes the inactivity threshold; it does not bypass the deletion
checks. Normal mode performs routine retention. Pressure and critical modes
stop once measured usage falls below their recovery watermarks.

The implementation is a synchronous, single-invocation Python command. It uses
standard-library adapters for filesystems, Linux process inspection, advisory
locks, and JSON persistence. It does not invoke Cargo, manage Cargo's package
cache, provide a daemon, or install a scheduler. Ansible provisioning remains
in the source `dev-env-rocky` repository.[^package]

Sections 1–10 record existing decisions. Section 11 proposes combined
whole-target and artefact cleanup, with its decision gate recorded separately
in ADR 001; it has not been implemented.

## 2. Terminology and operating assumptions

| Term                | Meaning                                                                          |
| ------------------- | -------------------------------------------------------------------------------- |
| Scan root           | An effective directory boundary selected for this invocation.                    |
| Candidate           | A directory considered because it is named `target` or holds `.rustc_info.json`. |
| Accepted output     | A candidate that passes the Cargo-evidence classification.                       |
| Filesystem identity | A canonical mount point paired with its device number.                           |
| Activity            | The newest observed modification time in an accepted output tree.                |
| Mode                | The normal, pressure, or critical retention policy for a filesystem.             |
| Recovery watermark  | The used-capacity percentage a pressure mode must fall below.                    |

The deletion boundary is a user's explicitly selected or configured directory
set. The operating assumption is a Linux development host where the invoking
account can inspect its build processes and remove its disposable output.
Process inspection uses `/proc`; `fcntl` locks coordinate cooperating
processes. The package therefore does not establish Windows or macOS
support.[^process]

A marker or Cargo-shaped directory is evidence used by the classifier, not
proof of ownership. Modification times are observations, not a build-completion
protocol. The design reduces accidental deletion through repeated checks; it
does not establish safety against an actor that deliberately changes the tree
between the final check and removal. Section 8 states the remaining races.

## 3. Architecture and sweep flow

The CLI validates inputs, composes adapters, acquires the invocation lock, and
renders the returned outcome. The sweep coordinates discovery, planning, and
reclamation without printing human-readable output. `CleanupRun` supplies
replaceable clocks, process detectors, filesystem operations, state storage,
and event emission. The domain defines the ports: `UsageGetter`,
`IdentityGetter`, and `DirectoryDeleter` for filesystem operations;
`ActivityGetter`, `EvidenceChecker`, and `ScopeResolver` for the reclamation
questions; `ActiveBuildDetector` and `LockProbe` for build ownership;
`EventPort` for telemetry; and `Monotonic` for time. `sweep.py` composes the
live adapters, and tests substitute scripted ones. These boundaries let
verification introduce changes between planning and deletion without depending
on a live build.[^sweep]

Figure 1 shows the normal control flow. Input and adapter failures can leave
this flow through the error contracts in section 8.

```mermaid
flowchart TD
    CLI[Validate explicit paths and load configuration] --> Roots[Select and collapse scan roots]
    Roots --> Lock{Acquire invocation lock}
    Lock -->|Busy| Noop[Report contention and exit 0]
    Lock -->|Acquired| Snapshot[Load state and snapshot build processes]
    Snapshot --> Discover[Discover output across all roots]
    Discover --> Complete{Scan complete?}
    Complete -->|No| Abandon[Exit 1 without deletion or state save]
    Complete -->|Yes| Group[Confine targets and group by filesystem]
    Group --> Plan[Measure usage and plan oldest first]
    Plan --> Dry{Dry run?}
    Dry -->|Yes| Preview[Report eligible plan without deletion]
    Dry -->|No| Guard[Recheck build, lock, activity, evidence, scope]
    Guard --> Delete[Delete permitted targets and check recovery]
    Delete --> Save[Persist selected modes]
    Preview --> Report[Render diagnostics and outcome]
    Save --> Report
```

*Figure 1: One locked invocation discovers all roots before processing their
backing filesystems.*

An incomplete directory scan ends the sweep before deletion or state saving. An
individual target whose filesystem cannot be identified is instead preserved
with a warning; identified targets can still proceed. This distinction
separates an untrusted discovery result from a known target that cannot be
assigned a policy. Filesystems without discovered targets receive no capacity
assessment.[^sweep]

## 4. Configuration, roots, and discovery

Configuration precedence is command-line retention options over TOML values
over built-in defaults. Root selection separately chooses positional CLI paths
over `[scan].roots` over `~/.lody/repos`, `~/Projects`, `~/scratch`,
`~/worktrees` and `~/work`. A configured list replaces the defaults, including
when it is empty. The validated
[configuration example](../examples/config.toml) records the default settings.
The complete operator reference belongs in the [users' guide](users-guide.md).

Configured root expressions accept absolute paths and leading `~` or `~/`. They
reject relative paths and another user's home shorthand. Environment references
remain literal: `/srv/$WORK` names that literal directory. CLI relative paths
resolve against the invoking working directory. Selection canonicalizes and
collapses duplicate and nested roots to avoid repeated walks.[^roots]

An explicit missing or non-directory root fails the command. A configured
missing or non-directory root is reported and skipped. Missing built-in
defaults are counted on every run. Only verbose output names them. A default
resolving to the home or an ancestor is invalid, because it would extend the
sweep to unrelated files. Inspection failures, including an unreadable root or
a symbolic link loop, fail the selection or scan rather than silently narrowing
it. Explicit status reads preserve that distinction under Python 3.14, whose
path predicates suppress operating-system errors.[^pathlib]

The CLI emits one bounded `root_selection` record before taking the lock. For a
completed selection the effective, absent, invalid and deduplicated counts
partition requested entries. An explicit rejection ends validation immediately
and classifies just the offending entry. All other arguments are withheld from
use and the effective count is zero. The single discovery pass counts
incomplete roots separately from failed inspections. A root with two failures
counts once as failed. A selected holding directory is left unentered without
an inspection failure. It contributes to neither walk count. A refused lock
produces no discovery record. Classify each built-in alias to home or an
ancestor as unsafe before deduplication. If the strict home check fails,
withhold all usable defaults and refuse the sweep.

Discovery considers directories named `target` and directories containing
`.rustc_info.json`. It does not treat every marked cache as Rust output. A
candidate the base rule declines as `unmarked-no-evidence` or `lookalike` may
be reconsidered by the conservative fallback in
[section 4.1](#41-conservative-evidence-for-partially-cleaned-output). For a
considered directory, classification applies this order:[^discovery]

1. Refuse a symbolic link.
2. Refuse direct source markers `Cargo.toml` or `.git`.
3. Accept a recognized `CACHEDIR.TAG` file.
4. Otherwise require `.rustc_info.json` and profile evidence: at least one of
   `.cargo-lock`, `.fingerprint`, `deps`, or `build`, including the supported
   nested target/profile layout.
5. Record a fixed omission reason when evidence is insufficient.

This is a structural heuristic, not a parser for Cargo's internal metadata or a
cache-tag signature validator. Source markers take precedence over cache
markers. A directory accepted by step 3 or 4 is not surveyed further: the
fallback's recursive vetoes do not apply to it. The walk excludes `.git`,
`.svn`, `.hg`, `node_modules`, `__pycache__`, `.pytest_cache`, `.cargo`, and
`.rustup`; it does not traverse directory links. A linked destination can be
inspected to classify an omission, without walking it for deletion. The
selected scan root itself is never a deletion candidate.

`scan_target_dirs` is the only public query over the tree, and it returns a
`DiscoveryScan` that carries the target list, the declined candidates, and the
count of the scan's own inspections that failed. `complete` means that count is
zero for the directories the walk examines; deliberately skipped directories
and directories below an accepted target are not walked. Optional fallback
evidence that cannot be inspected is recorded as a `fallback-unreadable`
omission rather than a failure, so a complete scan can carry one. There is
deliberately no query that returns a bare target list, because such a list
would look complete even when the scan was not. The
[developers' guide](developers-guide.md#discovery-queries-must-expose-failure)
records the rule for new discovery code.

### 4.1. Conservative evidence for partially cleaned output

A partial cleanup can remove `.rustc_info.json` and Cargo's profile names while
leaving dependency output. The fallback therefore recognizes such a directory
only when three independent signals agree, and it never strengthens a base
decline for a symlink or a source tree. `RECONSIDERABLE` in `cargo_layout.py`
names the two base tokens the fallback may revisit.

Git must own the enclosing repository, ignore the candidate, and track no file
at any depth beneath it. The working tree's own view is used, so a linked
worktree reports its own root. A candidate outside any repository is declined
rather than guessed.

The vetoes below apply only to a directory the fallback admits. A target the
base rule accepts may hold a manifest, a link, repository metadata, or any
number of entries, as ordinary Cargo output does, and is not walked for them.

The tree must hold no veto: no `Cargo.toml` or `Cargo.lock`, no repository
metadata, no symbolic link, no cross-device entry, and no unlistable directory.
A veto is final, because deleting a checkout costs far more than leaving output
behind.

At least two validated Cargo artefact families must agree. `cargo_artefacts.py`
proves each by content: a Cargo fingerprint record by its JSON keys; rustc
output by the `rust` metadata magic or a dep-info target naming a Rust source;
and an incremental cache by rustc's `RSIC` magic in a session's `dep-graph.bin`
or `query-cache.bin`. `MINIMUM_FAMILIES` is two, so two distinct families must
agree and one torn file cannot authorize a deletion.

A provenance record may replace one missing family. `provenance_identity.py`
reads the ext4 inode generation through unprivileged `name_to_handle_at`, and
`provenance.py` revalidates the canonical path, device, inode, and generation
before the record counts. A recreated directory that reuses the inode number
has a different generation, so it is rejected. `provenance_store.py` writes one
digest-named record per path into a private owner-only directory, atomically,
so a failed enrolment leaves nothing usable. Records are created by
`--trust-output` and by every sweep that accepts a target, and a stale record
is ignored and rewritten rather than trusted.

The verdict is a pure function over a `FallbackObservation`; the single bounded
walk that gathers it lives in `fallback_survey.py`, and the Git query in
`git_evidence.py`. Because the verdict is a value, discovery and the
pre-deletion re-check ask the same rule of the same tree. A fallback-admitted
candidate is therefore re-checked on the same evidence immediately before
deletion.

`DiscoveryScan.base_accepted` records which targets the base rule accepted. The
sweep re-checks those, and enrols them, by the base rule alone. Every other
path gets the fallback and its vetoes, including a fallback-admitted directory
that has since gained a cache marker and would pass the base rule. A path the
record does not name is therefore treated strictly. A directory that becomes a
checkout or gains a link is always preserved. A directory that loses a family
is preserved only when the evidence that remains no longer satisfies the
admission rule: two families that drop to one leave one live family, which with
a matched record still meets the minimum, so such a candidate is not preserved
for that reason alone.

The fallback declines genuine output that contains a manifest or a link, needs
Git, and records provenance only on ext4. Those boundaries are deliberate and
are recorded as remaining omissions in the users' guide; the aim is a
conservative, testable increase in coverage, not zero false positives.

## 5. Pressure policy and persisted state

Usage is `used / total * 100` from `shutil.disk_usage`; zero total capacity is
unmeasurable. A filesystem's policy uses its persisted mode when available,
otherwise it derives a mode from the current reading. The following table
states the default transitions; configured thresholds replace these numbers.

| Previous mode    | Used capacity           | Selected mode |
| ---------------- | ----------------------- | ------------- |
| Absent or normal | Below 80%               | Normal        |
| Absent or normal | At least 80%, below 95% | Pressure      |
| Absent or normal | At least 95%            | Critical      |
| Pressure         | Below 75%               | Normal        |
| Pressure         | At least 75%, below 95% | Pressure      |
| Pressure         | At least 95%            | Critical      |
| Critical         | At least 90%            | Critical      |
| Critical         | At least 75%, below 90% | Pressure      |
| Critical         | Below 75%               | Normal        |

A pressure sweep requires usage strictly below 75% to recover; a critical sweep
requires strictly below 90%. Equality does not recover. Default inactivity
windows are two hours, ten minutes, and two minutes respectively. Eligibility
requires activity strictly older than the cutoff. Candidates at the cutoff
remain protected.[^pressure]

Planning fixes one wall-clock reading and one selected mode per filesystem for
the sweep. Reclamation remeasures usage after successful deletion in pressure
or critical mode, and stops before offering the next candidate once recovery is
observed. Normal mode applies retention without a recovery watermark. The
selected mode, rather than a newly downgraded mode, is persisted; a later sweep
applies the transition table to its next reading.[^pressure]

State keys combine mount point and device number with a NUL separator, escaped
in JSON. Version 1 has this shape; the values shown are illustrative:

```json
{
  "version": 1,
  "filesystems": {
    "/srv/work\u00002049": "pressure"
  }
}
```

Missing state starts an empty mapping. Invalid JSON, an unsupported version, or
an invalid mapping entry rejects the document as a whole and warns. Saving
writes a sibling temporary file with mode `0600`, flushes and synchronizes it,
replaces the destination, and synchronizes its parent directory. Failure before
replacement preserves the previous document; a later directory-sync failure can
report failure after replacement. This provides atomic replacement, not a
transaction spanning deletions and state.[^state]

## 6. Deletion ordering and protection

Planning snapshots activity, applies the initial build and Cargo-lock checks,
and orders eligible candidates by activity time then canonical path.
Immediately before each removal, reclamation evaluates these checks in a fixed
order:

1. Create a fresh process detector; preserve output owned by an active or
   uncertain build.
2. Probe existing profile `.cargo-lock` files; proceed only with a definite
   free result.
3. Read activity again; preserve unknown, changed, or insufficiently old output.
4. Reapply Cargo-evidence and source-tree classification, with the fallback
   and its vetoes for a candidate the base rule did not accept at discovery.
5. Reject a link or a path that no longer resolves within an effective root.
6. Read the mount table again; preserve output with anything mounted at or below
   it, and preserve it when the table cannot be read or parsed.

Mounts are judged from `/proc/self/mountinfo` rather than by walking the tree
or comparing device numbers, which would miss a bind mount from the same
filesystem. Discovery applies the same check to every directory either
acceptance rule admits, and does not descend into one it keeps for this reason.
The mount check runs last so that as little time as possible separates the last
read from the removal. The table is read several times with different read
sizes and the results combined, because kernels before Linux 5.8 could skip an
entry between two `read` calls. A last line that was cut off, an unrecognized
line, or an empty table refuses the whole table. A system without the table
keeps every target, which changes nothing there: without `/proc` the process
detector already reports ownership as uncertain.

The removal itself renames every top-level entry except `CACHEDIR.TAG` and
`.rustc_info.json` into a marked holding directory inside the target, entries
that hold profiles last, deletes the held content and only then the two files.
Before deleting anything held, on every route including a later sweep, it
synchronizes the target and then the holding directory; if either cannot be
opened or synchronized, the content stays held and the failure is reported.
Otherwise a power loss could keep the deletions and lose the renames. Tests
check this ordering; they cannot simulate a lost rename. `shutil.rmtree` alone
could stop with a build script's saved output present and its generated files
gone, which Cargo never repairs. Discovery, activity, evidence and lock probes
skip a recognized holding directory, and a later sweep finishes it under the
target's lease and mount check, without a pressure or age rule.

A full disk or quota (`ENOSPC`, `EDQUOT`) is reported with a warning that names
the target, then first finishes every recognized holding directory, which
deletes the most with the least risk. It then removes unit fingerprints and
synchronizes their directories, then incremental directories and the legacy
layout's `deps`, never looking below a name with the holding prefix, and tries
holding once more. With still no room the removal fails, saying space was freed
and the target remains; `OUT_DIR` is never deleted while visible. A failed sync
of a directory, which guards moves, stops the removal whatever its error
number. Every other error stops it too, and on that path no entry is deleted in
place, not even an empty one that cannot be moved. The full-disk route is the
one exception, and it deletes only rebuildable output.

A holding directory is recognized only with its complete marker; nothing else
is deleted for its name. One that cannot be read is an error to every reader:
the discovery scan is incomplete, activity is uncertain, and it is neither
evidence nor lock. A target entry with the marker's own name is held under
another, so it never replaces the marker. A leftover also takes its emptied
target, unless that is a scan root, and the holding directory is removed after
the identity files. A leftover's mount check covers the whole target.

The marker is synchronized, then the holding directory that names it, then the
target that names the holding directory, before the first move, so that a power
loss cannot keep a move and lose the marker. These three syncs are the
exception to the sync rule: nothing has moved, and a full disk may first show
there, so `ENOSPC` or `EDQUOT` takes the freeing route and any other error ends
the removal. A kill between the last directory removals can leave an empty
target directory, which is accepted. A kill while a holding directory is being
made or removed can likewise leave it empty or half marked. One left while
being made holds nothing, because nothing moves before the three syncs above.
Cargo ignores it, and it is left alone: the next removal of the target moves it
like any other entry. The holding directory is synchronized again after its
content is deleted and before its marker is, so a power loss while it is being
removed cannot keep the marker's removal and bring held content back. Where the
identity files had already gone, it stays in the empty target.

Three of these syncs carry nearly all of a removal's cost: of the marker, of
the target after the renames, and of the holding directory after the deletions.
Each waits for the filesystem's log, so its time depends on what else is
writing. For a 250-file target, ext4 removals took 31 to 39 ms at the median;
on a busy XFS filesystem the median was 160 ms in one run and 2.3 s in another,
with a maximum of 5.8 s. With that filesystem saturated by other writers, one
sync took up to 13.6 s and syncs were nearly all of a sweep's wall time. The
renames took under 1 ms.

Syncs are therefore not batched across targets. A batch keeps the same
ordering, if each phase is synced for every target before the next starts, but
holds every target's lease for the whole batch: on ext4 it saved under 10 ms
per target and held each lease about six times as long, and on XFS it showed no
reliable gain. `syncfs` writes back every writer's data on the filesystem, and
one call took up to 26 s. A lease covers one removal of a target that is old by
definition, so a build waiting seconds for it is accepted.

The first failing check supplies the protection reason. Reordering the checks
would change that observable explanation, including whether a newly active
build outranks a changed timestamp.[^reclamation] The evidence and scope
questions are asked through injected ports: the reclaimer policy holds no
filesystem reader of its own, so it can be exercised with scripted answers,
while the live adapters reapply discovery's acceptance rule and resolve
containment against the effective roots.

The process detector recognizes Cargo, compiler, documentation, linker, Kani,
and Verus command families. It examines command names, working directories,
command lines, and environment output directories. Named targets include
`CARGO_TARGET_DIR`, `CARGO_BUILD_TARGET_DIR`, and `--target-dir` forms;
arguments after `--` are not interpreted as Cargo options. Ownership also uses
worktree location heuristics. An incomplete process snapshot conservatively
protects all targets queried through that detector.[^process]

An exited process that its parent has not reaped still shows its name, while
its working directory reads as absent. A busy build host nearly always has one,
so counting it as uninspectable would protect every target in a large share of
snapshots. It is instead treated as gone, when the `cwd` link itself is absent
(a deleted directory still has a link) and every thread is dead, exiting
(`PF_EXITING`) or has `SIGKILL` pending, so none runs more user code or starts
anything new. A call already in the kernel, such as an `openat` or a `rename`
by a thread awaiting `SIGKILL`, may still complete. That is accepted: the build
was killed, so what it leaves is abandoned, and the lease, lock and activity
checks still apply before a deletion.

A thread id and start time do not identify a thread: `execve` in a thread other
than the leader hands it the leader's id and start time. So a descriptor is
held for the process and for each listed thread, which a later task given the
same number cannot answer through, and all is read through them. A listed
thread that may still run settles the matter. The threads listed may be
incomplete, so the process's thread count, read after they are judged, must be
covered by threads judged ended both before and after it, and a second count
must be covered too. The second judgement sees an `execve` that took over a
held thread; the second count sees a thread started by one the listing missed.
Excluding every case would need all threads read at once, which `/proc` does
not offer: two unlisted threads calling `execve` in turn within one judgement
is accepted. A pid that no longer exists is also gone. Everything else,
including a descriptor that cannot be opened, stays uncertain.

The same exit shows earlier. `exit_mm()` runs before the files and directory
are given up, and a task without memory has its `environ` owned by root, so an
inspection that read the command line a moment before is refused it. The
command line then reads empty. A process is taken for this only when its
command line is empty and every field of `statm` is zero. A refused `environ`
alone never counts: a live process of the user that is not dumpable refuses it
too, keeps its memory, and stays uncertain without a pause.

An empty command line beside a refused `environ` is also what a main thread
exiting by itself shows, for an instant before its directory goes, while its
workers hold the arguments it can no longer show. So the inspection accepts an
empty command line from a process without memory only when every thread is
established as ended by the judgement used for a missing `cwd`, and then the
process holds nothing, as for a missing `cwd`. A thread still running, or one
that cannot be judged, fails the inspection and leaves the process to the retry
below. A process with memory and an empty command line is one caught in
`execve`, and is accepted as before. Memory counts as present or absent only
when it was read: an unreadable or malformed `statm` beside an empty command
line fails the inspection.

A process caught in the middle of exiting is neither: its `cwd` link is already
gone, while a thread not yet marked as exiting reads as running, or the thread
count is not yet covered. It lasts milliseconds, longer under load, and would
make the whole snapshot uncertain. A process that could not be inspected, and
has no `cwd` link or no memory, is set aside until the rest of the table has
been read and then inspected again from the beginning, so one that has called
`execve` is read as what it now is. Each round resolves paths afresh. One still
unsettled is retried after pauses of 2, 4, 8 and 16 ms, shared by every such
process in the snapshot. What never settles, such as a main thread that left
its workers running, stays uncertain, and adds the 30 ms of pauses, about 40 ms
in all as measured, to each snapshot it is in. A deleted working directory
still has a link, so it is not retried, and no pause follows once the snapshot
is uncertain for another reason, whether the first pass or a retry found it.

The sweep's opening inspection reports the retries in its
`active_build_inspection` record, as counts alone. The inspections repeated
before each deletion retry in the same way but do not report it: each answers
one candidate through a status alone, so carrying counts would widen the
detector port and the deletion outcome. The `deletion` record already counts
the inspections that stayed uncertain.

Cargo-lock probing opens existing regular profile locks read-only, without
creating them. It does not probe `CARGO_HOME` package-cache locks. Probe
absence only clears that check; it does not independently establish inactivity.
The probe and process checks are observations rather than a lock held across
the whole build/deletion protocol. Managed trees additionally use the exclusive
process-lifetime lease in section 12; the process and Cargo-lock checks remain
the protection for unmanaged writers. If the mount reports the lock operation
as unsupported, the probe reports the lock free, and whole-target cleanup
accepts that result: an otherwise eligible target can proceed without a
confirmed free lock. The proposed partial cleanup in section 11 keeps its
acquired-lease requirement separate from this exception.

A dry run records the ordered eligible plan, skips destructive revalidation and
recovery measurement, and saves no mode changes. It still reads configuration,
state, process information, directory metadata, and initial usage, and can
create an invocation lock file or its parent directory. It is not a reservation
of output for a later real run.[^reclamation]

## 7. Interface and storage contracts

### 7.1 CLI and library boundary

`rust-cleanup [OPTIONS] [PATH ...]` maps to `rust_cleanup:main`. Its grammar is
parsed by Cyclopts in `cli_arguments`, imported only when a command runs; the
configuration file stays with `config_loading` (see
[ADR 005](adr-005-cyclopts-cleaner-command-line.md)). The
[users' guide](users-guide.md#command-reference) owns the option reference and
exit-status table. Status 0 includes lock contention and preservation cases; it
does not assert that every deletion succeeded. Status 3 means a processed
pressure-mode plan failed to establish recovery, not that every mounted
filesystem was measured.[^cli]

`cleanup_scan_roots(roots, run)` is the importable sweep boundary. Its caller
supplies already validated, unnested roots; the CLI's outer invocation lock is
not acquired by this library function. `CleanupOutcome` contains aggregate
counts, per-filesystem diagnostics, omissions, and unresolved-pressure status.
Its `deleted` count means planned deletions during a dry run. The historical
`rust_cleanup.cleanup` facade and two-value outcome unpacking remain
compatibility surfaces.[^sweep]

### 7.2 Files and configuration

XDG configuration and state roots use non-empty absolute overrides, otherwise
falling back to `.config` and `.local/state` below the resolved account home.
This follows the XDG distinction between configuration, persistent state, and
runtime files.[^xdg]

| Purpose                | Path or rule                                                                        |
| ---------------------- | ----------------------------------------------------------------------------------- |
| Optional configuration | `$XDG_CONFIG_HOME/rust-cleanup/config.toml`, with home fallback.                    |
| Selected mode state    | `$XDG_STATE_HOME/rust-cleanup/state.json`, with home fallback.                      |
| Invocation lock        | `$XDG_RUNTIME_DIR/rust-cleanup.lock` when non-empty; otherwise the state directory. |

The current lock-path implementation uses a non-empty `XDG_RUNTIME_DIR` as
supplied; it does not enforce the absolute-path validation used for config and
state roots. All scheduled and manual invocations must use consistent
configuration, state, and runtime environments to share a lock. A missing file,
even one named by `--config`, uses defaults. Unknown TOML keys and invalid
values fail validation before deletion. `config_loading` reads the file and
decides precedence between sources. `config_values` checks table shape and
unknown keys. In `artefact_config`, `age_in_days` checks the day syntax and uses
`config.parse_duration` for the duration bound. The `scan_config` module
checks scan roots. An integer too long to read is a configuration error, exit
status 2.[^cli]

### 7.3 Reporting and telemetry

Standard output contains human summaries and optional target details. Standard
error contains warnings, filesystem diagnostics, and prefixed JSON telemetry.
`--verbose` controls per-target human detail, not telemetry emission.

`EventEmitter` accepts fixed operation, lifecycle, outcome, and mode
vocabularies; it filters unknown fields, structured values, invalid tokens, and
out-of-range counters. Each invocation supplies a correlation token. Durations
use a monotonic clock, while inactivity uses the captured wall-clock reading.
Telemetry aggregates counters rather than emitting a record for each candidate.
Real combined sweeps time inventory once and group deletion once per reached
filesystem with executable groups. These spans overlap the enclosing sweep. A
preview retains the previous event stream.

The `rust-cleanup-event` prefix followed by a space identifies event records.
The bounded event schema omits target paths, environment values, and raw
exception text. Human diagnostics can contain mount points, target paths, and
error messages; the privacy boundary applies to structured events, not the
complete stderr stream.[^telemetry]

A file name can hold any byte but NUL and a slash, and Python refuses to print
one that is not UTF-8 to a strict stream. Every human line of the command and of
`rust-cleanup-lease` that can name a path therefore shows unprintable
characters, undecodable bytes, and characters the stream cannot encode as
backslash escapes, so that a name can neither end a report early nor pass for
several lines. A backslash itself is not escaped. This keeps ordinary output
unchanged, at the cost that a name holding a literal backslash and `n` looks
like one holding a newline. The lines are for people; a script needs the path's
own bytes, which `--print-units` writes.

#### Metrics export

The journal records are the telemetry contract; publishing them to a metrics
backend is a separate, opt-in adapter over the same `EventSink` port. The
command line composes the logging sink with a StatsD sink when the deployment
sets `RUST_CLEANUP_STATSD_ENDPOINT`, and publishes through a `FanoutEventSink`
so the journal transcript is never replaced. The decision and its alternatives
are recorded in [ADR 003](adr-003-statsd-metrics-export.md).

The adapter derives names from the record rather than restating them: the
operation becomes a name segment, every bounded numeric field becomes a
counter, and `duration_ms` becomes a millisecond timer. Only `outcome`, `mode`,
and `dry_run` become labels, always all three, with an `unset` sentinel for a
record that omits one; Prometheus rejects a metric family whose series disagree
about their label names. The correlation token is never a label: a per-run
value would make every sweep its own series.

The sink fails soft. A send error warns once per invocation and the sweep
continues, so an absent collector costs metrics and never a deletion or an exit
status. Configuration is deployment input, not library configuration, which is
why it lives in the environment rather than the TOML schema: the cleaner's
behaviour toward space does not depend on where its metrics go.

Trace spans stay the injected-clock spans already emitted. Their durations are
exported as histograms, which answer the timing questions an operator has. A
distributed tracer would duplicate that vocabulary behind a runtime dependency
and add trace-context propagation the one-shot timer model does not use.

## 8. Failure modes and limits

| Failure                   | Implemented response                                        | Limit                                                                                            |
| ------------------------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Invalid explicit root     | Exit 1 before the sweep.                                    | No other root is cleaned.                                                                        |
| Invalid configuration     | Exit 2 before deletion.                                     | A missing config file is permitted.                                                              |
| Incomplete discovery      | Abandon the sweep without deletion or state saving.         | Metadata reads and lock acquisition may already have occurred.                                   |
| Mount inside a target     | Keep the target; report `mount-point`.                      | A mount made after the last read is not seen.                                                    |
| Unreadable mount table    | Keep every target it concerns; report `mount-unknown`.      | Without `/proc/self/mountinfo` nothing is deleted.                                               |
| Unknown target filesystem | Preserve that target and warn.                              | Other identified targets can proceed.                                                            |
| Initial usage unavailable | Preserve the filesystem's candidates and its previous mode. | This path can return 0; no recovery reading was established.                                     |
| Usage reread unavailable  | Stop that plan and retain its previous mode.                | Only pressure and critical modes report unresolved recovery. Earlier deletions remain completed. |
| Deletion failure          | Record failure and continue eligible work.                  | Entries are gone whole or still held for a later sweep.                                          |
| State-save failure        | Propagate the error; the CLI returns 1.                     | Completed deletions cannot be rolled back.                                                       |
| Lock contention           | Report a successful no-op.                                  | Different lock paths do not coordinate.                                                          |

There is a time-of-check/time-of-use interval between the last guard and the
end of `shutil.rmtree`. A build can start, a path can change, or a mount can
change inside that interval. In particular, a filesystem mounted inside a
target after the last mount-table read, including during the removal itself, is
descended into and its contents deleted. Timestamp equality can also miss
modifications whose recorded timestamps remain unchanged. For a managed tree,
the exclusive lease in section 12 excludes participating builders for the whole
deletion, and the recorded device and inode catch a replaced path; a
non-participating writer or a replacement after the final identity check
remains outside the guarantee. Advisory probes do not make deletion an atomic
transaction with Cargo. The current design makes no hostile-mutation or
race-freedom claim.[^reclamation]

Permission restrictions can make process inspection uncertain and consequently
preserve all candidates. Disk capacity can remain exhausted because every
candidate is protected or because occupied space lies outside the roots. No
benchmark establishes scan cost, reclamation throughput, or behaviour at a
particular repository count.

## 9. Correctness invariants and verification

Verification targets observable safety decisions, not the assertion that the
suite happens to pass. The existing property tests use Hypothesis-generated
inputs and shrinking to expose smaller failing cases; they are not formal
proofs.[^verification]

| Invariant                                                                                          | Mechanism and existing evidence                                                                                                                                      | Unchecked boundary                                                            |
| -------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| A complete selection contains no duplicate or nested roots.                                        | Canonical outermost selection; `test_scan_roots.py` and, for order and absorption, `test_scan_root_properties.py`.                                                   | Arbitrary mount mutation during selection.                                    |
| An incomplete scan cannot drive deletion or state saving.                                          | Early abandonment; injected incomplete scans in `test_observability_sweep.py` and `test_safety_regressions.py`.                                                      | Every possible real permission and I/O failure schedule.                      |
| A failing guard preserves the candidate and names the first reason.                                | Ordered checks; transition witnesses and inter-check failures in `test_reclamation.py` and `test_reclamation_evidence.py`.                                           | Mutation after the last check.                                                |
| Modes latch between watermarks, and reclamation stops only strictly below one.                     | Generated thresholds and sweep sequences in `test_pressure_properties.py`; failed readings and deletions in `test_sweep_histories.py`; named default boundary cases. | Readings the generators do not draw, such as fractions away from a watermark. |
| A plan holds only stale targets, oldest first; filesystems are separate.                           | `test_planning_properties.py` and `test_sweep_isolation_properties.py`.                                                                                              | Real mount points.                                                            |
| Facts that change during a sweep still protect a target, and a pass stops after observed recovery. | Real planner and reclaimer over in-memory ports: `test_sweep_interruptions.py` for one sweep, `test_sweep_histories.py` for histories.                               | Changes between two checks of one target; operating-system races.             |
| Distinct generated filesystem identities retain their modes after saving and loading.              | NUL-separated keys; generated mount/device/mode mappings in `test_state.py`.                                                                                         | Power-loss durability on every filesystem implementation.                     |
| Dry runs delete no targets and save no state.                                                      | Separate plan-recording branch; dry-run contracts in sweep and reporting tests.                                                                                      | Absence of lock-file side effects is not an invariant.                        |
| Structured events contain only accepted fields and bounded values.                                 | Emission filter; vocabulary, numeric, and secrecy contracts in observability tests.                                                                                  | Privacy of human-readable diagnostics.                                        |
| Fallback admission requires Git ownership, no veto, and two evidence units.                        | Pure rule over a surveyed observation; a parameter table plus a generated property sampling the rule's input space in `test_fallback_rule.py`.                       | A real tree's veto set is sampled, not proved.                                |
| A provenance record never authorizes a replaced directory.                                         | ext4 generation identity; generated revalidation cases in `test_provenance_properties.py` and real replacement cases in `test_provenance.py`.                        | Filesystems without a generation-bearing handle.                              |
| A target with a visible mount at or below it is never offered or deleted.                          | Mount table check at discovery and before deletion; parser properties in `test_mount_table.py` and scripted tables in `test_mount_protection.py`.                    | Mounts made after the last read.                                              |

The highest-risk combination surface crosses root origin, filesystem identity,
previous mode, current usage, build ownership, lock availability, changed
activity, and dry-run selection. Finite boundary cases cover transitions and
protection ordering. Generated cases cover root containment, mode sequences,
and state identities. CLI snapshots cover stable rendering after normalization.
These are focused projections, not exhaustive coverage of the Cartesian
product. There is no model-checked concurrent deletion protocol.

Actual systemd acceptance is separately gated by
`RUST_CLEANUP_HOST_ACCEPTANCE=1` and an available user manager. Ordinary local
verification does not establish scheduler installation or production host
behaviour. That boundary remains explicit rather than being inferred from a
passing host-independent suite.

### 9.1. Validation of existing code

[Roadmap step 1.3](roadmap.md#13-establish-a-stronger-verification-baseline-for-existing-cleanup-code)
adds assurance for the current whole-target implementation before combined
cleanup changes it. The [verification inventory](verification-inventory.md)
records what each of the Hypothesis properties asserts and leaves uncovered.

CrossHair now searches contracts over `initial_mode`, `transition_mode`,
`mode_cutoff`, `exit_watermark`, `is_eligible`, and `is_recovered`: watermark
inclusivity and critical retention over generated thresholds, the mode's cutoff
and watermark, unknown, equal and empty-target ages, and recovery with the
failed-reading veto. `make verify-contracts` runs them on demand; the
[developer guide](developers-guide.md#symbolic-contracts) gives their budgets,
domains, and limits. These are bounded searches over a model of floating point,
not proofs, and most of the sweep is outside them.[^verification]

**CrossHair scope.** The harnesses use PEP 316 docstrings to keep contracts and
dependencies outside production. The runner owns the manifest, budgets and
verdicts because a process exit code alone cannot distinguish an unmet
precondition from a successful search. Only command-line options can narrow the
run. Inheriting options from the environment could silently change which claims
were checked. This exception to the scripting standards also keeps the search
reproducible across CI jobs.

The contracts constrain policy values, finite usage and cutoff ranges, and
special values such as the empty-target negative-infinity sentinel. Real
processes, traversal and locks require separate witnesses. Generated examples
cover complex parsers and payloads. The project excludes `hypothesis-crosshair`
because it would run the same symbolic engine inside pytest without providing
an independent check.

A symbolic contract must reach the actual production predicate; a copied model
or an impure operation hidden behind a pure-looking wrapper does not validate
that predicate. CrossHair only analyses code reachable from an active contract.
Use explicit supported contract syntax or its selected assertion-analysis mode,
and put search limits in CLI options or source directives rather than an
unsupported `pyproject.toml` section.[^crosshair-contracts] Verify tool and
Python 3.14 compatibility before claiming coverage. A failed import,
unsupported operation, timeout, or inconclusive result remains a recorded gap.
Preserve any counterexample as a normal regression and use bounded
`diffbehavior` where a qualified pure refactor must preserve behaviour.

**Hypothesis scope.** Extend existing properties only for new semantics or
domains. Construct valid custom pressure configurations instead of rejecting
most generated inputs. Add selection idempotence, survivor order, and
filesystem-isolation relations alongside the existing ordering and
outermost-set properties. For current duration, precedence, state-decoding, and
telemetry boundaries, prefer small built-in strategies with independent or
metamorphic assertions: unit scaling, higher-precedence override dominance,
whole-document rejection after an invalid state entry, and bounded event-schema
preservation. Do not duplicate valid state round trips merely to increase
property counts.

For whole-target reclamation, begin with bounded generated histories of build,
lock, activity, usage, and dry-run changes through the existing injected ports.
Use a rule-based state machine only when cross-step state exposes a gap that a
simple generated sequence cannot express clearly.[^hypothesis-stateful]
Exercise the real planner and reclaimer with recording adapters and reset their
state between examples. Modelled interleavings can check protection, recovery
stops, and filesystem isolation; they do not reproduce arbitrary OS scheduling.
Real lock, filesystem, subprocess, and systemd tests remain necessary.

Keep cheap properties in the ordinary pytest gate. Run qualified symbolic
searches under explicit per-target budgets on demand or for relevant changes,
with separately recorded scope, versions, contracts, result classifications,
and exclusions. Do not add CrossHair or a contract library as a runtime
dependency. Preserve shrunk failures with named examples rather than relying on
the disposable Hypothesis database. Later artefact work extends this baseline;
it does not replace current whole-target safety checks with a new model.

## 10. Rationale and references

| Choice                                                  | Alternative                                          | Reason and consequence                                                                                                       |
| ------------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Scan configured trees for positively classified output. | Invoke `cargo clean` for known workspaces.           | Supports worktrees and custom output names without invoking Cargo; retains a structural-evidence heuristic.                  |
| Apply policy per filesystem.                            | Use one global capacity reading and deletion order.  | Capacity belongs to a backing filesystem; output on another device cannot satisfy its recovery target.                       |
| Persist hysteretic modes.                               | Select a mode from one reading on every invocation.  | Separate entry and recovery thresholds prevent immediate downgrades near a boundary; state becomes part of the policy input. |
| Recheck several independent signals.                    | Trust discovery-time age alone.                      | Detects several changes before removal; still leaves a final concurrent-mutation interval.                                   |
| Use injected standard-library adapters.                 | Require Cargo subprocesses or a background service.  | Keeps Cyclopts as the only direct runtime dependency and supports controlled verification of failures.                       |
| Emit bounded events beside human diagnostics.           | Serialize arbitrary diagnostic objects as telemetry. | Provides fixed aggregate records without copying paths or raw exceptions into the event schema.                              |

## 11. Proposed combined target and artefact cleanup

This section is accepted design. The command previews both strategies and can
execute the combined plan in all modes with `--artefacts`. Default activation
requires separate qualification.
[ADR 001](adr-001-combined-target-and-artefact-cleanup.md) records the accepted
architectural choice. The [implementation roadmap](roadmap.md) orders its
delivery and compatibility gates.

### 11.1. Goal and requirements

Space-constrained hosts run many Rust coding agents concurrently. A recent
write anywhere in a target keeps the whole directory young, even when most of
its cached outputs are old. Combined cleanup must reclaim those old groups
without waiting for the entire directory to become inactive.

| ID  | Required outcome                                                                                                                            |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | One invocation, invocation lock, root discovery, and filesystem pressure decision serve both strategies.                                    |
| R2  | One ordinary planning inventory per target supplies whole-target activity and artefact metadata; safety rereads remain permitted.           |
| R3  | Artefact age is a whole number of days, default `2d`, and does not depend on the selected whole-target TTL.                                 |
| R4  | Whole-target and descendant artefact operations never coexist in an executable plan.                                                        |
| R5  | Recent aggregate target activity does not veto old artefact groups; active or uncertain build ownership does.                               |
| R6  | Partial mutation requires a supported, acquired Cargo profile guard and fresh evidence.                                                     |
| R7  | Both strategies consume one measured filesystem recovery budget and stop together.                                                          |
| R8  | Existing target counters retain their meaning; artefact outcomes and failures are reported separately.                                      |
| R9  | Dry runs describe disjoint plans without payload or mode writes.                                                                            |
| R10 | The completed feature runs both strategies by default, supports rollback, and demonstrates concurrent-build and Cargo-layout compatibility. |

### 11.2. Cargo-sweep reference and compatibility boundary

The reference is cargo-sweep 0.8.0 at commit
`94a7cf012d40d314896c0fa6986132b0a1e931ba`. Its time mode derives a keep set
from access times of immediate children inside `.fingerprint/<name-hash>`. The
newest child access time determines each fingerprint's age. Outputs whose hash
is outside the keep set are removal candidates; this does not prove package
reachability or that a human considers an output unnecessary.[^sweep-time]

A hash is the final dash-separated component before the name's first dot, and
must contain exactly 16 ASCII hexadecimal characters. Selection joins matching
entries within one profile's `build`, `deps`, optional `native`, profile root,
and `.fingerprint` directories. It leaves unhashed final outputs, `examples`,
and `incremental` outside that mapping. Different profiles or targets never
share a group merely because their hashes match.[^sweep-groups]

Two group layouts are recognized. The *legacy layout* is the description above,
with `build/<name>-<hash>` as the only `build` member. The *per-unit layout* is
what stable Cargo 1.100.1 writes by default: a profile built only that way has
no `.fingerprint` or `deps` (a mixed profile can hold both layouts), and each
unit lives in `build/<package>/<hash>/`, where `<hash>` is exactly 16 ASCII
hexadecimal characters. That directory is a group when it holds a real
`fingerprint` directory with at least one regular file. Its recognized members
are `fingerprint`, `out`, and `run`; a unit directory holding any other entry
is unknown and preserved. A group in either layout was last used at the newest
of the access and modification times of its fingerprint directory's immediate
children and the modification times of its own directories: that directory and,
per unit, the unit, `out`, and `run` directories. Legacy outputs sit in shared
directories, whose times say nothing about one group and are not read. This
differs from cargo-sweep, which reads access times alone, by keeping more
([ADR 001, A2](adr-001-combined-target-and-artefact-cleanup.md#a2-age-from-last-use)).
Removal takes `out` and `run`, then `fingerprint`, then the emptied hash
directory; `build`, `build/<package>`, uplifted unhashed outputs,
`incremental`, and `examples` are preserved. Cargo-sweep 0.8.0 has no rule for
the per-unit layout, so its semantics are restated here rather than inherited.

The per-unit age rule rests on a probe run on 2026-12-16 with Cargo 1.100.1 on
a strict-atime filesystem. With every fingerprint child backdated, a no-op
build, an incremental build, and a no-op check each refreshed the newest
fingerprint child access time of every unit they reused, while units that no
command consulted stayed backdated. Cargo does not read every child, since
`invoked.timestamp` and the JSON children stayed backdated, which is why the
rule reads only the newest one.

The published 0.8.0 crate, which is what `cargo install` builds, comes from
commit `82f42d3593923db6fe715b299036512d91ddb35e`, three commits before the one
named above; between them only the wording of log messages differs.

[The upstream corpus](design/upstream-corpus.json) records, for trees given as
names and ages, what that crate selects in a dry run and what this section
selects, and labels every difference. The crate expects each profile with a
`.fingerprint` directory to have `build` and `deps` too, as Cargo makes them;
without one it logs an error for the whole target and still exits successfully.

The native implementation adopts this time-and-group model, with explicit
conservative differences:

- Require a corresponding, non-empty, readable fingerprint. Preserve orphan
  hashes and unknown names rather than sweeping the complement of a keep set.
- If several fingerprints map to one hash, the newest last use
  protects the entire group; incomplete evidence preserves it.
- Preserve unsupported layouts, links, cross-filesystem members, and uncertain
  ownership. Do not recursively discover arbitrary nested `.fingerprint`
  directories or follow external build-directory configuration.
- In a mixed profile each group belongs to exactly one layout by grammar. An
  ambiguous `build` child is preserved, and hashes never join groups across
  layouts. A per-unit directory holding any entry other than `fingerprint`,
  `out`, or `run` is unknown and preserved.
- Preserve the retained target, profile, `.fingerprint` container, cache marker,
  `.rustc_info.json`, and Cargo lock files. Only selected group members are
  removable.

Recognize structurally verified profiles of two shapes within an accepted
target root `T`. A *direct profile* is `T/<profile>` and a *target-specific
profile* is `T/<intermediate>/<profile>`; custom profile names are allowed. A
profile must be a real directory on `T`'s device, not a link, and hold on that
device a real `.fingerprint` directory, a real `build` directory with at least
one per-unit group, or both. An `<intermediate>` directory is admitted only if
it is a real same-device directory that is not itself a profile, holds no
`.rustc_info.json`, and has at least one profile child; `CACHEDIR.TAG` is
permitted, because Cargo writes it into every `--target` directory.
Intermediate names are not matched against a triple grammar, because custom
target specifications name their output after the JSON file's stem. Any entry of
`T` that holds `.rustc_info.json` is a *nested target root*, such as a
`--target-dir` inside `target`; it and everything beneath it are preserved and
not searched. Cargo explicitly treats intermediate layout as internal and
permits a separate build directory; supporting that separate tree is
deferred.[^cargo-layout]

A group is planned only when every place its members can lie was read: a `deps`,
`build`, or `native` that is a link, on another device, or a nested target
root keeps every legacy group of its profile, with that reason, and such a
`.fingerprint` yields none, while per-unit groups, which lie only under
`build`, are affected only by it.

A `.fingerprint`, `build`, `deps`, or `native` that directly holds one of the
following marks is barred in the same way, as Cargo puts none there. A mark
directly in `build/<package>` bars every per-unit group in that package. A
`<target>/<triple>` with its `CACHEDIR.TAG` stays usable. A group is also kept
whole when anything strictly inside one of its roots is named
`.rustc_info.json` or `CACHEDIR.TAG`, or is a directory with the holding
prefix, at any depth: it is a target of its own, or the remains of removing
one, and is reported as a nested target root. A group with a member named
`.cargo…lock`, as Cargo's lock files are, is kept whole as
`unrecognized-unit-entry`: the remover never removes such a file. Names are
judged; nothing is opened.

### 11.3. Retention policy and proposed configuration

The artefact age limit is a positive whole number of days, `2d` by default, the
same in normal, pressure, and critical modes. Nothing is inherited from the
modes' `stale_after` values, which keep `2h`, `10m`, and `2m` for whole-target
cleanup. Under `relatime` the kernel refreshes an access time about once a day,
so a shorter limit cannot be trusted, and cargo-sweep's `--time` also takes
only whole days. A shorter unit is a configuration error that says why. `1d` is
allowed, but an artefact in daily use can briefly pass one day before its next
read refreshes it. Partial cleanup therefore does not free artefacts used
within the limit, even when the disk is nearly full.

A dry run previews eligible groups. During qualification, only an explicit
`--artefacts` enables removal. Supplying an age alone never enables it. The
[policy file](design/artefact-policy-proposal.toml) shows them:

```toml
[cleanup.artefacts]
enabled = true
# A positive whole number of days; the default is 2d.
# stale_after = "2d"
```

`enabled` defaults to true. `enabled = false` or `--no-artefacts` restores
whole-target-only selection. `--artefacts` explicitly enables it; these CLI
switches are mutually exclusive. Optional `--artefact-stale-after DURATION`
overrides the TOML artefact age limit, which overrides the default. An explicit
age limit never enables a disabled strategy by itself. Partial cleanup applies
to every target under the scan roots, as whole-target cleanup does; `enabled`
is the single global switch, with no per-filesystem setting.

Extend duration parsing additively with `d`, meaning exactly 86,400 seconds.
Existing `s`, `m`, and `h` inputs retain their meaning. Positive integer
durations are required, and the artefact setting accepts only whole days; zero
is not an alias for cargo-sweep's `--all` mode. No persistent artefact age
index or new pressure-state schema is required.

The settings live in `$XDG_CONFIG_HOME/rust-cleanup/config.toml`, falling back
to `~/.config`. The Cyclopts grammar described in section 7.1 gains
`--artefacts`, `--no-artefacts`, and `--artefact-stale-after`; precedence is
the command line, then the file, then the defaults.

The `[cleanup.artefacts]` table is checked whenever it is in the file, even
when an option overrides it, and an error names the file, the key, and the fix.
The age is written only as whole days with `d`: other units and bare numbers
are refused. The two switches together, or either with an explicit `false`, are
a usage error. A duration too large to subtract from the clock as a float is a
configuration error.

For a captured invocation time `now`, a group is eligible when the age of its
last use is at least its limit. A future timestamp has age zero. This matches
cargo-sweep's strict recent keep-set comparison: equality is eligible.
Whole-target eligibility keeps its current strictly-older comparison. The
duration defaults are separate: artefacts use one whole-day limit in every
mode, and whole targets keep their mode-specific cutoffs. The two timestamp
sources and boundary comparisons remain explicit in the
[contract cases](design/combined-sweep-cases.json).

### 11.4. Shared inventory and component responsibilities

Keep the root and target discovery boundary from sections 3–4. Replace the
production planning-time activity-only walk with a target inventory that also
collects profile, fingerprint, hash-member, identity, and access metadata.
Derive the legacy newest-mtime result from that traversal. Equivalence against
`inspect_activity` is a compatibility obligation, including marker exclusion,
empty targets, and uncertainty. Partial cleanup applies stricter no-link rules
without silently changing whole-target activity semantics.

As of roadmap 2.1.1, planning takes each accepted target's activity from such
an inventory, which lists every directory once and can hand each entry to a
collector. Preview and enabled removal supply one. Whole-only runs skip
profile, group and member collection. A collector is offered everything below
the target except the target's own cache marker and what is inside a holding
directory: a cache marker further down, and a holding directory itself, without
giving activity. It costs one extra `lstat` per file. It is told when something
could not be read, so that a partial set of entries is never taken for a
complete one.

"One ordinary planning traversal" per target does not cover admission. A target
admitted through the partial-output fallback is also surveyed, and listed
again, to decide whether it is build output at all; that survey is part of
discovery and is not planning.

Retain each group's manifest as a digest with its top-level members, not member
records, file contents, or a second serialized cache. The manifest records
every member's and descendant's identity: type, device, inode, size,
modification time, and change time. Before removal the group is listed again,
the digest must be equal, last use is computed again, and each member of that
listing is checked immediately before its unlink. A group whose last use has
moved, or that no longer passes the age limit, is kept, even with an equal
digest: the digest holds no access time, so a build that only reads a group
would otherwise go unseen. The second look also asks about every directory
above the members and every container: a container that was a directory then,
and is not one when it is listed, keeps the group, and so does a nested profile
whose parent has become a profile. Unknown files contribute to whole-target
activity but need not become artefact records. Memory should scale with groups
and necessary member metadata rather than retaining a second copy of every
directory tree.

Only a candidate is recorded: a group that age selects and that nothing
preserves. A group that age selects and something keeps is counted by reason,
and its listing dropped. An inventory lists at most 64 entries that yield no
group, and counts the rest. A run keeps the oldest candidates across targets,
up to 100,000 groups and an estimated 90 MB of records. Both limits are fixed.
Every omitted candidate counts against its target under `run-group-cap`. The
estimate combines object sizes with fixed charges measured on CPython. Long
canonical target paths can retain additional bytes, so actual memory use can
exceed the estimate even on CPython.

| Boundary                       | Responsibility and reuse rule                                                                                      |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| `TargetInventory`              | One target's whole-activity result, supported profiles, evidence completeness, and group snapshots.                |
| `ArtefactGroup`                | Target identity, relative profile, hash, last use, top-level members, link groups, and the manifest digest.        |
| Operation plan                 | Tagged whole-target or artefact-group operations, with filesystem identity and deterministic ordering.             |
| Profile mutation guard         | An acquired profile guard: the supported Cargo lock set, released after the group attempt; not a build-tree lease. |
| Existing sweep and usage ports | Own invocation, pressure mode, recovery, and state saving for both strategies.                                     |

[`artefact_contracts`](../rust_cleanup/artefact_contracts.py) is the one
representation of these records, their fixed vocabularies, defaults, and
bounds; in the command, a real run uses only `TargetInventory`, and a dry run's
preview uses the group records too.
[`artefact_vocabulary`](../rust_cleanup/artefact_vocabulary.py) holds the names
of Cargo's layout with the other fixed tokens, so that grouping, which works on
collected records, imports no module that walks a target.

These are planned domain and adapter boundaries, not a new generic cleanup
framework. Reuse or extract the existing Cargo profile enumeration,
confinement, process ownership, clock, and usage helpers before adding
equivalents. `ActivityGetter` remains a compatibility surface for whole-target
callers. When a legacy injected adapter cannot supply a trustworthy partial
inventory, preserve partial candidates rather than silently performing a
separate host walk behind that adapter.

Figure 2 shows the combined flow. Ordinary planning traversals are shared;
revalidation deliberately reads relevant evidence again.

```mermaid
flowchart TD
    Discover[One root-discovery pass under the invocation lock] --> Inventory[One planning inventory per accepted target]
    Inventory --> Policy[Group by filesystem and select one pressure mode]
    Policy --> Partition[Partition whole-target and retained-target work]
    Partition --> Whole[Revalidate whole targets in existing order]
    Whole --> Recovery{Recovered or usage failed?}
    Recovery -->|Yes| Report[Persist mode and report both strategies]
    Recovery -->|No or normal mode| Groups[Take next group in unit-batched order]
    Groups --> Guard{Profile guard and group checks clear?}
    Guard -->|Yes| Mutation[Remove allowed outputs then fingerprint metadata]
    Guard -->|No| Preserve[Record preservation and advance]
    Preserve --> Groups
    Mutation --> Measure[Remeasure after every group removal attempt]
    Measure --> Next{Recovery established or usage failed?}
    Next -->|Yes| Report
    Next -->|No| Groups
    Groups -->|No safe groups remain| Report
    Partition -->|Dry run| Preview[Report disjoint plans without mutation or mode writes]
```

*Figure 2: Disjoint whole-target and artefact operations share one filesystem
recovery decision.*

### 11.5. Disjoint planning and common recovery

For each filesystem, select one mode and resolve both limits from the same
configuration and clock observation. First select whole-target operations using
the existing ordering and protection rules. Suppress every descendant artefact
operation for those targets. A whole-target operation invalidated during
revalidation has no fallback partial plan in that invocation.

Only retained targets enter artefact planning. Aggregate recency alone permits
that planning; active or uncertain build ownership and unresolved target safety
do not. Sort eligible groups by oldest last use, then canonical target path,
relative profile, and hash; the canonical path is a target's identity in the
planning order. Whole-target operations retain priority, so existing
reclamation order does not depend on interpreting atime and mtime as comparable
activity measures. Within one filesystem plan, whole-target operations keep
priority and their existing order. Reclaim units, which
[section 12.1](#121-shared-reclaim-unit-identity) defines, are ordered by the
position of their first group in this sort, and the groups of one unit follow
the same sort: the *unit-batched order*. This departs from a strict global
group order, so a younger eligible group in an earlier unit can precede an
older one in a later unit; safety is unchanged, because every removed group is
eligible by age and fully guarded.

A profile visibly missing a required lock, or holding an unlisted one, has no
eligible groups: they are preserved at planning, never enter the sequence, and
use no batch slot. The guard still decides at mutation time.

Normal mode processes eligible whole targets, then eligible retained-target
groups. Pressure and critical modes check the shared recovery predicate before
each operation. A whole-target deletion can satisfy recovery and suppress the
entire artefact stage; a group deletion can stop later groups. Re-read usage
after each attempted group mutation, including partial failure, because a
failed recursive removal may already have freed space. Unknown usage stops
further mutation on that filesystem and withholds its mode update. Only a
measured pressure or critical plan has a recovery watermark and can report
unresolved recovery. Other filesystem plans continue independently. A reclaim
unit recorded `lease-held`, `lease-custody-pending` or `lease-unknown`, or
withheld by the whole-target veto in section 11.6, contributes nothing to that
filesystem's recovery in the invocation, so recovery can remain unresolved
while eligible groups remain; it is reported as unresolved under the existing
semantics.

Keep the selected pressure mode and existing state-save policy. Do not derive
free space from apparent file sizes or subtract an estimated byte count from a
usage reading. Hard links, sparse files, open descriptors, and concurrent agent
writes make that arithmetic unsound. Measured usage remains authoritative.

### 11.6. Concurrent-build guards and mutation protocol

Fresh process ownership, accepted-target evidence, root confinement, and group
identity must pass immediately before mutation. A recent aggregate target mtime
is not an artefact-age check and must not be reused as one. A changed last use,
changed members, or a changed manifest invalidate the entire group before its
first deletion. Do not recompare an unchanged target-wide snapshot after
earlier groups have modified that target; verify the remaining group's own
evidence instead.

The current `LockProbe` observes and releases locks. A false result can also
mean an unsupported filesystem, so it cannot authorize partial mutation.
Introduce an explicit `acquired`, `busy`, `unsupported`, or `unknown` profile
guard result. Proceed only while the acquired profile guard is held. Open
existing regular lock files without following links or creating replacements,
acquire the certified lock set in deterministic order, and release all acquired
locks if the complete profile guard cannot be obtained. Busy profiles never
make the sweep wait for an agent's build. Roadmap 3.1.1's "profile mutation
leases", the lease coverage of roadmap 4.2.1, and roadmap 4.2.2's "cancellation
releases leases" all mean these profile guards. The
[contract cases](design/combined-sweep-cases.json) call their result
`guard_result`.

Unknown protocols preserve the profile; permission to delete must not be
inferred from a filename.

A certified-protocol row names a Cargo version range, the writer command
classes witnessed, the layouts written, and every lock name that population may
create or take in a profile. The profile guard holds one cumulative exclusion
set of required and conditional locks. Admitting a row requires real-Cargo
evidence that holding the enlarged set excludes every writer of every admitted
row, so admitting rows can enlarge the set but never shrink it. A lock may be
conditional only when holding the required ones keeps every admitted writer
out, including one that creates it meanwhile. At runtime the guard opens only
existing regular lock files and returns `acquired` only if every required lock
exists and every lock of the set that exists is held; a missing required lock,
or a lock name that no admitted row lists, gives `unsupported`. Consequently,
once a row for Cargo 1.96.0 or later is admitted, a profile last written only
by Cargo 1.94.1, which creates only `.cargo-lock`, is preserved by partial
cleanup. Writers outside every admitted population fall to the fresh process
inspection required above. Adding or narrowing a row does not amend ADR 001;
changing this rule does.

Roadmap 1.2.1 witnessed the following with real Cargo on Linux. The data is in
[the lock matrix](design/cargo-lock-matrix.json), and `make cargo-witness`
reproduces it.

| Cargo   | Lock files after a build | Default layout | Certified row |
| ------- | ------------------------ | -------------- | ------------- |
| 1.94.1  | `.cargo-lock` only       | legacy         | no            |
| 1.96.0  | all three                | legacy         | yes           |
| 1.97.1  | all three                | legacy         | yes           |
| 1.98.1  | all three                | legacy         | yes           |
| 1.99.1  | all three                | legacy         | yes           |
| 1.100.1 | all three                | per-unit       | yes           |

The certified set requires `.cargo-lock` and `.cargo-build-lock` and takes
`.cargo-artifact-lock` when present
([ADR 001, A1](adr-001-combined-target-and-artefact-cleanup.md#a1-required-and-conditional-guard-locks)).

A version with no row is not certified. The guard reads lock names, not
versions. A profile whose names differ from the set, such as one written only
by 1.94.1, is unsupported and its groups are preserved. A version with no row
that writes the same three names, including 1.95, a later release, or a
nightly, passes the guard, and only process inspection covers it. A 1.98.0
nightly was observed to behave like the rows for `check` and `clippy`; it is
not certified.

On every certified row:

- Holding the two required locks blocked `check`, `check --tests`, `clippy`,
  `build`, `test`, `test --no-run`, `doc`, and `clean -p`, with and without
  `--target`, and the profile's contents (each entry's inode, size and
  modification time, lock files aside) were the same when Cargo reported
  waiting as before it started. On 1.100.1 the same held for `run` and
  `build --release`. A file written and removed again in between would not
  show; the certified set rests on Cargo waiting for the lock.
- Either required lock alone blocked every command. No command was found that
  needs `.cargo-build-lock`; it is required anyway because Cargo takes it.
- `.cargo-artifact-lock` alone blocked commands that produce artefacts, not
  `check` or `clippy`. It did not appear while a writer waited for the required
  locks, so it stays conditional.
- No form of `cargo clean` without `-p` waited for any of these locks in the
  profile it was held in
  ([ADR 001, A3](adr-001-combined-target-and-artefact-cleanup.md#a3-removers-that-take-no-lock)).
- With a separate `build.build-dir`, neither directory's profile has the
  required set. Such setups get no partial cleanup for now.
- A profile built the ordinary way and then moved to a separate build directory
  keeps `.cargo-build-lock`, so its lock names still pass. It is judged like
  any other
  ([ADR 001, A5](adr-001-combined-target-and-artefact-cleanup.md#a5-a-profile-whose-builds-moved-is-judged-like-any-other)):
  builds through the new directory write no unit there, wait for the held set,
  and succeed with its units removed. A former target used only as a build
  directory is stopped by the held `.cargo-build-lock`.

While it compiles, Cargo holds `.cargo-build-lock` and, where it exists,
`.cargo-artifact-lock` exclusively, and `.cargo-lock` shared, so the guard must
take every lock exclusively. While a test binary, a doc test, or a `cargo run`
program executes, and while `rustdoc` compiles doc tests, every profile lock is
free: the guard cannot protect them. For tests and doc tests the `cargo`
process remains, and process inspection reports the target active. Under `run`
Cargo replaces itself with the program, and the detector reports the target
free. That is observed, not wanted. A group holds no uplifted binary, which has
no hash, but such a program may load a profile's libraries while it runs: a
limit, which only the age rule narrows. Holding the host profile's locks also
stops `build`, `check`, and `test --no-run` with `--target`, which write build
scripts and procedural macros there.

Limits of the guard found in review (2026-12-26):

- A Cargo that took its locks before `cargo clean` removed the files holds
  them on files with no name. A guard taken afterwards locks the new files,
  reports itself current, and that Cargo still writes into the profile. No lock
  can show it; only process inspection can.
- Two certified lock names in the same profile that are hard links to one
  inode make the guard contend with its own separately opened lock and answer
  `busy`. An external hard link absent from the profile listing does not by
  itself cause this outcome. An unknown profile lock name is unsupported.
- Where `release/deps` is a link to `debug/deps`, a release build writes there
  while the guard holds the `debug` locks.
- A process forked while the guard is held, without an exec, keeps the locks
  until it ends.
- The release is one call into C, so an interrupt during it is raised once
  every lock is closed. One raised before the release starts can leave a lock
  held until the process ends, when the kernel frees it: no signal is masked.
  Nothing in the command catches an interrupt and goes on. A lock is then held
  longer, never less.

The guard accepts a profile only on `ext2`, `ext3`, `ext4`, `xfs`, `btrfs`,
`f2fs`, `bcachefs`, `zfs`, `tmpfs`, or `overlay`. Elsewhere it answers
`unsupported`, because a lock there may exclude nobody: Cargo takes none on
NFS. No check of the type can see a local filesystem that is exported and
written by a client on another host, or a container's overlay that the host
writes through its upper directory, where the two sides lock different inodes.
Both are limits.

The mount table is asked when a group is listed again, not between that and its
unlinks. The remover rechecks locks, links, other devices and target markers
above the group roots. Inside those roots it uses the earlier member listing: a
`.rustc_info.json` added after revalidation is not rediscovered, so listed
files may still be removed while the new marker remains. A bind mount of the
same file system made in between is not seen.

The locks are asked again before the group and before each link group of its
fingerprint. A loss still visible then keeps what has not gone, the fingerprint
among it; one between that question and the unlink is not seen.

A group's link groups are checked whole before their first unlink. A rewrite
between that check and the last unlink which restores size and modification
time is not seen on the second and later names, and neither is a name outside
the unit added or removed in that window: the group's remaining names are
removed
([ADR 001, A3](adr-001-combined-target-and-artefact-cleanup.md#a3-removers-that-take-no-lock)).

Hold the profile guard for one group attempt, with fresh process inspection and
member revalidation inside it. Release promptly so queued builders can proceed,
and check cancellation between groups. The protocol must not remove or replace
lock files. Confinement checks cover parent components, links, source markers,
and device identity; use anchored filesystem operations where supported rather
than trusting a path string checked earlier.

Partial cleanup is a further consumer of the exclusive build-tree lease that
[section 12.3](#123-cleanup-side-exclusive-leases) gives whole-target
reclamation. Every rule here is scoped to one reclaim unit in one filesystem
plan, because build-tree leases are keyed by reclaim unit,
`lease_identity.reclaim_unit` ignores devices, and the sweep carries out one
filesystem plan at a time. A reclaim unit can contain several retained targets,
so a build-tree lease, pending custody link or unknown lease status on any one
of them preserves the groups of every retained target in the unit for that
filesystem plan. This deliberately narrows R5, which vetoes per target, and
only removes candidates. If planning records `lease-held`,
`lease-custody-pending` or `lease-unknown` for the unit, no group of the unit
is planned. Otherwise the artefact stage takes the unit's exclusive build-tree
lease at most once per filesystem plan per invocation, without waiting, through
the same `LeaseGuard.try_exclusive` port that whole-target reclamation uses. It
never takes a unit that contains any planned whole-target operation in that
plan; this whole-target veto is fixed when the plan is made, not by whether the
whole-target stage later attempts an acquisition. When the build-tree lease
cannot be taken, every group of the unit is preserved for the invocation and
there is no retry.

On success the unit's eligible groups in that plan, across all of its retained
targets, run as one bounded batch, each group inside its own profile guard,
fresh process inspection, and member revalidation. The build-tree lease is the
outer exclusion, taken once per batch; the profile guard is the inner
exclusion, taken and released per group attempt inside it. Both are acquired
without waiting, so the cleaner never waits for a build: a busy profile guard
preserves that group and the batch moves to the next group. A launched build
takes them in the same order, because `rust-cleanup-lease` holds its build-tree
lease before Cargo starts. The batch bounds are a maximum group count and a
maximum hold time, 512 groups and 5 seconds, checked only between groups. Every
group taken from the unit's unit-batched sequence uses one slot of the group
count whatever its outcome (deleted, busy, unsupported, invalidated, or
failed), so the plan fixes which groups fall beyond the cap. A started group
attempt runs to completion or failure, because abandoning a recursive removal
would create the partly removed group that this section treats as a reported
failure. The build-tree lease is released before the next batch, so the sweep
never holds two partial-cleanup build-tree leases at once.

Known limit of the process checks (2026-12-26). A Cargo whose lock files were
removed under it, as by `cargo clean`, is not stopped by the guard, and only
looking at processes can find it. Started elsewhere with `--manifest-path=` or
a relative `--manifest-path`, neither check sees it while it runs no program
from the target and nothing that names the workspace or the target, as a
compiler does. A program of any profile is seen, so a build for a triple, whose
build script is the host's, is too. ADR 001 A3's promise applies to the rest: a
later build recovers.

The opt-in sweep calls `attempt_group` for each admitted group under its unit
lease. It asks the target's identity, scope, evidence and mount, and the
access-time class, before the guard; under it a fresh process inspection, the
running programs of the target, the second listing and the time spent; then it
removes. A removal stopped part way is reported `failed` with the confirmed
prefix. An interrupted call can leave one more name missing. The recovery
witness in `tests/test_cargo_witness_attempt.py` requires an ordinary command
to succeed after each refusal or completed removal in its fixed build, check
and documentation corpus. An incomplete matrix does not qualify the integrated
candidate.

The stated consequences are these. A `rust-cleanup-lease --no-wait` workload
that shares the unit is refused while a batch holds it. A waiting launcher's
added wait per invocation is at most
`k × (maximum hold time + one group attempt)`, where `k` is the number of
batches the sweep runs on units the launcher shares, and there is no
unconditional ceiling because a group attempt has none. Reclamation is capped
at one batch per unit and plan per invocation. One planned whole-target
operation in a shared unit withholds partial cleanup from all of its retained
targets for that plan. Where agents build continuously under the launcher,
partial reclamation may approach zero. Roadmap 3.2.1 and 4.1.1, which integrate
group mutation into the normal-mode sweep and into pressure and critical
recovery, take the build-tree lease as stated here, and roadmap 4.2.2 measures
hold time, overrun, and groups reclaimed per invocation under many-agent load;
a measured shortfall is handled by a future amendment of ADR 001, not by a gate
on the default. This changes no build-tree lease state, registry format,
build-tree lease identity, or launcher behaviour.

Partial removal takes only units of a kind that real-Cargo witnesses show to
recover: with any one removed file missing, or with any leading part of the
removal order done, the next build succeeds
([ADR 001, A3](adr-001-combined-target-and-artefact-cleanup.md#a3-removers-that-take-no-lock),
with
[A4](adr-001-combined-target-and-artefact-cleanup.md#a4-a-fingerprint-file-with-another-name)).
Every other unit is preserved, with its own reason. Build script run units are
preserved whole in both layouts: a lost `OUT_DIR` file is never written again.
Units holding split debug information are preserved too, being unwitnessed, and
so is a unit with anything but files in a fingerprint directory: Cargo writes
none, and listing a directory there would move an access time that dates the
unit. A member's identity includes its change time. Members of one unit that
share an inode form a link group, checked in full before its first unlink; its
later names are then checked without the change time, which leaves a window
from the group check to the last unlink. Groups form among outputs only: a unit
in which any fingerprint file has another name, in the unit or anywhere else,
is preserved whole. The link count of its status is judged, since a read
through that name would renew the access time that dates the unit. Held locks
are compared by the device and inode of the descriptor held, before each group
and again before the first of its fingerprint files. A member's parent
directories are opened one component at a time without following links, and the
member is checked and unlinked by its final name there.

Remove selected output members before their fingerprint metadata. If an output
removal fails, preserve remaining fingerprint evidence and record a partial
failure. Cancellation or failure does not roll back removed files. A later run
must preserve any resulting unknown cohort rather than assume it is an orphan
safe to delete. Existing whole-target race limits in section 8 remain; neither
the profile guard nor a build-tree lease proves protection against arbitrary
non-cooperating writers.

### 11.7. Access-time and resource limits

The times behind last use are an eviction heuristic. `relatime` can coalesce
access updates, and `noatime` disables them; neither is a dependency-liveness
oracle.[^access-times] This is why the artefact age is in whole days. Report
coalesced age confidence. Preserve partial candidates where access-time support
is known disabled or cannot be established; whole-target policy is unaffected.

Establish atime capability once per mount that holds a candidate fingerprint
directory, without opening fingerprint contents. This is a safety check, not an
approval list, and its answer is meaningful only on the file system types the
profile guard of section 11.6 accepts: a FUSE or network mount need not keep
access times as its flags say. Open the fingerprint directory and read `mnt_id`
from `/proc/self/fdinfo/<fd>`, then find the entry of `/proc/self/mountinfo`
whose field 1, the mount ID, equals it. Exactly one entry must match. The key
is not `st_dev`, which is shared by bind mounts and anonymous for btrfs
subvolumes. Take the class from that entry's options (`noatime`, a per-mount
`ro`, or a superblock `ro` is disabled, else `relatime` is coalesced, else
strict) and again from `os.fstatvfs` on the same descriptor (`ST_NOATIME` or
`ST_RDONLY` is disabled, else `ST_RELATIME` is coalesced, else strict). An
entry of filesystem type `overlay` is not classed: a read renews no access time
of a file held only in a lower layer, and no attempt is made to tell the layers
apart. The result is:

- `disabled` when both sources say disabled: preserve partial candidates and
  report it, so the user can remount read-write with `relatime` or
  `strictatime`, or leave partial cleanup off.
- `coalesced` when both say coalesced: candidates are eligible at the age limit,
  and the report carries the coalesced-confidence marker.
- `strict` when both say strict: candidates are eligible at the age limit.
- `unavailable` otherwise (an overlay, no match, disagreeing sources, or an
  unreadable `fdinfo`, `mountinfo`, or `statvfs`): preserve partial candidates
  and report why.

Amended 2026-12-26 (roadmap 3.1.2): the class is established once per mount for
planning, and again before each removal, by a new classifier, because a mount
can be remounted while a run is in progress. Anything but a usable class then
keeps the group and ends work in that target. A real remount during a run has
not been tried.

Human-readable output names the mount, the reason, and what to change;
structured events carry no mount path. The reason codes are `atime-disabled`,
`atime-overlay`, `atime-mount-unmatched`, `atime-sources-disagree`,
`atime-unreadable`, and, for the fallback reader below,
`atime-evidence-read-refused`. `nodiratime` is irrelevant, because atime is
read from regular files. Modification times only move last use later. They do
not make a `disabled` mount usable, because they show writes but not reuse.

Under `relatime` the kernel updates atime on a read only when the old atime is
not newer than mtime or ctime, or is more than 24 hours old, so after the first
read following a write it does not move again for up to 24 hours. A group that
agents use continuously but Cargo never rewrites therefore has a recorded age
that cycles through [0, 24 h). A limit of `2d` or more is never reached by such
a group; `1d` can briefly be, until the next read refreshes it. A pruned group
is rebuilt by the next build that needs it, which is rebuild cost, not a safety
failure: the build-tree lease, the acquired profile guard, fresh process
inspection, and member revalidation still exclude concurrent writers.

Because the mount ID does not depend on `st_dev`, btrfs subvolumes and bind
mounts resolve like any other mount. The lookup was checked on XFS, ext4,
tmpfs, overlay, and 9p mounts, and roadmap 1.2.2 checks it on ext4, XFS, and
btrfs images, bind mounts, and a btrfs subvolume.

Roadmap 1.2.2 recorded what Cargo 1.99.1 and 1.100.1 do to fingerprint times
five days after a build ([the record](design/access-time-evidence.json),
reproduced by the `mount-witness` workflow):

- `strictatime` and `relatime` mounts gave the same record. A no-op `build`,
  `check`, or `test` renews `atime` and writes nothing.
- On a `noatime` mount a no-op `build`, `check`, or `test`, and a read, leave
  both `atime` and `mtime` old. Neither cargo-sweep's rule nor this design's
  can then see a group that is only read, so the `disabled` class is what
  protects it: that class must not be removed or relaxed. The classifier is
  `rust_cleanup/atime_mounts.py`, which the tests of this wording and the mount
  witnesses run. Both preview and enabled removal use it.
- A file Cargo creates anew, such as dep-info after an edit, has a fresh `atime`
  on a `noatime` mount too, being a new file.
- A file rewritten without being read keeps its old `atime`; cargo-sweep's
  rule would take it and this design's keeps it. A copy that preserves times
  looks as old as its source.
- A file added to or removed from a unit's own directory, with no fingerprint
  file read or written, moves only that directory's `mtime`. The last-use rule
  counts it and cargo-sweep's rule does not.
- A dry run renews no file's `atime` where the kernel allows that, in a marked
  target or in one admitted through the partial-output fallback, whose reads
  ask for it (below). Listing a directory does renew the directory's `atime`,
  as any `ls` does. No rule reads it: last use is a file's `atime` or `mtime`,
  or a directory's `mtime`. `tests/test_cargo_witness_atime.py` requires both,
  on real Cargo output.

A baseline of today's whole-target sweep, on a generated workload, is in
[cleanup-baseline.json](design/cleanup-baseline.json). Its figures are
observations of one machine, not limits.

Partial cleanup preserves build script run units (section 11.6). On 2026-12-24
ten real targets on one machine, read without building or changing anything,
had a median of 0.03% of their bytes under run units, from 0 to 2.1%. Their
files recorded Rust 1.98.0-nightly to 1.102.0-nightly, including 1.100.1; all
ten used the per-unit layout and one also held the legacy layout. Eight had
build scripts that compile native code. This is one machine's sample, not a
general figure.

Reading metadata must not open fingerprint contents merely to calculate age.
That can refresh the evidence the cleaner is trying to measure. Empty,
unreadable, non-regular, or future-dated evidence receives an explicit result;
empty and unreadable evidence is unknown, while a valid future timestamp keeps
the group recent. The compatibility matrix must include `strictatime`,
`relatime`, known-disabled atime, and unavailable mount-policy information.

One existing reader does open fingerprint contents: the fallback of
[section 4.1](#41-conservative-evidence-for-partially-cleaned-output) parses a
fingerprint record to prove that a partially cleaned directory is Cargo output.
An ordinary read there renews the record's access time, so a regular sweep
could keep its group below the age limit indefinitely. That errs towards
preservation, but it would stop partial cleanup from working in exactly those
targets. That reader therefore opens the file with `O_NOATIME`, which Linux
allows to the file's owner and to a privileged process. When the kernel refuses
the flag with `EPERM`, the survey reads normally and notes the target; any
other error leaves the record unread, so it gives no evidence, and the target
is admitted only on its other evidence. open(2) gives `EPERM` as the one error
the flag adds; a filesystem that answers the flag with another is outside this
claim. The fallback's other reads, of rustc metadata, dep-info, incremental
cache files, and the marker of a holding directory left inside the candidate,
or of the candidate itself where it has such a name, ask the same way and note
the same refusal. A marker that is not a regular file when looked at marks
nothing. One that is, is opened without following a link and without waiting,
then checked again. If something that is not a regular file has replaced it
between that look and the open, the candidate is declined; another regular file
is judged by its content, and no file means no holding directory. Before, a
link swapped in was followed and a FIFO swapped in made the sweep wait. A
candidate that is itself a holding directory by the time it is surveyed is
declined too. Before partial cleanup is enabled, the inventory must mark a
noted target's access-time evidence as `unavailable`, so that its partial
candidates are preserved and the reason is reported. A filesystem that accepts
the flag and ignores it is not detected. A read there can set a time to the
moment of the read: newer than a past time, which keeps the group longer, but
older than a future one, which the age rule treats as age zero (section 11.3)
and so would have kept until then.

Some things keep no access time although the mount says it does, and the
classifier cannot see them. A file or directory marked not to record access
times (`chattr +A`) looks unused, so its age rests on modification times alone;
finding the mark would take an open and an `ioctl` for each inode. Such a group
in use is held by Cargo's lock, and one judged old too early costs a rebuild.
Partial cleanup is best left off for such trees. A read-only btrfs subvolume
records none either, but nothing can be removed there.

There must be one ordinary root-discovery pass and at most one ordinary
planning traversal of each accepted target. Metadata and process rereads for
guards are measured separately, not hidden to claim a single I/O operation. No
Cargo metadata subprocess, compiler invocation, upstream binary, or duplicate
whole-tree planning walk is part of the production pass. Performance evidence
must record planning walks, guard walks, process snapshots, peak memory, and
time to first safe reclamation under many-agent load. No latency benchmark is
yet available. Active output may exhaust the disk despite correct cleanup;
critical mode must not bypass protection to manufacture progress.

### 11.8. Reporting, compatibility, and deployment

Keep `CleanupOutcome.scanned`, `deleted`, and historical two-value unpacking
about target directories. Preserve existing whole-target dry-run conventions.
Add separately named planned, completed, failed, and preserved group counts,
completed member-path counts, and affected retained-target counts. Logical byte
estimates must be labelled estimates rather than bytes freed, and partial
failure must not increment a completed-group count.

If an exception escapes after entry into the remover, including during guard
release, record failure even with no confirmed paths. The final listed path may
be provisional. Omit it even when an earlier error already popped another path.
This lower bound can undercount removed members and affected targets. Take a
fresh measurement after every remover entry, even on refusal. An exception
before entry preserves the group. Returned refusals keep their ordinary
semantics.

On a real run, `artefact_inventory` brackets the shared planning pass. It
counts executable groups, eligible positions outside the supported modes,
planning refusals, unexamined targets and skipped entries. Each reached
`artefact_deletion` stage reports only that filesystem's completed, failed and
preserved dispositions, confirmed member paths and distinct affected targets.
Its start precedes the first lease attempt and its finish follows release,
including after refusal. When whole removal has already recovered or lost the
reading, a single stage records all withheld positions without leasing. It
finishes as `skipped` or `failed`, respectively. An interrupted stage reports a
failed finish with the known prefix if delivery succeeds. No counters are
inferred for unreported positions.

Verbose human output can name group members; structured events must not acquire
path, environment, or raw-error payloads. A preview lists disjoint operations
and labels group counts as planned; it cannot predict which deletions will
satisfy recovery during the later run. A preview counts as preserved, not
planned, the groups of a reclaim unit recorded `lease-held`,
`lease-custody-pending` or `lease-unknown` at planning, the groups of a reclaim
unit that contains any planned whole-target operation in that filesystem plan,
and the groups beyond the unit's per-plan group-count cap (each group taken
uses one slot whatever its outcome), because the real run deterministically
will not attempt them. A preview cannot predict runtime build-tree lease
acquisition or the hold-time cutoff.

A preview and a run record each group once, as `planned`, `completed`,
`failed`, or `preserved` with a reason, and derive every counter from those
records. A failed record may carry one too: `revalidation-changed` when a check
failed, `inventory-unavailable` when one could not be made, and
`removal-failed` when a removal failed. An inventory lists each skipped entry
or profile with a reason, so nothing skipped looks clean. Besides the
access-time codes, the reasons are:

- `active-build`, `lease-held`, `lease-custody-pending`, `lease-unknown`,
  `whole-target-in-unit`, `batch-group-cap`, `batch-hold-time`,
  `recovery-watermark`, `usage-unavailable`, and `cancelled`;
- `guard-busy`, `guard-lock-missing`, `guard-lock-unlisted`,
  `guard-filesystem-unsupported`, and `guard-unknown`;
- `fingerprint-unknown` (including an empty fingerprint directory),
  `revalidation-changed`, `removal-failed`, and `inventory-unavailable`;
- `orphan-entry`, `unrecognized-name`, `ambiguous-build-entry`,
  `unrecognized-unit-entry`, `unsupported-layout`, `nested-target-root`,
  `member-link`, and `member-other-device`;
- `unwitnessed-kind` (split debug information and build script run units among
  them), `no-output`, `shared-fingerprint`, and `run-group-cap`.

A group that age selects is counted under one reason, the first of: the guard's
lock files of its profile; `shared-fingerprint`; `unwitnessed-kind`;
`no-output`; then the access-time class of its mount. A group that age leaves
is not counted.

The preview that precedes removal holds a record for each planned group only,
and counts the groups it would keep by reason. It walks each target once,
judges targets in the order whole-target planning does, and settles a reclaim
unit's state from its targets on one filesystem, so a unit that spans two can
show groups beside a target removed whole on the other; removal checks again
under its guards. It adds no structured event.

The preview holds at most 512 records for each open reclaim unit, a unit being
open from its first target's walk to its last. Nothing caps the number of open
units. Where the targets of a unit are walked together, one unit is open at a
time; where the scan roots interleave them, all can be. A record cost about 515
bytes where this was measured, so 25 open units hold at most 25 × 512 × 515
bytes, about 6.6 MB, and each further open unit adds up to 264 kB.

Retain the current exit-status meanings and precedence: fatal invocation errors
return 1, invalid configuration returns 2, unresolved measured recovery returns
3, otherwise 0. Per-operation failures remain visible in failure counts and
warnings, including when the overall status is 0. Do not mask status 3 in the
systemd service. Unknown age or unsupported profiles are preservation outcomes,
not proof that a filesystem is healthy.

Three rules keep what could not be seen from looking clean:

- Every sweep, real or dry, warns once on standard error for each target whose
  files of Cargo output, read as evidence in deciding admission, could not be
  opened or read, with the number of files. Only the refusal of `O_NOATIME`
  itself, which a normal open answers, is left out; an `EPERM` from that open
  or a later read counts. No event carries the path.
- A target of unknown activity withholds its reclaim unit, as
  `inventory-unavailable`, the weakest of the unit's states, because nothing
  has asked whether a build is using it.
- A target whose filesystem cannot be identified is counted as not examined, as
  `inventory-unavailable`. It does not withhold its unit, since a unit is
  settled from the targets on one filesystem.

The completed feature is enabled in the ordinary command and existing timer.
The rollout task must document that behaviour change before release and verify
`--no-artefacts` and `enabled = false` as rollback paths. Keep the current
working example configuration valid; proposed keys and flags belong in the
users' guide only once implemented. This documentation change adds no runtime
feature, package dependency, or production configuration change.

### 11.9. Verification and acceptance gates

The [pending custody record](design/combined-custody-2026-12-30.md) adds the
pending-link veto and repeats installed recovery. Managed writer lifetime
requires a separate concurrent witness.

The [interaction receipt](design/combined-matrix-2026-12-30.md) separates
prepared inputs from witnessed execution. Preserve this distinction when adding
a refusal or a new custody state.

The [installed recovery record](design/installed-cargo-2026-12-28.md) covers
normal-mode cleanup and ordinary Cargo recovery on one measured mount. It
distinguishes the 1.99.1 legacy layout from 1.100.1 per-unit output. This
evidence does not qualify concurrent writers or justify removing build script
run units.

The [JSON contract cases](design/combined-sweep-cases.json) fix TTL limit
rules, exact age boundaries, name parsing, descendant suppression, and recovery
outcomes. Their consistency has been checked independently; they are proposed
acceptance vectors, not evidence of an implementation. Extend them into real
filesystem and Cargo fixtures in the roadmap.

Artefact-age cases are in whole days and do not inherit a mode's TTL.

| Property                  | Required evidence                                                                                                                                                                       | Limit to state explicitly                               |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Shared pass               | Instrument discovery and planning: one root pass and one inventory per target when both strategies are enabled.                                                                         | Guard rereads are extra work.                           |
| Artefact age limit        | The `2d` default, `1d` and longer, CLI/TOML precedence, rejected sub-day units, and unchanged limits across mode transitions.                                                           | Timestamp sources and equality comparisons differ.      |
| Disjointness              | Property-generated target/profile/member plans contain no whole target and descendant group operation, including invalidated-parent cases.                                              | External mutation remains a runtime concern.            |
| Recent-target reclamation | A mixed-age target survives while its old recognized group is pruned and its recent group, roots, locks, and unknown entries survive.                                                   | Recency means recorded times.                           |
| Build exclusion           | Real Cargo processes respect the profile guard; busy and uncertain profiles are skipped, cancellation releases locks, and a build starting after planning is protected.                 | A supported command/version matrix is required.         |
| Group consistency         | Changed evidence aborts before mutation; injected member failures retain fingerprint evidence and report partial work.                                                                  | Interrupted mutations are not atomic.                   |
| Shared recovery           | Injected usage sequences stop both strategies at the same watermark, including after partial failure or an unreadable reread.                                                           | Do not fill the operator's host disk to test pressure.  |
| Rebuild correctness       | Real Cargo build/check/test succeed after permitted pruning; a subsequent no-change build remains valid. Compare eligible sets with the pinned upstream on readable supported fixtures. | Preserve and document intentional upstream differences. |

Combinatorial coverage crosses mode and prior state, artefact age limit,
whole-target eligibility, group age, active or uncertain ownership, profile
guard state, build-tree lease state, layout, atime policy, dry run, and usage
failure. Use pairwise generation plus directed cases for critical mode with a
new build, a partially failed group that reaches recovery, and a changed parent
whose suppressed groups must not reappear. Do not present pairwise coverage as
a proof over all schedules.

A separate many-agent acceptance slice must exercise isolated and shared
targets, unrelated active targets alongside reclaimable targets, concurrent
cleaner invocations sharing the lock, queued Cargo builds, and interruption.
Use deterministic process/usage adapters for stress and failure ordering, plus
real-Cargo command and rebuild checks. No formal race-freedom claim is made.

The
[installed companion receipt](design/installed-companion-custody-2026-12-28.md)
records the bounded source and wheel witnesses on the root/custody join. Its
Python writers and real scope-loss checks do not supply native Cargo admission
or many-agent acceptance. Keep these evidence boundaries explicit before
changing defaults or qualifying a release.

### 11.10. Deferred scope

The initial combined feature excludes toolchain-installed filtering, explicit
toolchain hashes, timestamp markers, target-size quotas, `--all`, orphan-hash
recovery, `incremental`, `examples`, and unhashed final-output pruning. It also
excludes separate external build-directory discovery, nested target roots and
fingerprint directories at any other depth, more permissive profile-scoped
build ownership, Windows support, and any relaxation of active build protection
in critical mode. Reconsider each only with its own evidence and decision; none
is a prerequisite for the requested combined sweep.

## 12. Process-lifetime build-tree leases

This section describes implemented behaviour added after the import. It
strengthens the deletion guards in section 6; it does not replace them.
[ADR 002](adr-002-process-lifetime-build-tree-leases.md) records the decision.

### 12.1. Shared reclaim-unit identity

A build and the cleaner must name the same directory before either acts.
`lease_identity.reclaim_unit` maps any path to the outermost ancestor,
including itself, that is named `target` or holds `.rustc_info.json` or
`CACHEDIR.TAG`. Both sides apply that function, so a lease on a nested build
covers every ancestor candidate that contains it. `cargo_env` interprets the GNU
`env` wrapper, including unset and assignment forms, and `cargo_wrapper`
combines it with Cargo's arguments, so the resolver sees the environment and
arguments Cargo observes. `cargo_dirs` then resolves Cargo's target and build
directories from configuration, environment, command line, and workspace
discovery without creating output or invoking Cargo. `package.workspace`
pointers take precedence over ancestor workspaces, and exclusions match
workspace-relative path prefixes as Cargo does. Workspace-root templates are
expanded only in build-directory settings; target-directory values stay
literal. Cargo command aliases from `[alias]` or `CARGO_ALIAS_<NAME>` are
refused, because Cargo could expand one to an output directory the launcher
cannot see. Every visible spelling of a directory is leased, which can
over-protect but never under-protect.

`lease_registry` stores one persistent lock file per unit under
`$XDG_STATE_HOME/rust-cleanup/leases`, with a `.unit` sidecar recording the
canonical path and a versioned marker file. Lock files are opened without
following links and are never truncated, unlinked, or rotated while clients may
use them. Units are acquired in bytewise order.

The sidecar is for an operator. Publication reads it, to leave a right one
alone, but no lock or deletion decision may depend on it. Publication is
best-effort: something in the way, such as a directory, stops it. Every
acquisition attempts it, including that of each build started under a lease (an
opted-in unleased start may proceed without one), so one that is a regular file
owned by the effective user, with exactly the expected bytes, is left without a
write or a sync. Anything else is written again, synced, and renamed into
place. A failure met by a sweep is reported as a `sidecar_publication` record
and a warning naming the unit's digest and the failed step. The launcher
reports nothing: it has no channel that could not disturb the build, and a
later sweep that leases the unit meets a persisting failure again. A sidecar
whose name has not reached the disk is harmless after a crash: its bytes were
synced before it had that name, so it is whole or absent, the next lease on the
unit writes an absent one, and until then a sweep locks and deletes as before.

### 12.2. Build-side shared leases

`rust-cleanup-lease -- COMMAND...` resolves the units, takes shared leases, and
execs the workload with the descriptors inherited, so signals, terminal
handling, and the exit status are the workload's own
([ADR 002](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-22-exec)).
The lease covers admission waits, compilation, and supervised tools because it
is taken before the workload starts. Descriptors are inheritable: `flock`
releases the lease when the last process holding one exits, so killing the
workload does not release protection while a process it started still runs.
Their numbers are published in `RUST_CLEANUP_LEASE_FDS` so a supervisor that
closes descriptors by default can pass them on explicitly. A workload whose
identity, registry, or lock capability cannot be established is refused before
it starts, as is one whose Cargo `--config` cannot be read or decided
([ADR 002](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-25---config)).

A refusal exits 2, and a workload can exit 2 too, so the launcher offers an
opt-in marker for callers that must tell them apart. `--refusal-fd` names a
writable descriptor above the standard streams; on a refusal, and only then,
the launcher writes one bounded `refusal=<class>` line to it. The classes are
`unresolved`, `registry-unavailable`, `busy`, `environment-changed`, and
`descriptor-handoff`, matching the resolution and acquisition phases. The
workload never inherits the descriptor, so a workload status writes nothing.

A descriptor that names the same file as an inherited or acquired lease,
detected by device and inode, so a duplicate is caught too, is refused before
any marker is written because that write would corrupt a registry lock file.
The marker is a diagnostic and is written last, after every lease is released:
the launcher polls the descriptor, then writes on a daemon thread it waits for
at most one second, so an unread pipe cannot hold a lease even when the write
stalls. An unavailable descriptor is reported on standard error while the
refusal status still applies. Omitting the option leaves the previous behaviour
unchanged.

`--unleased-on-refusal` is the opt-in exception to refusing: the launcher
records the refusal in the named journal and execs the workload, after waiting
for and holding every lock file it can still reach for the workload's trees. It
skips a lock only when no cleaner could be holding it, and otherwise waits or
refuses. A held tree is never started unleased
([ADR 002](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-22-unleased-start-on-refusal)).

The launcher is installed as a console script and is intended for the
build/gate launcher, not for each `RUSTC_WRAPPER` invocation.

A missing standard input, output, or error becomes `/dev/null` before any lock
file is opened, so that no lease is held on a standard descriptor. A message is
dropped when standard error is absent, and is never sent to standard output.

### 12.3. Cleanup-side exclusive leases

Planning inspects the kernel lock table without writing registry state and
records `lease-held`, `lease-custody-pending` or `lease-unknown`. The table is
read in pieces that can shift past a held lock when others are taken or dropped
meanwhile, so it is read several times with different read sizes and merged;
the result is a forecast that makes a miss unlikely but not impossible
([ADR 002](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-17)).
Deletion never relies on it. Reclamation acquires the exclusive lease without
waiting, records either reason when it cannot, and otherwise holds the lease
until the removal returns. Under the lease it revalidates the recorded device
and inode, then the fresh build detector, Cargo lock, activity snapshot, Cargo
evidence, and scope. The existing checks remain for unmanaged callers. Pressure
and critical modes change which unleased trees are eligible, never whether a
leased tree may be removed.

For supervised custody, `lease_inspection.is_link_fenced` classifies a lock
inode as fenced when `st_nlink > 1`. More than one hard link therefore prevents
reclamation, even when the kernel lock is no longer held. The cleaner applies
this rule after obtaining the exclusive lease. The check and the exclusive
acquisition interlock with fence creation, so a cleaner cannot pass the check
while a custodian is arming a fence.

At exclusive acquisition, `lease_inspection.exclusive_status` compares the held
descriptor with the final name under the open registry directory without
following links. Both must identify the same owned regular inode. A missing
name, invalid metadata or a read failure yields unknown. Either sample can show
a pending link. This check can veto a claim and cannot grant one. It does not
cover a subsequent non-cooperating registry replacement.

### 12.4. Receipts and telemetry

Every protected or deleted candidate is offered a bounded local receipt under
`$XDG_STATE_HOME/rust-cleanup/receipts`, naming the sweep, candidate path,
selected mode, and decision. Targets preserved before planning are recorded
with decision `target-unresolved` and mode `unknown`; those discovery keeps
because of a mount carry `mount-point` or `mount-unknown` and the same mode,
also when an incomplete scan ends the sweep. Other omissions get no receipt;
the report names them. Candidates the deletion pass never attempted are still
recorded: `recovery-watermark` when the exit threshold stopped it, and
`usage-unavailable` when usage could no longer be measured. Each sweep file is
size-capped, and only the newest files are retained; a sweep that reaches its
byte cap writes one truncation marker, so later decisions in that sweep are
omitted rather than overflowing the file. Exported telemetry keeps aggregate
counters including `protected_lease_held`, `protected_lease_unknown`,
`protected_lease_custody_pending`, and `protected_path_replaced`. It never
carries a path. An unresolved pressure warning names how many candidates were
protected, distinguishing protected space from a reclaim that freed too little.

### 12.5. Guarantee boundary and verification

The strict guarantee applies only to trees whose writers and cleaner all
participate and whose workload preserves or explicitly passes on the lease
descriptors. The supervised extension is limited to contained, uncached writers
under the trusted direct adapter path. Detached writers and cache writers are
outside its guarantee. Unmanaged writers remain covered only by the process
snapshot, Cargo-lock probe, activity, evidence, and scope checks. The registry
must be private, outside every deletion candidate, on a filesystem with working
advisory locks, and shared by every participant; a different marker version is
reported as unknown and preserves the tree. Planning reads the kernel lock
table, so launcher and cleaner must share a PID namespace for the read-only
query to observe a shared holder; deletion takes the exclusive lock regardless.

Custodian loss can drop the physical kernel locks while a writer remains.
Pending hard links remain on the registry lock inodes and block upgraded
cleaners through the link-count interlock. They do not preserve kernel lock
ownership, and older cleaners do not honour them. Recovery is safe only after
all writers are verified to have exited. An operator then inspects the private
registry, identifies the pending links for that invocation, and removes only
those reviewed links. Do not remove a lock inode or registry marker.

Roll out cleaner support before enabling supervised producers. For rollback,
disable new producers first and retain upgraded cleaners until existing writers
have exited and their pending links have been reviewed and cleared. This
sequence documents the compatibility boundary and does not authorize a
deployment.

The suite exercises real registries and child processes: an equally old leased
tree survives while an unleased control is reclaimed; the held build then
completes against its own artefacts and becomes reclaimable after its lease
ends; a builder arriving after planning is still protected; a builder cannot
acquire the tree during deletion; two shared holders coexist; a killed workload
does not release a surviving child's lease; split target/build roots, aliases,
nested candidates, unreadable lock capabilities, replaced paths, dry runs, and
pressure modes preserve the expected trees; and receipts identify each
decision. Property tests cover generated ancestor sets and outermost-marker
mapping in `tests/test_lease_identity.py`, and generated
shared/exclusive/release sequences in `tests/test_lease_registry_properties.py`.

### 12.6. Supervised lease custody

The
[ratified supervised lease extension](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-27-supervised-lease-custody)
separates process membership from registry ownership. The producer owns the
locks and durable fence. The supervisor owns placement and launch gating. The
cleaner still requires an exclusive lock and refuses linked locks. It checks
link count after acquiring that lock, then reports `lease-custody-pending` for
a linked lock. The corresponding `protected_lease_custody_pending` telemetry is
aggregate and carries no path.

Custody compatibility decisions are pure functions in `custody_policy`.
`custody_protocol` translates environment envelopes. The custodian uses
`custody_arm` to consume one arm packet and close every received descriptor on
rejection or validation failure. Only an accepted events handle transfers to
the custodian. `CustodyEnvironment` supplies descriptor identity, persistence
and scope reads. `CustodyProcess` supplies fork, session creation, inherited
descriptor discovery and bounded diagnostics. The kernel adapters implement
these ports. The custodian acknowledges execution only after persistence
succeeds, then retains ownership until the original scope is empty.

[^cargo-clean]: [Cargo clean reference](https://doc.rust-lang.org/cargo/commands/cargo-clean.html),
                consulted 2026-11-12.
[^package]: [Package configuration](../pyproject.toml) and
            [import provenance](developers-guide.md#source-import).
[^process]: [Process ownership](../rust_cleanup/active_build.py), [process inspection](../rust_cleanup/proc_inspection.py),
            and [Cargo lock probing](../rust_cleanup/cargo_locks.py).
[^sweep]: [Sweep orchestration](../rust_cleanup/sweep.py), [run and outcome contracts](../rust_cleanup/diagnostics.py),
          and [filesystem adapters](../rust_cleanup/filesystem.py).
[^roots]: [Root selection](../rust_cleanup/roots.py) and
          [configured root expressions](../rust_cleanup/scan_root_expressions.py).
[^pathlib]: [Python 3.14 pathlib documentation](https://docs.python.org/3.14/library/pathlib.html#querying-file-type-and-status),
            consulted 2026-11-12;
            [explicit root inspections](../rust_cleanup/roots.py).
[^discovery]: [Discovery](../rust_cleanup/discovery.py), [Cargo-evidence classification](../rust_cleanup/cargo_layout.py),
              and [multi-root confinement](../rust_cleanup/sweep_discovery.py).
[^pressure]: [Pressure transitions](../rust_cleanup/pressure.py), [planning](../rust_cleanup/planning.py), [recovery predicates](../rust_cleanup/plans.py),
             and [usage readings](../rust_cleanup/usage.py).
[^state]: [State format and replacement protocol](../rust_cleanup/state.py).
[^reclamation]: [Ordered reclamation guards](../rust_cleanup/reclamation.py), [activity revalidation](../rust_cleanup/reclaim.py),
                and [recoverable removal](../rust_cleanup/removal.py).
[^cli]: [CLI and exit statuses](../rust_cleanup/cli.py), [configuration loading](../rust_cleanup/config_loading.py),
        [configuration validation](../rust_cleanup/config_values.py),
        and [invocation lock](../rust_cleanup/locking.py).
[^xdg]: [XDG Base Directory Specification](https://specifications.freedesktop.org/basedir/latest/),
        consulted 2026-11-12;
        [implemented config and state fallback](../rust_cleanup/xdg.py).
[^telemetry]: [Event validation and diagnostic logging](../rust_cleanup/observability.py)
              and [sweep event boundaries](../rust_cleanup/sweep_telemetry.py);
              [StatsD export](../rust_cleanup/metrics.py),
              [series derivation](../rust_cleanup/statsd_lines.py), and
              [ADR 003](adr-003-statsd-metrics-export.md).
[^verification]: [Pressure verification](../tests/test_config_and_pressure.py), [pressure properties](../tests/test_pressure_properties.py), [root-selection properties](../tests/test_scan_roots.py), [state round trips](../tests/test_state.py),
                 [oldest-first properties](../tests/test_pressure_cleanup.py),
                 and [deletion guard contracts](../tests/test_reclamation.py).

[^sweep-time]: [cargo-sweep time selection](https://github.com/holmgr/cargo-sweep/blob/94a7cf012d40d314896c0fa6986132b0a1e931ba/src/fingerprint.rs#L109-L169)
               and
               [day conversion](https://github.com/holmgr/cargo-sweep/blob/94a7cf012d40d314896c0fa6986132b0a1e931ba/src/main.rs#L223-L232).
[^sweep-groups]: [Hash parsing and profile-group removal](https://github.com/holmgr/cargo-sweep/blob/94a7cf012d40d314896c0fa6986132b0a1e931ba/src/fingerprint.rs#L39-L59)
                 and
                 [member directories](https://github.com/holmgr/cargo-sweep/blob/94a7cf012d40d314896c0fa6986132b0a1e931ba/src/fingerprint.rs#L206-L288).
[^cargo-layout]: [Cargo build-cache layout and stability boundary](https://doc.rust-lang.org/cargo/reference/build-cache.html),
                 consulted 2026-11-12.
[^access-times]: [Linux mount access-time options](https://man7.org/linux/man-pages/man8/mount.8.html),
                 including `relatime`, `strictatime`, and `noatime`, consulted
                 2026-11-12.

[^crosshair-contracts]: [CrossHair contract targeting and configuration](https://crosshair.readthedocs.io/en/latest/contracts.html),
                        consulted 2026-11-12.
[^hypothesis-stateful]: [Hypothesis stateful testing guidance](https://hypothesis.readthedocs.io/en/latest/stateful.html),
                        including when ordinary generated sequences suffice,
                        consulted 2026-11-12.

## Supervised lease custody

The
[ratified supervised lease extension](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-27-supervised-lease-custody)
separates process membership from registry ownership. The producer owns the
locks and durable fence. The supervisor owns placement and launch gating. The
cleaner still requires an exclusive lock and refuses linked locks. It checks
link count after acquiring that lock, then reports `lease-custody-pending` for
a linked lock. The corresponding `protected_lease_custody_pending` telemetry is
aggregate and carries no path.

Custody compatibility decisions are pure functions in `custody_policy`.
`custody_protocol` translates environment envelopes and arm packets.
`CustodyEnvironment` supplies descriptor identity, persistence and scope reads.
`CustodyProcess` supplies fork, session creation, inherited descriptor
discovery and bounded diagnostics. The kernel adapters implement these ports.
The custodian acknowledges execution only after persistence succeeds, then
retains ownership until the original scope is empty.

### Selection and changes of canonical name

A canonical root selected before locking remains the boundary through
discovery, identification and removal. A changed name cannot delegate its
authority to a new destination. Check the roots again before crediting
completed scans. Discard a redirected walk and abandon the incomplete sweep.
Revalidate canonical target and holding paths under the lease even when the
same inode is reachable elsewhere in the selected set. This covers persistent
changes at those observations. It cannot exclude a substitution and restoration
between checks or a race after the final check.

Selection authorizes a canonical directory name. It does not capture the
identity of a directory before it is first scanned. An ordinary directory
created at that same name before discovery is subject to the same discovery
rules. Once a candidate identity is recorded, replacing it invalidates the
operation. A surviving inode reached through a different canonical path is also
insufficient.
