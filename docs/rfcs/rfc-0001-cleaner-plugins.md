# RFC 0001: Cleaner plugins

## Preamble

- **RFC number:** 0001
- **Status:** Proposed
- **Created:** 2026-12-26

## Summary

Let an installed Python package teach `rust-cleanup` about one more kind of
disposable data. The package registers a *cleaner* under the
`rust_cleanup.cleaners` entry-point group. An installed cleaner does nothing
until the configuration names it.

A cleaner knows its data: what is expired, what is in use, and how to remove it.
`rust-cleanup` keeps what it already does well: the scan roots, the single
walk, filesystem pressure, the invocation lock, preview, reporting, and the
exit status. Built-in Cargo cleanup runs first, and once deletion has begun no
cleaner can stop or change it.

The first cleaner is `git-scratch`, which belongs to
[git-donkey](https://github.com/leynos/git-donkey) and has its own RFC there.
This RFC contains nothing specific to it.

## Problem

`rust-cleanup` finds and removes Cargo build output. The disks it looks after
also fill with other regenerable data that has its own rules, such as expired
task directories. Each kind raises the same questions of schedule, scan roots,
pressure, preview and reporting, and a different question of what may be
deleted.

Two ways of covering another kind exist today, and both are poor:

- Teach the core about it. Every format would then become a dependency and a
  release of a tool whose safety argument is about Cargo.
- Run a second timer. Two cleaners then measure the same disk, hold different
  locks, and report in different places.

## Current state

- One invocation takes one lock, walks all roots once, groups what it finds by
  filesystem, and deletes the oldest first. Normal mode applies retention;
  pressure and critical modes stop at a recovery watermark. See
  [design §3](../design-doc.md#3-architecture-and-sweep-flow) and
  [§5](../design-doc.md#5-pressure-policy-and-persisted-state).
- The policy asks injected ports about the filesystem, so the seams exist, but
  the candidate, the checks and the removal all assume a Cargo target.
- An incomplete walk abandons the sweep. Invalid configuration exits 2 before
  anything is deleted.
- Cyclopts is the only direct runtime dependency.

[Stilyagi](https://github.com/leynos/stilyagi) has settled the same questions
for rule packs in its RFC 0002 §§13–14 and RFC 0003 §14. This proposal follows
its approach and differs where deletion or unattended running calls for it.
Stilyagi has specified its loader but not built it yet, so this borrows a
design rather than proven code.

| Question         | Stilyagi                                | This proposal                                  |
| ---------------- | --------------------------------------- | ---------------------------------------------- |
| Discovery        | Standard entry points                   | The same                                       |
| Activation       | Only packs that are named               | The same                                       |
| Trust            | Trusted code, no claim of a sandbox     | The same                                       |
| Duplicate names  | Rejected at startup                     | The same                                       |
| Options          | A table for each pack, validated early  | The same; an error exits 2 before any deletion |
| A broken package | Fails startup                           | Cargo cleanup still runs, then the run fails   |
| Entry-point form | Instance, factory, or sequence of rules | One form: a declaration                        |
| Built-in feature | A pack that can be turned off           | Not a plugin                                   |

*Table 1: What is taken from Stilyagi, and what differs.*

## Goals and non-goals

- Goals:
  - One schedule, lock, walk, preview and report for every kind of data.
  - Cargo cleanup that behaves the same with and without cleaners.
  - A contract small enough for another repository to implement and test
    without copying `rust-cleanup` code.
  - No new runtime dependency.
- Non-goals:
  - Sandboxing. A cleaner is trusted code that runs as the user.
  - Installing, updating or downloading cleaners.
  - Turning Cargo cleanup into a plugin.
  - Letting a cleaner shorten its retention because the disk is full.
  - Plugins of other kinds, such as reporters or usage meters.

## Proposed design

### 1. Discovery and activation

A package declares an entry point. Its name is the cleaner's name:

```toml
[project.entry-points."rust_cleanup.cleaners"]
git-scratch = "git_donkey.rust_cleanup_plugin:CLEANER"
```

Names match `[a-z0-9]+(-[a-z0-9]+)*`, up to 32 characters. `cargo` is reserved
for the built-in cleanup in reports. The user turns a cleaner on in the
configuration, and its own table holds its options:

```toml
[plugins]
enabled = ["git-scratch"]

[plugin.git-scratch]
delete = ["cache"]
```

- A cleaner that is installed but not named is not imported.
- `--plugin NAME`, which may be repeated, replaces the configured list for one
  run. `--no-plugins` runs only Cargo cleanup.
- `--list-plugins` prints each installed name, its package and version, and
  whether it is enabled. It reads package metadata and imports no cleaner.
- An options table for a cleaner that is not enabled is reported and otherwise
  ignored, because only the cleaner can validate it.

A cleaner must be installed in the same environment as `rust-cleanup`:

```bash
uv tool install rust-cleanup --with git-donkey
```

### 2. The contract

`rust_cleanup.plugin_api` is the only module a cleaner may import from
`rust-cleanup`. It imports nothing else from the package, so its import cost
and its promises stay visible.

```python
@dataclasses.dataclass(frozen=True, slots=True)
class CleanerPlugin:
    api_version: int
    claims: tuple[str, ...]
    reasons: frozenset[str]
    configure: Callable[[Mapping[str, object]], Cleaner]


class Cleaner(Protocol):
    def discover(self, sweep: SweepView) -> Findings: ...
    def remove(self, candidate: Candidate) -> Removal: ...


@dataclasses.dataclass(frozen=True, slots=True)
class SweepView:
    claimed: tuple[Path, ...]
    now: datetime.datetime


@dataclasses.dataclass(frozen=True, slots=True)
class Candidate:
    path: Path
    due_since: datetime.datetime
    estimated_bytes: int | None = None


@dataclasses.dataclass(frozen=True, slots=True)
class Kept:
    path: Path
    reason: str


@dataclasses.dataclass(frozen=True, slots=True)
class Findings:
    candidates: tuple[Candidate, ...]
    kept: tuple[Kept, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class Removal:
    outcome: Literal["removed", "kept", "failed"]
    reason: str | None = None
    bytes_removed: int | None = None
```

- `claims` are file-name patterns for directories, such as `*.scratch`. The
  core's walk collects the matches, so a cleaner never walks the roots itself.
- `reasons` is the fixed vocabulary the cleaner may give for keeping something.
  Telemetry stays bounded because no other word is accepted.
- `configure` receives the cleaner's options table and raises
  `PluginConfigError` with the offending key. It reads no user data.
- `discover` only reads. It runs in previews too.
- `remove` handles one candidate. It must take whatever lock protects the data,
  judge the candidate again under that lock, and then remove it or say why not.
- `due_since` orders the work: the longest overdue first.

A cleaner is not told the pressure mode, so it cannot become less careful as
the disk fills. The core decides only how far down the list to go.

### 3. Who is responsible for what

| Concern                                            | Core | Cleaner           |
| -------------------------------------------------- | ---- | ----------------- |
| Scan roots, the walk, exclusions, incomplete scans | Yes  |                   |
| What a claimed directory contains                  |      | Yes               |
| Whether an item is due                             |      | Yes               |
| Path is inside its claim, not a link, unreplaced   | Yes  | May repeat        |
| Nothing mounted at or below the item               | Yes  | May repeat        |
| Nobody is using the item                           |      | Yes, under a lock |
| Filesystem, mode, order, when to stop              | Yes  |                   |
| The deletion itself, and finishing one that broke  |      | Yes               |
| Preview, reports, receipts, telemetry, exit status | Yes  |                   |

*Table 2: Division of responsibility.*

The cleaner deletes because only it knows its locks and how to make an
interruption recoverable. The core cannot verify that work beforehand, only
that the path is gone afterwards.

### 4. Order of a sweep

```mermaid
flowchart TD
    Config[Read configuration] --> Load[Load named cleaners and check options]
    Load --> Lock[Take the invocation lock]
    Lock --> Walk[Walk the roots once: Cargo targets and claims]
    Walk --> Complete{Walk complete?}
    Complete -->|No| Abandon[Exit 1, delete nothing]
    Complete -->|Yes| Cargo[Plan and run Cargo cleanup]
    Cargo --> Next[Next cleaner: discover, then check each candidate]
    Next --> Dry{Preview?}
    Dry -->|Yes| Show[Report what would go]
    Dry -->|No| Remove[Ask the cleaner to remove each, until recovered]
    Show --> Report[Report, save state, choose the exit status]
    Remove --> Report
```

*Figure 1: Cargo cleanup finishes before any cleaner looks at its data.
Cleaners then run one at a time, in configured order.*

- A match inside another match of the same pattern is not collected. The walk
  still continues into claimed directories, so Cargo output inside them is
  cleaned as it is today. Links are never collected.
- A cleaner sees only directories that match its own claims. Two enabled
  cleaners whose claims match the same directory are both refused that
  directory, with a warning that names them.
- A scan root may be claimed, but a scan root is never itself a candidate.

Before each `remove`, the core checks the candidate in this order, and the
first failure is the reason it is kept:

1. The path is absolute, canonical, and strictly inside a directory claimed by
   this cleaner.
2. It is a real directory or file, and has the device and inode recorded when
   `discover` returned.
3. It neither contains nor lies inside a Cargo target that this sweep found and
   did not delete, nor another cleaner's candidate.
4. Nothing is mounted at or below it, by the
   [existing mount check](../design-doc.md#6-deletion-ordering-and-protection).

Check 3 is what keeps a build safe. A Cargo target that is leased, active,
recent or uncertain also protects the directory around it. Such a directory
waits until its target has gone, which can be earlier in the same sweep.

### 5. Pressure

Candidates are grouped by filesystem as targets are. In normal mode every due
candidate is offered. In pressure and critical modes the core measures usage
again after each removal and stops at the same watermark. If Cargo cleanup has
already recovered the filesystem, cleaners delete nothing there in that sweep.
Whether pressure is unresolved is decided after the last cleaner.

Candidates on a filesystem whose usage cannot be measured are kept.

### 6. Failure

A cleaner is less important than the cleanup it extends. A host whose disk is
filling must not lose Cargo cleanup because an unrelated package broke in an
upgrade.

| Failure                                                  | Cargo cleanup | That cleaner         | Exit |
| -------------------------------------------------------- | ------------- | -------------------- | ---- |
| Malformed `[plugins]` table, or options rejected         | Does not run  | Does not run         | 2    |
| Named but not installed, or installed twice              | Runs          | Does not run         | 1    |
| Import fails, or the declaration or API version is wrong | Runs          | Does not run         | 1    |
| `discover` raises, or returns something invalid          | Has run       | Deletes nothing      | 1    |
| `remove` raises, or reports `failed`                     | Has run       | Goes on to the next  | 1    |
| `remove` reports `removed` and the path is still there   | Has run       | Stops for this sweep | 1    |
| `remove` reports `kept` with a declared reason           | Has run       | Goes on to the next  | 0    |

*Table 3: Failure behaviour. "Exit" assumes nothing else went wrong.*

Exit 1 takes precedence over exit 3, and the unresolved-pressure line is still
printed. The core catches `Exception` and lets an interrupt through.

A cleaner that hangs cannot be stopped from inside the process. It runs last,
so that sweep's Cargo cleanup is already complete, but it holds the invocation
lock and later sweeps will do nothing. The deployment guide will therefore ask
for `TimeoutStartSec=` on the service when any cleaner is enabled.

### 7. Preview and reports

`--dry-run` calls `configure` and `discover` and never `remove`. Its report
says "due" rather than "would delete" for a cleaner, because the cleaner's
checks under its lock have not run.

- Human output adds one summary line for each cleaner: due, removed, kept,
  failed, and bytes where they are known. `--verbose` lists the paths.
- Telemetry gains the operation `cleaner` and one bounded field with the
  cleaner's name. Paths, options and exception text stay out of it, as
  [design §7.3](../design-doc.md#73-reporting-and-telemetry) requires.
- Receipts gain the cleaner's name.
- `CleanupOutcome` gains `cleaners`, a tuple of results. Its existing counters
  continue to mean Cargo targets.

The library function `cleanup_scan_roots` loads no plugins. Its caller passes
cleaners in `CleanupRun`, so tests need no installed package.

### 8. Versioning

`api_version` is a whole number, starting at 1. A `rust-cleanup` release states
which versions it accepts. Adding an optional field keeps the number; anything
that could change what gets deleted raises it, and the previous version is then
accepted for at least one more minor release.

The API is provisional until the first external cleaner has been released
against it. Until then it may change without that grace period.

### 9. Testing a cleaner

`rust_cleanup.plugin_testing` gives cleaner authors one function that checks
their declaration against a directory they build:

- `discover` changes nothing: names, contents and modification times.
- Every candidate lies inside a claim and every reason is declared.
- `remove` leaves everything outside the candidate alone.
- A candidate changed between `discover` and `remove` is judged again.

It is ordinary code without a pytest dependency. `rust-cleanup`'s own CI
installs a small sample package from its test tree and runs the installed
command against it, so real entry-point discovery is exercised.

## Requirements

### Functional requirements

- With no cleaner enabled, output, exit status, state and deletions are
  identical to today's.
- With any set of cleaners enabled, including broken ones, Cargo cleanup
  deletes the same targets in the same order, unless the configuration is
  invalid.
- No cleaner is imported unless it is named.
- A preview calls no `remove`.

### Safety requirements

- No candidate outside its cleaner's claims reaches `remove`.
- No candidate that overlaps a surviving Cargo target reaches `remove`.
- An incomplete walk deletes nothing, for any cleaner.
- The first two hold for generated trees and overlapping claims, shown by
  property tests and by planted faults that those tests catch.

### Technical requirements

- `plugin_api` and `plugin_testing` import only the standard library.
- One walk per sweep, whatever the number of cleaners.
- A cleaner's errors name the cleaner and its package, and never appear as
  Cargo cleanup failures.

## Compatibility and migration

Existing configuration files stay valid. The two new top-level tables are
rejected by older releases as unknown keys, so a rollback must also remove them.

The change touches the sweep, the command line and the configuration, all of
which the [combined-cleanup work](../roadmap.md) is changing now. It should
start after roadmap phase 4, as these steps:

1. The contract module, loading, `--list-plugins`, and the failure table, with
   a sample package that finds nothing.
2. Claims in the walk, checks, and preview.
3. Removal, pressure, receipts and telemetry.
4. The testing module, the author's guide, and the `git-scratch` cleaner run
   as the first real one. The API stops being provisional after this step.

Each step can ship. Before step 3 no cleaner can delete anything.

## Alternatives considered

### Option A: Run cleaners as separate programs

The core would start a named executable and exchange JSON with it. A crash, a
hang or a memory leak would then be contained, and cleaners could use other
languages. It costs a wire format, process supervision and a second failure
vocabulary, and it still does not limit what the program may delete.

The contract keeps the door open: everything that crosses it is a path, a time,
a number or a word from a fixed list. A later release could run the same
cleaners in a child process if hangs prove to be a real problem.

### Option B: Let the core delete what a cleaner proposes

Cleaners would be simpler and the core could promise more. But the core would
be deleting without the data's own lock, in an order that means nothing for
that data. For task directories with a manifest and a lock, that is less safe
than the owning tool.

### Option C: Describe other data in configuration

Patterns and ages in TOML would cover simple caches without code. They cannot
express ownership, a manifest, a lock or "in use", and an age rule over an
arbitrary folder is the kind of deletion this tool avoids.

### Option D: Make Cargo cleanup a plugin too

One mechanism would be tidy. Cargo cleanup needs leases, artefact groups,
provenance and its own order of checks. The contract would have to carry all of
it, or Cargo cleanup would have to lose some of it.

| Topic                       | Proposal       | A: programs | B: core deletes | C: configuration |
| --------------------------- | -------------- | ----------- | --------------- | ---------------- |
| Uses the data's own lock    | Yes            | Yes         | No              | No               |
| A hang is contained         | Between sweeps | Yes         | Mostly          | Yes              |
| Work for a cleaner's author | Small          | Larger      | Smallest        | None             |
| Work for the core           | Moderate       | Large       | Moderate        | Moderate         |
| Follows Stilyagi            | Yes            | No          | Partly          | No               |

*Table 4: Comparison of options.*

## Open questions

- Should a missing or broken cleaner exit 1 after Cargo cleanup, as proposed,
  or stop the run as Stilyagi would? The proposal prefers a cleaned disk and a
  failed unit to a full disk and a failed unit.
- Should pressure stop cleaners at the watermark? The alternative is to offer
  every due item always, since an expired item is due whatever the disk shows.
  The proposal keeps one rule for all data.
- Is one invocation lock enough when a cleaner's removal is slow? If the first
  cleaner shows it is not, a time budget between candidates is the next step.

## Recommendation

Adopt entry-point cleaners, named explicitly, that run after Cargo cleanup.
Build it once the combined-cleanup work has landed, and let the `git-scratch`
cleaner prove the contract before it is called stable.
