# rust-cleanup users' guide

This guide is for Linux developers and operators who want to remove stale Rust
build output across repositories or worktrees. It covers installation, preview,
configuration, diagnostics, and scheduled use. Maintainers should also read the
[developer guide](developers-guide.md)
and [technical design](design-doc.md).

The current command removes whole target directories. Artefact-level pruning
inside retained targets is
[proposed](design-doc.md#11-proposed-combined-target-and-artefact-cleanup) and
tracked in the [draft implementation roadmap](roadmap.md). A dry run already
[previews](#the-artefact-preview) what it could remove.

## Install from a checkout

The package requires Python 3.14 or newer on Linux. It reads `/proc` to inspect
build processes and uses advisory filesystem locks. Its one direct runtime
dependency is [Cyclopts](https://cyclopts.readthedocs.io/), which parses the
`rust-cleanup` command line; installing the package installs it and its own
requirements. The rest is Python's standard library, and Cargo is not required
to run the cleaner. The commands below install the local checkout rather than a
published package.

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

### The artefact preview

Unless artefact cleanup is [turned off](#artefact-settings), a dry run prints a
preview after its usual lines. It covers old *groups*, the files of one
compiled item, in the targets that are kept. A preview changes no groups.
Targets that would be removed whole are not counted again.

```plaintext
Artefact preview: dry run only. No groups were removed.
  Old groups eligible for guarded removal: 214, in 2 kept target(s)
  Estimated size of those files: 3.2 GiB (not a measure of space freed)
  Old groups it would keep, by reason: 37
    22: a build might not restore this kind of file
    12: over the limit of one run for one build tree
    3: a build lock file is missing
  Entries not recognized as groups, and kept: 4
```

The estimate adds up the sizes of the files in each group. It is not the space
a removal would free: a file also linked from outside its group is counted,
although removing the group frees nothing of it. A later run under disk
pressure may stop as soon as there is enough space, so the preview is the most
it could take.

The planned removal feature counts only confirmed paths after an interruption.
A group can fail with zero confirmed paths and zero affected targets in the
report even if files disappeared. Check actual disk usage to assess recovery.
The preview itself does not attempt those removals.

`Targets not examined` appears when some targets' groups could not be assessed,
with the reason; the other figures leave those targets out. A target on a file
system whose usage cannot be read is one of them.

Every old group of a build tree is kept when one of its targets is to be
removed whole, when a build may be using it, or when its lease is held or could
not be checked. It is also kept when part of one of its targets could not be
read, so that the target's last use is unknown: such a target is not asked
about builds, so one may be running there.

With `--verbose` the preview also names each target that has planned groups,
with their count and estimated size, then each group by its fingerprint
directory (or, in Cargo's per-unit layout, its unit directory) and the days
since its last use. Groups that would be kept are counted, not named. One run
plans at most 512 groups for each build tree and 100,000 in all, so the verbose
output is at most that many group lines and one line for each target.

cargo-sweep 0.8.0 does not reclaim Cargo's per-unit layout. A dry run of that
tool can therefore report no candidates even when this preview finds old
per-unit groups. The cleaner also checks for recent use beyond the fingerprint
access time and keeps a group when required evidence is unavailable.

The preview reads each kept target once, in the same pass as the age check. It
uses more processor time and memory than a dry run with `--no-artefacts`: on
300 targets holding 12,000 old groups, 11.2 s of processor time against 6.4 s,
and 45 MiB of memory against 36 MiB. Memory grows with the number of build
trees whose targets are named apart from each other on the command line, by at
most 512 records of about 515 bytes for each. A dry run asks the kernel to
leave every file's access time alone. The kernel can refuse, as it does to an
unprivileged process for another user's file. A file of a
[partially cleaned target](#partially-cleaned-output) is then read normally,
and the target is reported as not examined. A filesystem that accepts the
request and ignores it is not detected.

## Run a cleanup

Remove `--dry-run` to apply the policy:

```bash
rust-cleanup --verbose .
```

With no positional roots, the command uses `[scan].roots` from configuration,
or the built-in `~/.lody/repos`, `~/Projects`, `~/scratch`, `~/worktrees` and
`~/work` roots when no list is configured. A supplied root list replaces the
configured roots for that invocation.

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

| Root condition                              | Behaviour                                     |
| ------------------------------------------- | --------------------------------------------- |
| Explicit path missing or not a directory    | Fail with status 1.                           |
| Configured path missing or not a directory  | Report and skip it; scan the other roots.     |
| Built-in default missing                    | Count it as absent. Name it with `--verbose`. |
| Root cannot be inspected                    | Refuse the sweep.                             |
| Repeated, nested, or equivalent linked root | Keep the outermost canonical selection once.  |

A symbolic link supplied as a root can resolve to a directory. Links found
inside the walk are not traversed for cleanup. The root directory itself is
never a deletion candidate.

An alias from a default to the whole home or one of its ancestors is invalid.
Before upgrading, preview the expanded fallback. To keep the earlier scope, set
`roots = ["~/.lody/repos", "~/Projects"]` under `[scan]`.

Read the two `Scan roots` lines on standard error together. For example, a host
missing one default could report:

```plaintext
Scan roots origin=builtin requested=5 effective=4 absent=1 invalid=0 deduplicated=0
Scan roots scanned=4 failed=0
```

The first line and `root_selection` event describe the selected list. The
origin is `builtin`, `config` or `cli`. An invalid positional root stops the
command at the first error. The summary counts that entry as absent or invalid
and reports the rest as withheld, even if earlier entries were valid.

The second line and `discovery` event count successful and failed walks
separately. A selected root that is itself a recognized
[holding directory](#stopped-removals) contributes to neither count. Discovery
leaves it untouched. A holding directory inside a root does not prevent the
surrounding walk from completing. If lock contention prevents discovery, there
is no second line. Any incomplete walk prevents removal and returns status 1.
Status 3 continues to indicate unresolved pressure.

For managed installations, check the rendered configuration before relying on
the fallback. The
[role at df12-ansible #130](https://github.com/leynos/df12-ansible/pull/130)
leaves management off by default and supplies two entries when enabled without
an override. Set `rust_cleanup_scan_roots` explicitly to all five entries when
enabling management to match the fallback, as in the
[Rohga override](https://github.com/leynos/dev-env-rocky/pull/576). Disabling
management leaves existing settings intact. After rollout, check the scheduled
invocation's origin and coverage in the journal.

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

A directory accepted this way is build output on that evidence alone. It is not
searched for other content, so a manifest written by `cargo package` or a
trybuild fixture, a symbolic link, a nested repository, or a very large number
of files beneath it does not keep it. Deletion removes a symbolic link without
following it. Something mounted inside the directory does keep it; see
[mounted directories](#mounted-directories).

Discovery omits symbolic links, source trees, unmarked candidates without
evidence, lookalikes, and mounted directories. Verbose output shows their fixed
reasons: `symlink`, `source-tree`, `unmarked-no-evidence`, `lookalike`,
`mount-point`, and `mount-unknown`. A run that finds no target but declined
candidates says how many on standard output, and `--verbose` lists them. The
count covers only candidates that discovery considered and declined; it does
not show whether discovery missed disposable output. A custom output directory
without `.rustc_info.json` is never considered, so it appears in no count.

The walk skips `.git`, `.svn`, `.hg`, `node_modules`, `__pycache__`,
`.pytest_cache`, `.cargo`, and `.rustup`. It does not clean Cargo's downloaded
package cache or installed Rust toolchains.

### Mounted directories

Deleting a directory also deletes the contents of anything mounted inside it,
including a bind mount from the same filesystem. A directory with a mount point
at or below it is therefore kept, whether or not it would otherwise be
accepted. This includes a filesystem mounted on the output directory itself,
such as a `tmpfs` used as `target`: the cleaner does not empty it.

The cleaner reads the mount table, `/proc/self/mountinfo`, during discovery and
again as the last check before deletion. It reports one of two reasons:

| Reason          | Meaning                                                     |
| --------------- | ----------------------------------------------------------- |
| `mount-point`   | Something is mounted at or below the directory.             |
| `mount-unknown` | The mount table could not be read or understood completely. |

A directory kept at discovery is not searched, so nothing inside it is offered
for deletion on its own. On a system without `/proc/self/mountinfo` every
target is reported as `mount-unknown` and nothing is deleted; build-process
inspection, which also needs `/proc`, already preserves every target there.

The check has two limits:

- It is not a lock. A filesystem mounted after the last read, including while
  the directory is being removed, is not seen and its contents can be deleted.
  Do not add mounts inside build output while a cleanup is running.
- It sees the mounts visible to the cleaner's own process. A mount made in
  another mount namespace, such as inside a container, that does not propagate
  to the cleaner is not listed; the cleaner cannot reach its contents either.

### Partially cleaned output

A partial cleanup can delete `.rustc_info.json` and Cargo's profile names while
leaving dependency output behind. The base rule above then declines the
directory as `unmarked-no-evidence` or `lookalike`, even though it may still
hold gigabytes of build output. A conservative fallback reconsiders those two
declines; a base decline for a symbolic link or a source tree stays final.
Everything in this section, including every `fallback-*` reason, applies only
to directories the base rule declined.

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

A sweep or a dry run that reads these files asks the kernel to leave their
access times as they were, so that checking them does not make them look
recently used. Whole targets are not aged by access time, so none of this
changes when one is removed.

A file that cannot be opened or read, other than by a refusal of that request,
gives no evidence, which can only stop its target being admitted. Each sweep
then warns on standard error, once for each such target, naming it and counting
the files. That includes a file that a build running at the same time removed
between being listed and being opened, so a single such warning beside an
active build is no sign of a fault.

The warning covers the reads that decide whether a directory is admitted. The
check for nested source trees that precedes a removal also passes over these
files, but its answer does not depend on them, and it reports none.

A revalidated provenance record may replace one missing family, so one live
family plus a fresh record is enough; see
[record verified output](#record-verified-output). Every other safeguard still
runs before deletion, and a declined candidate is left untouched.

The fallback looks for fingerprints in `.fingerprint/` and for compiler output
in `deps/`. Cargo's per-unit build layout has neither, so a partially cleaned
target of that layout may not be recognized. It is then kept.

Reading these files does not renew their access times, with two exceptions. The
kernel can refuse the request, as it does to an unprivileged process for
another user's file: the file is then read normally, and the
[artefact preview](#the-artefact-preview) does not examine that target. And a
filesystem may accept the request and ignore it, which is not detected. Listing
a directory renews its access time, as `ls` does. The marker of a holding
directory left inside such a target is read in the same way. A marker that is
not a regular file, a link or a FIFO among them, marks nothing. But a target is
left alone if such a marker, or one of its own, is replaced by one of those
between the check that it is a regular file and its opening.

The fallback is deliberately conservative and makes no promise of zero false
positives. It declines these partially cleaned Cargo trees, which are remaining
omissions rather than faults:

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
count, then Git's answer. A candidate the fallback admitted here is preserved
with the existing `evidence-lost` reason instead when its remaining evidence no
longer satisfies admission before deletion. Losing one of two live families
does not, by itself, decline the candidate: one family plus a matching
provenance record still meets the minimum, so preservation follows the
admission rule rather than the loss of any single artefact. A directory the
fallback admitted keeps the same vetoes until it is deleted, even if it gains a
`CACHEDIR.TAG` file or Cargo's layout in the meantime.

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

Durations require a positive integer followed by `s`, `m`, `h`, or `d`;
examples are `90s`, `10m`, `2h`, and `7d`. A day is 86,400 seconds. A duration
whose number of seconds is too large for planning to convert, above about
`1.8e308`, is refused as a configuration error, exit status 2. Percentages must
be integers from 0 through 100. Recovery thresholds must be lower than their
respective entry thresholds, and the critical entry threshold must exceed the
pressure entry threshold. Activity at exactly the cutoff remains protected.

Command-line settings override TOML settings, which override defaults:

```bash
rust-cleanup --dry-run --normal-stale-after 4h --pressure-stale-after 20m .
```

Unknown TOML keys fail before deletion. Malformed values also fail unless an
explicit command-line setting replaces them first, because command-line
overrides are applied before the merged settings are validated; an unknown key
is always rejected. The `[cleanup.artefacts]` table is stricter: see
[Artefact settings](#artefact-settings). A missing config file uses defaults,
including when its path was supplied with `--config`; check the file exists
when selecting a custom policy. An integer in the file that is longer than
Python will read, by default more than 4,300 decimal digits (Python's own
limit), is a configuration error that names the file, exit status 2. In that
case no command-line setting replaces it, because the file is not read.

## Artefact settings

For a real run in any mode, pass `--artefacts` to remove eligible old build
groups from retained targets. First preview the same roots with
`--dry-run --artefacts`. The command selects whole targets first. It will never
switch to deleting individual groups from a target whose whole removal was
cancelled. Busy build trees and profiles with uncertain lock or access time
evidence are preserved. Build script run units are excluded.

In this development candidate only the explicit switch enables group removal.
An age or a file setting alone changes preview policy. Use `--no-artefacts` to
disable both preview and removal of groups. In pressure and critical modes,
whole targets and groups share one recovery watermark per filesystem. The
command stops as soon as measured usage falls below it. Equality allows another
attempt. Even a failed removal can change usage. If the next reading fails, the
command preserves remaining groups there and reports unresolved pressure (exit
status 3). The command reports group outcomes independently of deleted targets.
A failed group can have lost some files. Follow it with an ordinary build in
the workspace.

The cleaner measures usage after each group removal attempt, including a failed
first call. If the reading fails, it warns and stops removing groups on that
filesystem. Other filesystems can still proceed. A missing normal-mode reading
alone does not signal unresolved pressure.

```toml
[cleanup.artefacts]
enabled = true
stale_after = "2d"
```

`enabled` is `true` or `false` and defaults to `true`. `stale_after` is the age
at which an artefact counts as old, in whole days such as `2d` or `7d`, and
defaults to `2d`. Hours, minutes, seconds, and bare numbers are refused,
because access times are only accurate to about a day. The same age applies in
every mode; the modes' own `stale_after` values do not change it. Files or
directories marked not to record access times (`chattr +A`) look unused however
often they are read, so leave partial cleanup off for trees that hold them.

| Command line                         | `enabled` in the file | Result                |
| ------------------------------------ | --------------------- | --------------------- |
| neither switch                       | absent or `true`      | enabled               |
| neither switch                       | `false`               | disabled              |
| `--artefacts`                        | any boolean           | enabled               |
| `--no-artefacts`                     | any boolean           | disabled              |
| both switches                        | any                   | usage error, status 2 |
| `--artefacts=false` or the other one | any                   | usage error, status 2 |

A switch may be repeated. An explicit `=false` anywhere is an error, even when
the bare switch is also given.

`--artefact-stale-after DURATION` outranks the file's `stale_after`. It does
not turn the strategy on. Given more than once, every value must be valid, and
the last one wins. An invalid value in this table stops the command with status
2 even when an option overrides it, and `--no-artefacts` does not skip the
check: correct or remove the line the message names. Releases before this one
refuse the table as unknown.

The names use the spelling `artefact`, not `artifact`.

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
given. The record is never a deletion permit. Before removing a directory the
fallback admitted, reclamation still re-runs the Git rule, every veto, the
live-family minimum, and every existing safeguard.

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
activity, Cargo evidence, root containment, and the mount table again. An
uncertain process snapshot can preserve every target. Output named by Cargo
environment variables or `--target-dir` is included in ownership detection.

A snapshot is uncertain when the process table cannot be listed, a process's
name cannot be read, or a build process's working directory, command line or
environment cannot be read or understood. A build running as another user, and
one whose working directory has been deleted, are of this kind. A process that
has gone by then is not, nor is a build that has exited and not yet been reaped
by its parent: every one of its threads is dead, exiting or about to be killed.
One whose main thread has exited while others run is still uncertain. Compilers
the exited process started are inspected in their own right. In a process name,
bytes that are not valid UTF-8, which the kernel's 15-byte limit can produce,
are replaced with U+FFFD before the name is judged, so `rustc` followed by such
a byte is not taken for `rustc`.

A build caught in the middle of exiting can be unreadable for a moment. It is
looked at again after the rest of the process table, and for up to 30 ms more,
before it leaves the snapshot uncertain.

| Protection reason      | Meaning                                                                               |
| ---------------------- | ------------------------------------------------------------------------------------- |
| `active-build`         | A recognized build process may own the output, or process inspection is uncertain.    |
| `cargo-lock`           | A Cargo lock is held or cannot be safely probed.                                      |
| `unknown-activity`     | The newest modification time cannot be established.                                   |
| `revalidation-changed` | Activity changed after planning.                                                      |
| `recent-activity`      | Activity is at or newer than the selected cutoff.                                     |
| `evidence-lost`        | Cargo evidence disappeared, or the path became linked, unresolvable, or out of scope. |
| `usage-unavailable`    | Initial filesystem usage could not be measured.                                       |
| `mount-point`          | Something was mounted at or below the output after discovery.                         |
| `mount-unknown`        | The mount table could not be read or understood completely.                           |

The process inspection that plans a sweep reports itself in the
`active_build_inspection` event, whose outcome is `clean` or `uncertain`. When
builds were caught in the middle of exiting, that event also counts them
(`retried_processes`), the further looks made (`retry_rounds`) and how many no
look settled (`unsettled_processes`); any left unsettled make the outcome
`uncertain`. The inspections repeated before each deletion are counted instead:
the `deletion` event's `uncertain_inspections` field is the number that could
not be completed, each of which kept its target as `active-build`. A count of
zero means every target kept for that reason at this stage had a build that
owned it.

A sweep records each lock it takes in a small `.unit` file beside it, so that
an operator can tell which tree a lock is for. When that file cannot be
written, the sweep carries on, emits a `sidecar_publication` event with the
outcome `failed`, and warns with the unit's digest and the step that failed
(`create`, `write`, `sync` or `replace`).

A missing lock does not prove that output is idle. These checks reduce races;
they cannot prevent a build starting or a directory changing after the last
check. The tool does not guarantee safety against deliberately concurrent tree
mutation. Dry runs do not perform the final destructive-path checks.

## Read output and exit statuses

Standard output contains the cleanup summary, planned deletions, and verbose
target details. Standard error contains filesystem decisions, warnings, and
JSON events prefixed with `rust-cleanup-event` and a space. `--verbose`
controls target detail; it does not enable or disable the structured events. A
path or message that holds unprintable characters, bytes that are not UTF-8, or
characters the stream cannot encode is printed on one line with those shown as
backslash escapes, such as `\n` or `\xff`; a backslash is left as it is.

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
completed before an error are not rolled back. A stopped removal that a sweep
cannot finish is one such failure: it leaves the status unchanged, is reported
on standard error as `Error deleting <path>: <message>`, and is counted in the
`failed` field of the `deletion` event.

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

Cancellation cannot restore deleted output. A later dry run or timer activation
observes the host again rather than replaying the earlier plan. The timer under
`tests/fixtures/` remains an acceptance-test fixture; use the examples above
for installation.

## Stopped removals

A removal renames each top-level entry of a target into a holding directory
inside it, named `.rust-cleanup-removing-<random>`, and then deletes that.
Cargo therefore sees each entry whole or not at all, and a removal stopped by a
signal, a restart or an error leaves a target that the next `cargo build`
completes. No manual step is needed.

The next sweep deletes what is still held. It does so without regard to disk
pressure or age, because no build can use held content, even when the rest of
the target is in use again. It still looks only inside the configured scan
roots, with the usual exclusions, takes the target's exclusive lease (a target
in use by a leased build waits for a later sweep), and keeps anything with a
mount inside. Each one is reported as `Finished a stopped removal`; a dry run
reports `Would finish a stopped removal`. One that cannot be finished is
reported on standard error as `Error deleting <path>: <message>`, naming the
holding directory, and is tried again by the next sweep. Outside a dry run,
finished ones are counted in `rust_cleanup_deletion_holdings_total` and failed
ones in `rust_cleanup_deletion_failed_total`;
`rust_cleanup_deletion_deleted_total` rises only when the target goes too. A
dry run asks about the lease without taking it, and leaves out a leftover whose
target is leased or cannot be asked about. A holding directory given as a scan
root is left as it is, neither scanned nor finished, because its target lies
outside that root. A user-created directory is left alone even if its name
starts the same way, because a holding directory is recognized only by the
complete marker file inside it. If a directory with that prefix or its marker
cannot be read, the scan is incomplete: the sweep deletes nothing and reports
the failed discovery until the directory can be read.

A stop while the last directories are being removed can leave an empty target
directory. A stop while a holding directory is being made or removed can leave
it empty or with part of a marker. Nothing is moved into one until its marker,
the marker's name and the directory's own name are on disk, so a directory left
while being made holds nothing. Cargo ignores it, and no sweep deletes it for
its name; it goes with the target when the target is next removed. The marker
is removed only after the deletions beside it are on disk.

If an entry cannot be moved, empty or not, what was already held is deleted,
the entry and the rest stay, and the failure names it. If syncing the moves to
disk fails, the removal stops and fails, and held content stays for a later
sweep.

On a full disk or exhausted quota the holding directory may be impossible to
create. The cleaner then warns, naming the target, deletes what earlier stopped
removals still hold, and beyond that only what Cargo rebuilds: unit
fingerprints first, then incremental directories and, in the legacy layout,
`deps`. It tries to hold the target once more, and if there is still no room it
reports a failed removal, saying that space was freed but the target remains.
Build script output (`OUT_DIR`) is never deleted while Cargo can see it. The
cleaner never falls back to deleting a whole target in place.

A build that takes no lease and is already running can still be broken by a
removal.

[^deployment-role]: The role is maintained outside this repository and is not
                    publicly available. The examples record its unit shape: a
                    five-minute timer interval and reduced CPU and I/O priority.
[^systemd-unit]: [systemd unit specifiers](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html#Specifiers).
[^systemd-timer]: [systemd timer semantics](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html#OnActiveSec=).

## Publish metrics for monitoring

Every sweep already writes its bounded events to the journal. If the journal is
not enough for graphing or alerting, the cleaner can also publish the same
records as StatsD metrics to a host-local `statsd_exporter`, which Prometheus
scrapes. The export is opt-in and needs no new Python dependency.

### What is exported

Each record becomes three kinds of series, all derived from the record
vocabulary, so no new naming scheme is introduced:

- `rust_cleanup_<operation>_span_total` counts completed boundaries. It is split
  by `outcome`, `mode`, and `dry_run`.
- `rust_cleanup_<operation>_duration_seconds` is the span's measured duration,
  as a histogram.
- `rust_cleanup_<operation>_<field>_total` counts each bounded numeric field,
  such as `deleted`, `protected`, or `failed`.

Labels stay inside the fixed vocabulary. Target paths, mount points, the
per-run correlation token, and raw exception text are never exported; the
export has the same secrecy boundary as the journal records. An out-of-
vocabulary label is dropped rather than written.

The two group operations cover real combined runs only. Add
`rust_cleanup_artefact_inventory_groups_preserved_total` and
`rust_cleanup_artefact_deletion_groups_preserved_total` over the same interval
to include refusals before and after selection. A series can be absent when no
group reached execution. For example, to see confirmed member removals during
the last hour, including partial progress, use:

```promql
sum(increase(rust_cleanup_artefact_deletion_completed_member_paths_total[1h]))
```

One group may contain several names for the same file. Neither the member count
nor an estimated size tells you how much storage the filesystem freed.

### Answer "is reclamation keeping up with pressure?"

Several series answer that question together:

| Question                                         | Series                                                                                       |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| Is the cleaner being invoked on schedule?        | `rate(rust_cleanup_invocation_span_total[15m])`                                              |
| Is it completing real sweeps, not just starting? | `rate(rust_cleanup_sweep_span_total{dry_run="false",outcome=~"completed\|unresolved"}[15m])` |
| Did a sweep leave pressure unresolved?           | `increase(rust_cleanup_unresolved_pressure_span_total{outcome="unresolved"}[1h])`            |
| Is reclamation reaching its watermark?           | `increase(rust_cleanup_recovery_watermark_span_total{outcome="reached"}[1h])`                |
| Is space actually being freed?                   | `sum(increase(rust_cleanup_deletion_deleted_total[1h]))`                                     |
| Is output being preserved instead of reclaimed?  | `sum(increase(rust_cleanup_filesystem_decision_protected_total[1h]))`                        |
| Are deletions failing?                           | `increase(rust_cleanup_deletion_failed_total[1h])`                                           |

Use the two activity series together. An invocation can end in lock contention,
a configuration error, or a dry run without completing a real sweep, so
invocation activity alone can look healthy while nothing is being reclaimed.
The real-sweep series is filtered to `dry_run="false"` and the `completed` and
`unresolved` outcomes, so a dry run or a failed sweep is excluded. Alert
separately on invocation activity ceasing and on the filtered real-sweep series
ceasing to increase, both over an interval longer than the configured schedule.

Use `rust_cleanup_deletion_deleted_total` for space actually freed. Finishing a
stopped removal frees space too, and shows in
`rust_cleanup_deletion_holdings_total`. Both
`rust_cleanup_deletion_deleted_total` and
`rust_cleanup_deletion_holdings_total` are emitted only outside a dry run, by
reclamation and by the pass that finishes stopped removals. The
filesystem-decision `deleted` counter is not safe for that question: a dry run
puts its planned deletions in the same field, and the finish record does not
carry `dry_run`, so a reclamation query against it can report space as freed
when nothing was deleted. That ambiguity is recorded in
[ADR 003](adr-003-statsd-metrics-export.md#known-risks-and-limitations).

A run of unresolved-pressure results while the deletion counters stay near
zero, and the protected counters climb, is the signal that reclamation cannot
keep up: eligible space is being preserved, not reclaimed. Pair that with a
rising `rust_cleanup_deletion_failed_total` to tell a permission or I/O problem
from a policy problem.

Do not read the absence of the deletion, recovery-watermark, or
unresolved-pressure series as missing telemetry on its own. A healthy sweep
with no filesystem candidates completes without emitting them. Diagnose missing
telemetry from the scrape target's own health (`up`, or `statsd_exporter`'s
`/-/healthy` endpoint) and from the invocation and real-sweep activity series,
which a running cleaner emits on every invocation. Telemetry is missing when
those activity series stop and the scrape target is down; a quiet sweep is a
healthy sweep that had nothing to do.

### Enable the export

Install the exporter and its mapping, then enable the drop-in on the cleaner's
service:

```bash
install -Dm644 examples/statsd_exporter/mapping.yml "$HOME/.local/share/rust-cleanup/statsd_exporter/mapping.yml"
install -Dm755 "$(command -v statsd_exporter)" "$HOME/.local/bin/statsd_exporter"
install -Dm644 examples/systemd/rust-cleanup-statsd-exporter.service \
    "$HOME/.config/systemd/user/rust-cleanup-statsd-exporter.service"
install -Dm644 examples/systemd/rust-cleanup.service.d/10-metrics.conf \
    "$HOME/.config/systemd/user/rust-cleanup.service.d/10-metrics.conf"
systemctl --user daemon-reload
systemctl --user enable --now rust-cleanup-statsd-exporter.service
```

The drop-in sets `RUST_CLEANUP_STATSD_ENDPOINT=127.0.0.1:9125`, the address the
example exporter listens on. The exporter and its StatsD listener are bound to
the loopback interface, which restricts the listener to the local host and its
network namespace; another local account can still submit metrics unless
separate access control prevents it. The cleaner and the collector run as the
same account. Point Prometheus at `127.0.0.1:9102/metrics`, the example
exporter's scrape endpoint.

`RUST_CLEANUP_STATSD_ENDPOINT` accepts `host`, `host:port`, or a bracketed IPv6
address such as `[::1]:9125`. An unset, empty, or malformed value disables the
export: a typo costs metrics, never a cleanup, and the reason is written to the
journal. Remove the drop-in and reload to stop publishing.

The mapping is an example, not a fixed part of the contract. Add a rule for a
new operation or counter field to expose it under a named Prometheus series;
anything unmatched is still exposed under its escaped StatsD name.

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
defaults. A `--config` it cannot read or decide, an unresolvable workspace, or
an unavailable registry refuses the workload before it touches the tree.
`--print-units` shows the resolved units without running anything. It writes
each path's own bytes, one per line, so that a script gets the real path; a
name holding a newline cannot be told apart in that format. The launcher's
messages show such names with backslash escapes.

Once the leases are held, the launcher replaces itself with the workload. The
process a caller started is then the workload: a signal sent to it stops the
build, death by signal is reported as such, and the exit status, terminal, and
open descriptors are the ones the workload would have had if started directly,
except that a missing standard input, output, or error is `/dev/null`, so that
a lease lock never takes its number. An executable that cannot be found or run
is reported as 127 or 126.

The default waits for a cleaner's exclusive lease. `--no-wait` refuses instead.
Both behaviours are deliberate: a managed builder must not touch the tree until
a deletion it raced has finished.

The registry is `$XDG_STATE_HOME/rust-cleanup/leases`. There is no
per-invocation registry override: participants must share one user, `HOME`, and
`XDG_STATE_HOME`, and therefore one registry marker version. Do not run a
launcher and a cleaner with different environments and expect protection.

Some commands compile nothing: `cargo -V`, `--version`, `version`, `--list`,
`help`, `-h`, `--help`, `search`, `new`, `init` and `login`. Outside a
workspace, with no directory named by an option, the environment or
configuration, the launcher starts them with no lease and reports no refusal.
Inside a workspace they are leased as any other command. `install` and every
command not listed are unchanged.

### How options before the subcommand are read

Short options cluster as Cargo reads them: `v`, `q`, `V` and `h` take no value,
and the first `C` or `Z` takes the rest of the word, or the next word if none
is left. `V` and `h` count inside a cluster too, so `cargo -vV` compiles
nothing, but not as part of the value of `-C` or `-Z`. `-C` counts only before
the subcommand, where Cargo accepts it. Any other short letter there is
refused, since the launcher could not tell which word is the subcommand, nor
whether it names an alias.

### How `--config` is read

The launcher reads Cargo's `--config` as Cargo does. A value that names an
existing path, relative to the directory Cargo runs in (after `-C`), is a
configuration file; anything else is a TOML `KEY=VALUE`. A later value
overrides an earlier one. A relative directory in a `KEY=VALUE` resolves
against the directory Cargo runs in, and one in a file against the file's
parent's parent, as for a file in `.cargo`.

For both directories the order is: `--target-dir` or `--build-dir`, then
`CARGO_TARGET_DIR` (target directory only), then `--config`, then
`CARGO_BUILD_TARGET_DIR` or `CARGO_BUILD_BUILD_DIR`, then the configuration
files, then the workspace. A `--config` that sets neither `build.target-dir` nor
`build.build-dir` changes nothing. One that does adds the named directory to
the leases; those that would be held without it are still held.

The launcher refuses, and says why, when a value is neither a regular file nor
valid TOML, the host fails while looking for the file, a file cannot be read,
either uses `include`, a setting has the wrong type, an `[alias]` table defines
the subcommand being run, or an `[env]` table sets `CARGO_TARGET_DIR`,
`CARGO_BUILD_TARGET_DIR`, `CARGO_BUILD_BUILD_DIR` or `CARGO_HOME`. The files
are read again before the workload starts.

This applies to every `--config`, including one after an external subcommand,
because a tool such as `cargo llvm-cov` hands it on to Cargo. Another program's
own file, such as the policy in `cargo deny --config deny.toml check`, names no
directory and changes nothing; one that cannot be read is refused like any
other.

One limit is known: an `[env]` table in a configuration file under `.cargo` or
`$CARGO_HOME` is not inspected. A directory variable set there moves only what
Cargo's own subprocesses write, such as a nested build from a build script.

### Tell a refusal from the workload's status

A refusal exits 2, and a workload can exit 2 as well: `cargo run` returns the
program's status, and many programs report 2 for a usage error. The launcher
also exits 126 or 127 for an executable it cannot run or find. A wrapper that
only reads the status therefore cannot say whether the workload ever started.

`--refusal-fd FD` removes the guesswork. The value is a writable descriptor
above the standard streams, typically the write end of a pipe the caller
opened. It must not name the same file as a lease descriptor in
`RUST_CLEANUP_LEASE_FDS`; a value that does, including a duplicate made with
`dup`, is refused before any marker is written because writing there would
corrupt a registry lock file. If, and only if, the launcher refuses, it writes
one bounded line naming the refusal class to that descriptor:

```text
refusal=unresolved
```

The five classes are:

| Class                  | Meaning                                                                                                                                                                                                                              |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `unresolved`           | Cargo's output directories could not be resolved before any lease was taken: an undecidable `--config`, a Cargo alias, an unsupported wrapper, an unresolvable workspace, or no workload command. `--print-units` reports these too. |
| `registry-unavailable` | The lease registry is unavailable, unsupported, or written by an incompatible version.                                                                                                                                               |
| `busy`                 | Another holder owns a managed tree and `--no-wait` was given.                                                                                                                                                                        |
| `environment-changed`  | The working directory or Cargo's output directories changed while the launcher waited for the lease.                                                                                                                                 |
| `descriptor-handoff`   | A held lease could not be made inheritable for the workload.                                                                                                                                                                         |

The workload never inherits the descriptor, so a workload status, including 2,
writes nothing; a wrapper therefore separates the two cases exactly:

```bash
marker=$(mktemp)
rust-cleanup-lease --refusal-fd 9 -- cargo run -- --bad-option 9>"$marker"
status=$?
if [ -s "$marker" ]; then
  read -r line <"$marker"
  echo "the launcher refused before the workload ran: $line"
fi
rm -f "$marker"
exit "$status"
```

The marker is a diagnostic, not a precondition. The launcher releases its
leases before it reports any refusal, so a pipe the caller never reads cannot
hold a lease open, and it waits at most about two seconds for the descriptor:
one for readiness and one for the write. An empty marker means only that no
refusal was recorded. It can still mean the workload never started: when the
executable cannot be found or run, the launcher exits 127 or 126 without
writing a marker, and it exits 2 without a marker when the marker could not be
written. A wrapper that must be certain combines the marker with the status and
treats 126, 127, or a reported marker-write error as cases to handle separately.

A command-line usage error, such as an unrecognized option or a `--refusal-fd`
value that is not a writable descriptor above the standard streams, also exits
2 and writes no marker. A descriptor number beyond what the operating system
can represent is rejected the same way, rather than raising a traceback. That
value comes from the caller itself, so validate it before starting the
launcher; the parser reports the bad argument on standard error. A caller that
does not pass `--refusal-fd` sees the earlier behaviour unchanged, and
`--print-units` remains a valid pre-check for the `unresolved` class.

### Run a build even when a lease cannot be taken

The launcher refuses by default, so that no managed build writes a tree the
cleaner cannot see is in use. A wrapper that stands in front of every build may
prefer the build to run:

```bash
rust-cleanup-lease --unleased-on-refusal "$HOME/.local/state/unleased.log" -- cargo build
```

On a refusal the launcher appends one line to that file, prints the reason and
`starting the workload without a lease (<class>)` on standard error, and execs
the workload:

```text
2026-12-22T10:15:00Z kind=refused pid=4211 class=registry-unavailable detail=the build-tree lease registry ...
```

The reason is cut to 200 printable ASCII characters. The line holds no command
line, but a reason can quote a configured path or alias name. The launcher
creates the file and its directory, and does not rotate it. If it cannot write
the line in full, it says so and runs the workload anyway.

With standard error closed or unwritable, the launcher's messages are dropped,
and are never sent to standard output. An unleased start still builds, and a
refusal still exits 2.

A held tree is not a reason to run unleased. The launcher still waits for a
cleaner, including one whose registry it cannot otherwise use, and with
`--no-wait` a held tree is still refused with status 2. It goes ahead without a
lock only when no cleaner could be holding that lock, and names each lock it
skips on standard error.

So a build can still be stopped, with status 2 and the reason, when the
launcher cannot tell whether a cleaner holds a tree:

- it has no file descriptors or lock records left (`EMFILE`, `ENFILE`,
  `ENOLCK`), meets an I/O error, or meets any other error it cannot explain;
- `flock` fails for any reason but contention, including `ENOSYS` and
  `EOPNOTSUPP`, which a seccomp filter can report while a cleaner outside it
  holds the lock;
- it cannot pass the locks it holds on to the workload;
- the output settings keep changing while it locks them.

Where the registry's filesystem has no `flock` at all, leased and unleased
starts are both refused. Put the registry, under `$XDG_STATE_HOME`, on a
filesystem that supports it.

With an undecidable `--config`, an alias or an unsupported wrapper, the
launcher locks the directories named by the environment, configuration files,
the workspace, `--target-dir` and `--build-dir`. **A directory that only such a
`--config` or an alias redirects is not covered.** An unleased build is
protected only by the cleaner's process and activity checks, except for the
trees whose locks the launcher holds. An empty command line is refused.

The option cannot be combined with `--refusal-fd`, and has no effect with
`--print-units`.

### Lifetime and supervisors

The launcher leases the target and build directories together with every
ancestor, so a marker that appears later cannot move the tree outside the
protected set. The workload inherits the lease descriptors, so the lease
survives an admission wait, compilation, and any supervised tool that still
reads the artefacts. A normal exit releases the lease when the last process
holding a descriptor exits. Killing the workload does not release it while a
process it started still runs, and killing every holder releases it
immediately; no PID, timestamp, or heartbeat is consulted.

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
with decision `target-unresolved` and mode `unknown`. Targets that discovery
keeps because of a mount are recorded with `mount-point` or `mount-unknown` and
mode `unknown`, even when the scan is incomplete and the sweep stops.
Candidates that a real run never attempted because the recovery watermark
stopped the pass are recorded with decision `recovery-watermark`; candidates
left after usage became unreadable use `usage-unavailable`. A dry run records
every eligible candidate as `would-delete`, and a completed real run records
each removal as `deleted`:

```json
{"decision": "lease-held", "mode": "pressure", "path": "/work/crate/target", "sweep": "run_abc123", "version": 1}
```

Each file is size-capped and only the newest files are retained; a sweep that
reaches the cap writes one truncation marker and omits its later decisions. A
repeated sweep token never reuses a file; a numeric suffix keeps each sweep's
byte cap independent. Receipts never contain command lines, environment values,
or exception text. Exported telemetry keeps path-free counters, including
`protected_lease_held`, `protected_lease_unknown`, and
`protected_path_replaced`, and `protected_lease_custody_pending`.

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
`CleanupRun`, `CleanupOutcome`, `advisory_lock`, `delete_directory`, and
`CUTOFF_SECONDS`. `cleanup_scan_roots` does not acquire the command's
invocation lock; pass a path to `advisory_lock` when overlap matters.

Unpacking a result still gives the scanned and deleted whole-target counts. Read
`outcome.artefact_report` for separate group totals after an enabled
selection. A missing report means no selection finished. For example, a failed
group that lost two files contributes two completed member paths and zero
completed groups. `preserved` includes groups refused during planning and later
attempts. Skipped entries and unexamined targets are separate. All modes now
participate, so `outside_mode` remains zero. Dry runs still expose the preview
in `outcome.artefacts`.

`CleanupRun` takes the sweep's deletion ports: `delete_directory` removes a
target, and `delete_leftover(holding, *, take_target)` finishes a
[stopped removal](#stopped-removals), returning whether the target was removed
too. If a caller sets `delete_directory` and not `delete_leftover`, stopped
removals are left alone.

Discovery is a query in its own right, and it is reached through
`rust_cleanup.discovery.scan_target_dirs`. That function always returns a
`DiscoveryScan`, whose `targets` are the discovered build-output directories,
`omissions` are the candidates it deliberately declined, and `failures` counts
the scan's own traversal and candidate inspections that could not be completed.
Read `scan.complete`, or its equivalent `scan.failures == 0`, before treating
the target list as the scan's complete result. Deliberately skipped directories
and directories below an accepted target are not walked. `base_accepted` holds
the targets the base rule accepted on its own evidence; the others were
admitted by the fallback. Optional fallback evidence that cannot be inspected
declines that candidate with a `fallback-unreadable` omission instead, which
does not make the scan incomplete; inspect `scan.omissions` for that reason if
it matters. A caller that needs the count itself can read `scan.failures`.
There is no function that returns a bare target list, because such a list
cannot show whether the scan behind it succeeded. The sweep applies the same
rule: an incomplete scan makes it refuse to delete anything and exit with
status 1.

### Migrating from find_target_dirs

The former `find_target_dirs` helper is removed, and it is not available from
`rust_cleanup`, `rust_cleanup.cleanup`, or `rust_cleanup.discovery`. A
`from ... import find_target_dirs` now raises `ImportError` and an attribute
lookup raises `AttributeError`, rather than returning a list that looks
complete. Replace each call with `scan_target_dirs` and read the field the
caller needs:

```python
from rust_cleanup.discovery import scan_target_dirs

scan = scan_target_dirs(root_path)
if not scan.complete:
    raise RuntimeError(f"discovery failed in {scan.failures} place(s)")
targets = list(scan.targets)
```

That break is deliberate. The old signature could not report an incomplete
scan, so a caller that only wanted a list had no way to notice one. Code that
genuinely wants the paths and does not delete can still use `scan.targets`
after checking `scan.complete`. The
[migration guide](v0-1-0-migration-guide.md#discovery-query-failure-reporting)
records the removal for the unreleased `0.1.0` release.

`rust_cleanup.cleanup` is a compatibility facade for the names in its own
`__all__`; it does not keep every former name. `build_parser` was removed from
both `rust_cleanup.cli` and `rust_cleanup.cleanup`, and nothing replaces it:
Cyclopts parses the command line inside the package, so there is no parser
object to return. The facade omits `CUTOFF_SECONDS`: import that constant from
`rust_cleanup` or `rust_cleanup.config`, where it is the normal-mode cutoff, in
seconds. The tool no longer has a fixed staleness window, so `is_stale` and
`handle_stale_target` do not exist. Each sweep selects a retention mode for
every filesystem, and `rust_cleanup.pressure.mode_cutoff` derives that mode's
inactivity cutoff.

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
| Deletion failure                           | Inspect the reported target and error; see [stopped removals](#stopped-removals).                                      |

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
| `--artefacts`                      | Enable the artefact strategy, previewed by `--dry-run`.                                                                          |
| `--no-artefacts`                   | Disable the artefact strategy and its preview.                                                                                   |
| `--artefact-stale-after DURATION`  | Override the artefact age in whole days, previewed by `--dry-run`.                                                               |

Run `rust-cleanup --help` to check the exact surface of the installed version.

The command line follows these rules:

- Short flags can be bundled (`-nv`).
- A value-taking option accepts `--name value` or `--name=value`.
- `--` ends the options, so a path after it may start with a dash.
- A repeated scalar option, such as `--config` or `--normal-stale-after`, keeps
  its last value. Repeated `--trust-output` keeps every path.
- Paths are taken literally, so a directory named like a JSON list, such as
  `["other"]`, is scanned as written. A lone `-` is a path too.
- Options must be spelled in full: `--dry` is not an abbreviation of
  `--dry-run`.
- `--dry-run` and `--verbose` take no separate value, so in `--verbose false`
  the word `false` is a path. Write `--dry-run=false` or `--verbose=false` for
  an explicit boolean.
- There are no `--no-dry-run` or `--no-verbose` forms, and no `--version`.
- Paths may appear before, between or after options.

A usage error prints `rust-cleanup: error: ...` on standard error and exits 2.
`--help` prints on standard output and exits 0.

The managed launcher has its own reference:

```text
rust-cleanup-lease [OPTIONS] -- COMMAND [ARG ...]
```

| Option               | Purpose                                                                                         |
| -------------------- | ----------------------------------------------------------------------------------------------- |
| `--help`, `-h`       | Display the installed launcher's help.                                                          |
| `--lease-handoff v1` | Require the trusted direct adapter custody protocol before writers start.                       |
| `--no-wait`          | Refuse when the cleaner holds an exclusive lease instead of waiting.                            |
| `--print-units`      | Print the resolved lease units and exit without running the command.                            |
| `--refusal-fd FD`    | Write one bounded `refusal=<class>` line to this writable descriptor when the launcher refuses. |

The launcher exits 0 for success, the workload's status when it ran, 2 for a
refusal before the workload started, and the shell's 126 or 127 statuses for an
executable that cannot be run or found. A workload status can be 2 as well, so
use [`--refusal-fd`](#tell-a-refusal-from-the-workloads-status) when a wrapper
must tell the two apart.

For a real run with `--artefacts`, the command prints a separate summary after
the whole-target results. For example, if one removal stops after unlinking a
file, the next group in the same profile may be preserved.

```plaintext
Artefact groups: 2 planned, 0 completed, 1 failed, 1 preserved.
  Member paths removed: 1 in 1 retained target(s)
```

The command explains planning and execution refusals separately. Check standard
error for removal warnings even when the command exits successfully. Use
`--verbose` to see each group's fingerprint or unit directory and the names
actually removed. Missing usage or access-time evidence can leave work undone.
Check the named mounts before relying on their group counts.

If interrupted, the command tries to warn about the outcomes recorded on that
filesystem after releasing the guards. The totals can omit work in flight. An
abrupt kill may leave no warning. Inspect the tree and run a normal Cargo build
before relying on any affected outputs.

A pending custody link preserves every retained group in its reclaim unit. The
reason is `lease-custody-pending`. A fence observed at planning still protects
those groups if it clears later in that invocation. A refusal at exclusive
acquisition preserves the planned batch before any profile guard is taken.
Retry with a fresh invocation after verified release.

## Trial supervised leases

The experimental `rust-cleanup-lease --lease-handoff v1 -- ADAPTER ...`
requires a directly invoked adapter and supervisor verified together against
[the conditional agreement](adr-002-process-lifetime-build-tree-leases.md#addendum-2026-12-27-supervised-lease-custody).

### Pre-fork refusal categories

Before a custodian starts, a refusal reports a bounded category. Fix an
`invalid-offer` by correcting the inherited lease descriptors. A
`descriptor-collision` means a control or lock descriptor uses a reserved
number; arrange non-colliding descriptors. For `descriptor-setup-failed`, check
whether the adapter descriptor can be made inheritable. For `socketpair-failed`
or `fork-failed`, inspect process and descriptor resource limits. The
compatibility category `unavailable` covers older or otherwise unclassified
startup failures. The message includes no paths or descriptor numbers. Use only
in isolated tests with a verified pin, a known output tree and contained
uncached work. Never pass this option to Cargo, a legacy adapter, a shell or a
shared cache. The launcher cannot identify an incompatible executable.
Unsupported nesting and unleased fallback are refused.

Upgrade cleaners first so all participants respect pending links. Install the
matching supervisor and adapter before enabling the option. To roll back, stop
new launches, drain every writer and verify no pending links remain before
restoring legacy cleaners. A crash can strand a `.pending` link. Keep cleanup
blocked even if the kernel lock is released. Wait until an operator verifies
all associated scopes and writers have ended. Remove only the reviewed pending
link, never its lock. Legacy process-lifetime leases remain the default for
participating processes.

An unrecognized scope population record keeps custody and pending links in
place until the original scope reports verified emptiness. The custodian
attempts one `scope-unknown` diagnostic per wait. Diagnostic transport failure
leaves custody intact. An `OSError` from a lifecycle diagnostic also cannot
prevent removal of that invocation's fences after the original scope is
verified empty. Scope uncertainty and persistence failures still preserve the
remaining links for inspection.

A `lease-custody-pending` protection reason means that persistent custody links
prevent reclamation. It can describe an active custodian or a link left after
custodian loss. Inspect the private lease registry for `.pending` links. Match
each link's inode to its `.lock` entry. Verify that every writer has exited and
that no custodian still owns that invocation before removing only the reviewed
pending links. Never remove the lock files or registry marker.

If a selected directory or one of its parents becomes a symbolic link to
another location during discovery, a detected change makes the sweep
incomplete. Restore the selected directory and run a fresh preview. Stable
aliases are still resolved when the command selects roots.
