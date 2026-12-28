# 2.1.2 Extract fingerprint groups and age evidence

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: all four milestones complete; publication pending

Branch: `roadmap-2-1-2`, made from `255c763` (the head of the 2.1.1 layer). The
branch has since been replayed above the final 2.2.1 (`39eed7b`), which is the
replay boundary of its first layer: `git rebase --onto <new-base> 39eed7b`.

On 2026-12-27 the stack was replayed onto main. The boundary of each layer is
now the head of the layer below it (`roadmap-2-2-1` for the first), and commit
names in this plan are those of before that replay.

Roadmap item: `2.1.2` in `docs/roadmap.md`.

Each milestone is one or more commits on a single line of history, in order.

## Purpose / big picture

`rust-cleanup` deletes whole Cargo build directories ("targets") that have not
been written for long enough. A busy target is never old enough, although most
of what it holds may not have been used for days. The combined-cleanup feature
will also remove old *groups*: the files Cargo wrote for one compiled item (a
*unit*), found through that unit's *fingerprint* directory, which Cargo reads
on every build that reuses the unit. When a group was last used is judged from
file access times (`atime`), which some mounts do not record.

After this task the library can say, for one target, which groups it holds,
when each was last used, and why each thing it will not touch is kept. It
deletes nothing. The command's behaviour changes in one respect: admitting a
partially cleaned target no longer renews the access times of its fingerprint
files, and a record that fails to open with any other error than `EPERM` now
supplies no evidence. The times can still change where the kernel refuses
`O_NOATIME`, where a filesystem ignores it, and where a plain read reaches the
file through another name. A maintainer sees it work by running `make test`,
where the library reproduces the selections recorded in
`docs/design/upstream-corpus.json`.

Cargo has two layouts, and both are in scope. The *legacy* layout keeps
`<profile>/.fingerprint/<name>-<hash>/` beside outputs of the same hash in
`build`, `deps`, `native`, and the profile itself. The *per-unit* layout, the
default of Cargo 1.100.1, keeps `<profile>/build/<package>/<hash>/` with
`fingerprint`, `out`, and `run`. Issue 80 records that nothing cleans the
second today. A *profile* is `<target>/<name>` or `<target>/<triple>/<name>`.

## Constraints

- Nothing in this task deletes, renames, truncates, or writes inside a target.
- Whole-target decisions, reports, and counts are unchanged, except where an
  open error other than `EPERM` takes away a record's evidence.
- The grouping reads names and metadata only. It opens no file content. The
  fallback survey does: its fingerprint-record parser opens with `O_NOATIME`.
  Its reads of rustc output, incremental files, and the holding marker stay
  plain; 1.2.3 is to stop those of output and incremental files. They date no
  group, but an output that shares an inode with a fingerprint file still
  renews that file's time. `EP-M4` keeps such a group (`shared-fingerprint`).
- One planning traversal per target: groups come from the entries the 2.1.1
  walk hands to a collector. No second walk.
- A set of entries with any call that has no status is partial: it yields no
  group for that target, and `find_groups` refuses it with `ValueError`.
- `rust_cleanup/holding.py` behaves as before (the frozen walk of 2.1.1 shares
  it); it only takes its name prefix from `artefact_vocabulary.py`.
- `rust_cleanup/sweep.py` and `rust_cleanup/fallback_survey.py` are at the
  400-line module limit and must not grow.
- No new dependency, no new command-line option, no configuration key.
- The repository is public: no host names, user names, or home paths.

## Tolerances (exception triggers)

Each milestone is measured against its own base, in net lines
(`git diff --numstat`, additions minus deletions), excluding this file. Moved
test code counts where it lands and is credited where it leaves.

| Milestone | Production | Tests | Documentation | Configuration | Files |
| --------- | ---------- | ----- | ------------- | ------------- | ----- |
| `EP-M1`   | 315        | 450   | 30            | 3             | 18    |
| `EP-M2`   | 130        | 330   | 30            | 10            | 11    |
| `EP-M3`   | 935        | 1,259 | 90            | 1             | 26    |
| `EP-M4`   | 600        | 1,419 | 80            | 3             | 24    |

Also stop and report when:

- an existing test needs a changed assertion, other than those named below;
- a corpus tree's recorded selection has to change;
- the memory figure below is exceeded;
- the listing count of 2.1.1's `INV-listings` changes;
- a gate fails after three attempts.

The limits are about one and a quarter times the estimates in "Estimates by
file". `EP-M3` and `EP-M4` were re-estimated after `EP-M1` came to twice its
production estimate, all of it docstrings and examples. 2.1.1 came in at twice
its first production and test estimates, mostly from docstrings that lint
requires and checks of what decides deletion, and its caller and file counts
missed three files. The estimates below start from that.

## Milestones

Each is a coherent state that can be a pull request of its own. `EP-M1` and
`EP-M2` depend on nothing but 2.1.1 and on each other not at all; `EP-M3`
depends on 2.1.1 only; `EP-M4` needs the other three.

**Recommendation: split both off**, as `EP-M1` and `EP-M2`, and deliver them
first. The classifier takes a directory and returns a class; it shares no code
with the grouping and has its own witnesses on mounted images. The `O_NOATIME`
change fixes something that happens today (a dry run renews access times), is
small, and touches the discovery path, which deserves a review of its own.

### `EP-M1` Production access-time classifier (design §11.7)

Move the test classifier into `rust_cleanup/atime_mounts.py`: read the mount ID
from the one `mnt_id:` line of `/proc/self/fdinfo/<fd>`, require exactly one
matching `mountinfo` entry, take the class from its options and from
`os.fstatvfs`, and give `disabled` (`noatime`, or a read-only mount or
superblock), `coalesced`, `strict`, or `unavailable` with its reason code,
which is `atime-overlay` for any overlay. A mount is looked up again when its
ID, the directory's device, or its `statvfs` flags differ.
`tests/atime_support.py` and `tests/mount_entry.py` use the production
functions, and the test classifier is deleted. The crafted `mountinfo` cases
and the mount-image witnesses run against production.

Red first: the crafted cases import the production function. Acceptance:
`make test`; the `mount-witness` workflow on the pull request; a planted fault
that treats `disabled` or `unavailable` as usable fails a test.

### `EP-M2` The fallback survey reads without renewing access times

`rust_cleanup/bounded_reads.py` opens with `O_NOATIME` when asked, and on
`EPERM` opens normally and says so. Any other error leaves the record unread,
so it gives no evidence: the target is admitted only on its other evidence,
although a plain open might have found enough.
`cargo_artefacts.has_fingerprint_record` asks, and
`fallback_survey.checker_for` hands "a normal read was needed" to a callback
with the target's path. The retry is `bounded_reads.open_without_renewal`, and
the notice is a required keyword, so each caller says what it does with it. The
sweep discards it; 2.2.2 is to record it (see the Decision log).

Until 2.2.2, an operator cannot see that a read renewed an access time, nor
that an open error other than `EPERM` removed a record's evidence. 2.2.2's
preview reports the first (`atime-evidence-read-refused`). It is also to report
the second, as a warning with a count for each target (see the Decision log).
Lost evidence can only stop a target being admitted, so the target is kept.

To stay within the module limit, `_git_view_at` moves from `fallback_survey.py`
to `fallback_git.py`, a small adapter of its own.

Acceptance: a dry run over a fallback-admitted target leaves every fingerprint
access time unchanged, except that of a file with another name, whose group is
kept, on a mount where a plain read moves them (the test skips otherwise, and
the control shows the plain read does); with `os.open` made to refuse the flag,
the callback is given the target. Roadmap 1.2.3 stays open until the mount
witness confirms it.

### `EP-M3` Profiles, groups, and their listings

`rust_cleanup/artefact_collect.py` is the collector. It keeps only entries that
can matter (profile positions, `.fingerprint`, `build`, `deps`, `native`, and
hashed names in the profile), as compact records. Drop unrelated files in
`incremental`, `examples`, and `doc` while retaining potential custom targets
with those names and their profile controls. It remembers any call without a
status. `rust_cleanup/artefact_layout.py` is a pure function from those records
to profiles, groups, and preserved entries with reasons, by design §11.2.

`rust_cleanup/artefact_manifest.py` turns one group's listing into its
manifest: every member and descendant as a `Member` (file type, device, inode,
size, modification time, change time), in path order, checked, and reduced to a
SHA-256 digest with counts, the top-level members, and the link groups (members
sharing device and inode). The same call returns the group's last use, from the
access and modification times in the listing, so that nobody can take the
digest without it. 3.1.2 calls it again and requires the same digest and a last
use that has not moved.

The digest is over a version tag, then the number of entries, then for each
entry one type byte (file, directory, link, other), the path bytes, a NUL, and
five fixed-width integers. The count comes first and no path holds a NUL, so no
two listings encode alike. The digest is never stored, so the tag promises no
compatibility.

`Member` gains `ctime_ns`, and its `relative_path` becomes a POSIX string.
`ArtefactGroup` holds no `Member`: its `outputs`, `fingerprints`, and
`manifest` become the top-level paths, the digest, the counts, and the link
groups, and its `use` becomes the last-use time.

A relative path is checked in one place, `Member.__post_init__`, which the
top-level paths of a group also pass: not empty, not absolute, no NUL, and no
part that is empty, `.`, or `..`. Names come from directory listings, which
cannot give those, so the check guards callers that build records. A name that
is not UTF-8 stays as Python decodes it, with surrogate escapes; the digest
encodes it with `os.fsencode`, which restores the bytes. The order is component
by component, by code point, as `PurePosixPath` compared before: the sort key
is the string with `/` replaced by NUL. Escaping such a name for output is a
matter for 2.2.2; structured events carry no paths.

The corpus test uses the production grouping, the test-local grouping in
`tests/upstream_corpus_support.py` is deleted, and
`tests/test_inventory_reuse.py` loses its pure-path view, since the production
function takes records.

Red first: the corpus test against an empty grouping. Acceptance: every corpus
tree gives its recorded selection by age alone, and `INV-last-use` holds.

### `EP-M4` Eligibility marks and the assembled inventory

`rust_cleanup/artefact_kinds.py` classifies a unit from its fingerprint file
names. `rust_cleanup/artefact_inventory.py` assembles a `TargetInventory` from
the invocation time, the age limit, and the mount classifier, and keeps a
record only for a *candidate*: a group that age selects and that no mark
preserves. A group that age selects and a mark preserves is counted by reason
and dropped with its listing; a recent group is neither recorded nor counted.
Assembly touches no budget. The caller offers each inventory to the run's
budget, which keeps the oldest candidates and hands the inventories back when
every target has been offered. The inventory is `unavailable`, with its reason,
when the walk was partial or the survey needed a normal read. A group is marked
preserved when its kind has no recovery witness (build script run units among
them), it holds split debug information, it lists no output, a fingerprint file
has another name anywhere, or its mount is `disabled` or `unavailable`.

Acceptance: the preservation table below; the memory tests; the `cargo-witness`
workflow confirms that real units of each kind are classed as recorded.

## What stays unselected, and the proof

| Kept                                       | Reason code                                                           | Test (milestone)                                    |
| ------------------------------------------ | --------------------------------------------------------------------- | --------------------------------------------------- |
| Orphan hash, unknown name                  | `orphan-entry`, `unrecognized-name`                                   | corpus `orphans`, `legacy-containers` (M3)          |
| Empty or missing fingerprint               | `fingerprint-unknown`                                                 | corpus `empty-fingerprint`; empty unit (M3)         |
| Symbolic link member or container          | `member-link`                                                         | a link at each position (M3)                        |
| Member on another device                   | `member-other-device`                                                 | records with a changed device; no mount needed (M3) |
| Ambiguous `build` child                    | `ambiguous-build-entry`                                               | both layouts claim one child (M3)                   |
| Unknown entry in a unit                    | `unrecognized-unit-entry`                                             | corpus `per-unit-names` (M3)                        |
| Unsupported profile or deeper layout       | `unsupported-layout`                                                  | depth three, intermediate with no profile (M3)      |
| Nested target root                         | `nested-target-root`                                                  | corpus `nested-target-root` (M3)                    |
| Partial walk                               | `inventory-unavailable`                                               | a call without status at each depth (M3)            |
| Mount with access times off                | `atime-disabled`                                                      | crafted `mountinfo`; image witness (M1, M4)         |
| Class unknown or sources disagree          | `atime-mount-unmatched`, `atime-sources-disagree`, `atime-unreadable` | crafted cases (M1, M4)                              |
| Survey needed a normal read                | `atime-evidence-read-refused`                                         | flag refused (M2, M4)                               |
| Kind without a recovery witness, run units | `unwitnessed-kind` (new)                                              | every kind, and an unknown prefix (M4)              |
| Split debug information                    | `unwitnessed-kind`                                                    | a `.dwo`, `.dwp`, or unpacked `.o` (M4)             |
| Unit with no output                        | `no-output` (new)                                                     | a fingerprint-only legacy unit (M4)                 |
| Fingerprint file shares an inode           | `shared-fingerprint` (new)                                            | hard links into a fingerprint (M4)                  |
| Candidate beyond the run's budget          | `run-group-cap` (new)                                                 | a lowered cap over several targets (M4)             |

A future-dated time is not a reason of its own: it gives age zero.

## Memory

Planning holds the results for all targets at once, so the bound has to be for
a run. One machine's sample: 218 build directories, of which 24 taken at random
averaged 4,174 members (the largest 41,298 members in 4,016 groups; most were
nearly empty, so the mean is rough). That suggests about 0.9 million members:
over 500 MB at 600 bytes each, in a tool that runs when resources are short.

| Option                                      | Kept for a run                     | With the sample, everything old |
| ------------------------------------------- | ---------------------------------- | ------------------------------- |
| Every member record                         | all members                        | over 500 MB                     |
| (a) Records only for groups age selects     | members of old groups              | over 500 MB: no better          |
| (b) Digest and counts per group             | every group                        | about 90,000 groups, 80 MB      |
| (a) and (b): digests for candidates, capped | candidates, at most 100,000 groups | 90 MB of estimated charges      |

(a) alone bounds nothing: a machine short of space is the one where most groups
are old. The last row is chosen, with these limits:

- **retained**: at most 100,000 candidate groups in a run (`MAX_RUN_GROUPS`),
  and at most 90 MB of estimated charges (`MAX_RUN_GROUP_BYTES`), based on
  CPython measurements. A long target path may retain more than its charge.
- **transient**: at most 600 bytes for each member of the one target being
  assembled, released before the next (25 MB for the sample's largest);
- nothing retained for recent, preserved, or unrelated entries beyond counts.

A record is charged 400 bytes and `sys.getsizeof` of each top-level path it
keeps. With names like those measured that is at most 900 bytes a group, and
the count binds first. A long package name appears in every top-level path: at
the 255-byte limit of a file name a legacy group with four paths is charged
about 1.6 kB, and the byte limit then keeps about 55,000 groups. Deriving the
paths from hash and profile would not do, since each holds the package name.

The budget keeps the oldest candidates: a bounded heap ordered by last use
drops the newest while either limit is exceeded, because under pressure the
oldest groups go first, whichever target holds them. A dropped group is counted
against its target with `run-group-cap`, and the budget gives the total, so
that 2.2.2 can show that it happened. A later run reaches them.

Measured 2026-12-26 on CPython 3.14 with `tracemalloc` over 20,000 candidate
records: 431 bytes a per-unit group, 711 a legacy group with four top-level
paths. For the transient figure, a member tuple with a string path cost 329
bytes; a `Member` with a `PurePosixPath` cost 453 built and 1,488 once compared.

The roadmap says the manifest records each member's device, inode, size,
modification time, and change time. (b) records them in the digest rather than
keeping them, so this milestone amends that sentence and design §11.4: "the
manifest records every member's identity as a digest, with the group's
top-level members; before removal the group is listed again, the digest must be
equal, last use is computed again, and each member of that listing is checked
immediately before its unlink. A group whose last use has moved, or that no
longer passes the age limit, is kept, even with an equal digest." The digest
holds no access time, so without the second rule a build that only reads a
group between planning and removal would go unseen. ADR 001 A3's checks keep
their strength: a change between planning and the new listing changes the
digest, and one after it fails the member check. What is lost is which member
changed before the listing; the outcome was `revalidation-changed` for the
group either way. 3.1.2 inherits the second listing, a safety reread that
design §11.4 already allows.

`tests/test_artefact_memory.py` assembles five generated targets of 4,000
members one after another, holds all five results, and requires: retained
growth at most 900 bytes a candidate plus 64 KiB a target (in a process of its
own if neighbours disturb `tracemalloc`); peak minus retained at most 600 bytes
a member of the largest target plus 2 MB; under 1 MB retained when every group
is recent; and, with either limit lowered, the oldest candidates kept,
whichever target was assembled first, and the rest counted. 20,000 files under
`incremental` add under 1 MB. The command supplies no collector in this task, so
`make baseline` memory is unchanged.

## Estimates by file

| File                                                                      | `EP` | Net lines |
| ------------------------------------------------------------------------- | ---- | --------- |
| `rust_cleanup/atime_mounts.py` (new)                                      | M1   | +115      |
| `tests/test_atime_mounts.py` (new)                                        | M1   | +170      |
| `tests/atime_support.py`, `tests/mount_entry.py`                          | M1   | -70       |
| `tests/test_atime_evidence.py`, `test_mount_witness.py`                   | M1   | +25       |
| `tests/workload_baseline.py`, `test_baseline_counts.py`                   | M1   | +5        |
| developers' guide, design §11.7                                           | M1   | +20       |
| `rust_cleanup/bounded_reads.py`                                           | M2   | +35       |
| `rust_cleanup/cargo_artefacts.py`                                         | M2   | +25       |
| `rust_cleanup/fallback.py`, `fallback_survey.py`                          | M2   | +25       |
| `rust_cleanup/sweep.py`                                                   | M2   | 0         |
| `tests/test_fallback_noatime.py` (new)                                    | M2   | +200      |
| existing fallback tests and support                                       | M2   | +15       |
| developers' guide, design §11.7                                           | M2   | +15       |
| `rust_cleanup/artefact_collect.py` (new)                                  | M3   | +120      |
| `rust_cleanup/artefact_layout.py` (new)                                   | M3   | +280      |
| `rust_cleanup/artefact_manifest.py` (new)                                 | M3   | +110      |
| `rust_cleanup/artefact_contracts.py`, vocabulary                          | M3   | +50       |
| `tests/artefact_trees.py` (new strategy)                                  | M3   | +170      |
| `tests/test_artefact_layout.py` (new)                                     | M3   | +260      |
| `tests/test_artefact_properties.py` (new, with `INV-last-use`)            | M3   | +230      |
| `tests/test_artefact_manifest.py` (new)                                   | M3   | +150      |
| `tests/upstream_corpus_support.py`                                        | M3   | -90       |
| `tests/test_upstream_corpus.py`, `_properties.py`                         | M3   | +30       |
| `tests/test_inventory_reuse.py`                                           | M3   | -90       |
| `tests/test_combined_contracts.py`, `_properties.py` (callers of records) | M3   | +40       |
| design §§11.2 and 11.4, roadmap sentence, developers' guide               | M3   | +60       |
| `rust_cleanup/artefact_kinds.py` (new)                                    | M4   | +90       |
| `rust_cleanup/artefact_inventory.py` (new)                                | M4   | +220      |
| `rust_cleanup/artefact_vocabulary.py`, contracts                          | M4   | +30       |
| `tests/test_artefact_eligibility.py` (new)                                | M4   | +330      |
| `tests/test_artefact_memory.py` (new)                                     | M4   | +150      |
| `tests/test_cargo_witness_removal.py`                                     | M4   | +40       |
| design §§11.2–11.4, developers' guide, roadmap                            | M4   | +50       |
| `cargo-witness` path filter, if it needs the new module                   | M4   | +1        |

Totals as estimated: production about 1,200 (M1 232, M2 85, M3 560, M4 340),
tests about 1,800, documentation about 140. The M1 figure was a measurement
before its reviews; it ended at 305 (`Outcomes & retrospective`).

Existing assertions expected to change: the corpus tests and
`test_inventory_reuse.py`, which move to the production grouping, and in
`test_combined_contracts.py` and `_properties.py` those that construct `Member`
or `ArtefactGroup`, with the manifest-order check, which moves to the manifest
function.

## Risks

- Risk: a grouping rule admits something Cargo still needs. Severity: high.
  Nothing deletes yet, but 3.1.1 will trust these groups. Mitigation: the
  preservation table, a property that no path outside a recognized position is
  ever a member, and the corpus.
- Risk: `O_NOATIME` is refused for a root cleaner on some filesystem, or
  silently ignored. Severity: medium. Mitigation: the access-time assertion on
  the real mounts of the mount witness; refusal is recorded, never assumed.
- Risk: a memory figure forces an awkward record shape. Severity: medium.
  Mitigation: measure the real records at the start of `EP-M3`; stop if they
  need more.
- Risk: the digest omits or confuses a field, so a changed group compares
  equal. Severity: high once 3.1.2 removes. Mitigation: a length-safe encoding
  (path bytes, NUL, fixed-width integers) and `INV-manifest`.
- Risk: `fallback_survey.py` and `sweep.py` are full. Likelihood: certain.
  Mitigation: the named move in `EP-M2`; stop if it is not enough.
- Risk: `mount-witness` runs only in hosted CI, so `EP-M1` cannot be fully
  validated locally. Mitigation: crafted cases locally; the workflow on the
  pull request is part of acceptance.

## Decision log

Proposed, for approval.

- P1. The command does not collect or group yet. 2.1.2 delivers the library
  inventory; 2.2.2, the first consumer, passes it to planning with its enabled
  switch. Collecting now would spend memory on records nothing reads. The one
  production change in behaviour is `EP-M2`.
- P2. The corpus records the *age* selection. Five of its trees select a
  fingerprint directory with no output, which ADR 001 A3 says is not selected
  for removal. So the grouping reproduces the recorded selections, and the A3
  rules are preservation marks applied afterwards. The corpus is unchanged.
- P3. "A normal read was needed" travels from the survey to the inventory
  through the checker's callback: `EP-M2` supplies it, `EP-M4` the `renewed`
  input that withholds the groups, and 2.2.2 the sweep's record joining them.
  The alternative, probing each fingerprint with `O_NOATIME` at grouping time,
  needs no threading but opens files the design says grouping does not open.
- P4. `Member.relative_path` becomes a string, for the memory bound. The type
  is unused by the command, so no compatibility layer.
- (2026-12-26) P1, P2, P3, and P5 approved; P4 approved on condition that the
  plan says where a relative path is checked. Conditions on `EP-M1` and
  `EP-M2`: CI fails if the `INV-noatime` test skipped there, and its control
  runs in the same test; fall back only on `EPERM`; a filesystem that ignores
  the flag is not detected (corrected: a read there can set a time to the
  moment of the read, which is newer for a past time and older for a future
  one; an age rule that reads a future time as age zero keeps the group for
  ever, and the read ends that, so the group ages out from then); the
  classifier answers `unavailable` for every failure and closes its descriptor
  on every path; `EP-M2` leaves the fallback's whole-target result unchanged,
  except where another open error now takes away a record's evidence.
- (2026-12-26) `EP-M1` limits widened to 240 production lines, 3 of
  configuration, and 12 files; `EP-M2` to 10 of configuration. `EP-M1`'s
  classifier must share the strict byte parser of `mount_table` rather than
  keep a looser one. It ends at 267 production lines, above the 240, because
  that reuse adds an entry record and its documented function there.
- P5. A partial walk withholds every group of the target, not only those under
  the unread path. It is simpler to prove and only keeps more.

- P6. A group keeps a digest, not its member records (see "Memory"). This
  amends one roadmap sentence and design §11.4.
- P7. Keep the oldest candidates up to fixed limits of 100,000 groups and an
  estimated 90 MB of records. Count omissions under `run-group-cap`.
- (2026-12-26) `EP-M1` accepted at 267 production lines (limit now 270) and 3
  of configuration. `EP-M3` may take 1 of configuration, to name
  `artefact_contracts.py` in the witness path filter.
- (2026-12-26) The interface 2.2.2 reads is agreed (below); 2.2.1 goes below
  2.1.2 in the stack. It adds 20 production lines to `EP-M3`'s limit, 40 to
  `EP-M4`'s, and 60 to `EP-M4`'s tests.
- (2026-12-26) The revised plan approved, with conditions now written above:
  last use recomputed at revalidation and returned with the digest; type,
  count, and version tag in the encoding; the oldest candidates kept and the
  number dropped reported; long names covered by a byte limit.
- (2026-12-26) `EP-M3`'s production limit is 820, covering the review fixes.
  A directory under a hashed name stays with its hash whatever it is called,
  and a profile's per-unit evidence needs a unit name, as design §11.2 says.
- (2026-12-26) Review of `EP-M1` (`rc-109-execplan-1`), ruled at the desk. A
  read-only mount, per mount or superblock, is `disabled`, and overlay is
  `unavailable` whatever its layers, since neither can be relied on to renew an
  access time. `atime-overlay` is added to the reason vocabulary. The cache key
  gains the device and fresh `statvfs` flags. `fdinfo` needs exactly one
  well-formed `mnt_id:` line, and a mount ID is at most 20 digits. The
  real-directory case no longer derives its class from the rules under test;
  the image witnesses check classes. `EP-M1`'s production limit is 300 lines,
  approved; it ends at 299.
- (2026-12-26) Second review of `EP-M1` (`rc-109-execplan-2`): an empty file
  system type parsed, and its mount was classed. A type is now required. The
  desk raised `EP-M1`'s limits to 310 production lines and 16 files. The
  milestone was then 363 test lines of 300, just past the desk's standing rule
  of 20%, and 18 files of 16; both were granted with the third review.
- (2026-12-26) Third review of `EP-M1` (`rc-109-execplan-3`): a NUL inside a
  type hid an overlay. The parser now refuses any table holding a NUL, and a
  type holding a raw tab or an escape the kernel does not write there (it
  writes those for blank, tab, newline, backslash, and from about Linux 6.1
  `#`). Other control bytes are accepted in a type and in super options:
  whoever mounts chooses a FUSE subtype or a btrfs subvolume name, refusing the
  table would stop all cleanup while it is mounted, and such a type is not
  `overlay` in any case. The desk raised `EP-M1`'s limits, dated 2026-12-26, to
  315 production lines, 430 test lines, and 18 files.
- (2026-12-26) Review of `EP-M2` (`rc-110-execplan-1`), ruled at the desk.
  `EP-M2` supplies the refusal callback and its tests; `EP-M4` the collector's
  `renewed` input, which withholds the groups; 2.2.2 the sweep's record that
  joins them, since its `PreviewPlanner` is the first to assemble an inventory.
  A set that nothing reads would be dead code. Only `EPERM` is retried. The
  claim of unchanged times is for the fingerprint-record parser alone.
- (2026-12-26) The classifier's answer means something only on the file system
  types the profile guard accepts. A FUSE or network mount answers access times
  in a program or on a server, not by the flags read here, but the guard
  refuses every such type, so nothing is removed there. Overlay needed its own
  rule because the guard accepts it. Until 2.2.2's preview is joined to the
  guard, it may announce a group on such a mount that the guard would refuse.
- (2026-12-26) Second review of `EP-M2` (`rc-110-execplan-2`): an open error
  other than `EPERM` was said to decline the target; it only takes the record's
  evidence away, and a case with other evidence present now shows it.
  `git_view` moved out of the value-only `fallback.py` into `fallback_git.py`.
  The desk granted up to 30 production lines and 3 files over `EP-M2`'s limits.
- (2026-12-26) A container that may not be looked into was recorded and then
  grouped from. A marked one put members of a nested target root into groups; a
  link hid a group's outputs, so that removing the rest would have orphaned
  them. Ruled: a group is planned only when every place its members can lie was
  read, as design §11.2 now says. Limits for the fix, counted apart: 60
  production and 120 test lines.
- (2026-12-26) Replayed above the final 2.2.1 (`0d17701`). The three
  properties of `test_artefact_properties.py` have names of their own and rows
  in `docs/verification-inventory.md`, which a test now requires. `EP-M3` is 19
  files against the 18 granted, taken under the desk's standing rule.
- (2026-12-26) Review of `EP-M3` (`rc-111-execplan-1`), ruled at the desk. The
  walk left out every cache marker and holding directory, so a group could hold
  one that neither its manifest nor its age knew. A collector is now offered
  everything but the target's own marker and held contents, with activity
  unchanged, and a mark strictly inside a root keeps the group, by name, in the
  new module `artefact_members`. The partial-walk outcome is tested through the
  assembler in `EP-M4`. The corpus test that was not seen to fail first is an
  accepted deviation.
- (2026-12-26) A container that directly holds a mark is barred too, by the
  same rule as a member, ruled at the desk. Builds with the certified
  toolchains put `CACHEDIR.TAG` only at the target and at `<target>/<triple>`,
  which stays usable.
- (2026-12-26) `EP-M3` is granted 24 files with this plan. The four added by
  its review are `activity.py`, `artefact_members.py`,
  `test_inventory_equivalence.py`, and `repository-layout.md`. The earlier
  count of 19 was 20, having left the plan out.
- (2026-12-26) Second review of `EP-M3` (`rc-111-execplan-2`), ruled at the
  desk. The layout's names moved to `artefact_vocabulary.py`, so grouping no
  longer imports the collector and each rule has one home. `find_groups` says
  that refusing a partial set is its caller's work. `EP-M3` is granted up to
  900 production lines.
- (2026-12-26) Third review of `EP-M2` (`rc-110-execplan-3`): no acceptance
  failure, and three pre-merge rows. The silent defaults for the renewal notice
  are gone, the retry is a named open strategy, and a property covers the errno
  rule. The report of renewals stays with 2.2.2, as ruled. 2.2.2 also takes the
  report of evidence lost to another open error, which its preview does not
  have yet. The desk granted `EP-M2` 18 files.
- (2026-12-26) Third review of `EP-M3` (`rc-111-execplan-3`): no acceptance
  failure. `find_groups` now refuses a partial walk, or one without a device,
  itself. `CACHEDIR_TAG` and `HOLDING_PREFIX` are defined in the vocabulary, so
  `artefact_members` imports neither `cargo_layout` nor `holding`. A test shows
  that grouping and manifests read no file system. Splitting `_Target` is
  declined: one instance holds the grouping state of one target (its records
  indexed by directory, and the listings and preserved entries found so far),
  and each method reads or adds to that state, so a split would only pass it
  between parts. Nothing the command does changes. `EP-M3` is granted up to 930
  production lines.
- (2026-12-28) Reconciled the `EP-M1` test allowance with the diff against
  `c029e239`. The mount ID cache regression had taken the test total from 422
  to 443 lines. Keep that control and allow seven more lines for two parsing
  regressions and the opposing read-only flags case, bringing it to 450.
  Production still fits at 306 lines. The parser accepts the same tables.
- (2026-12-28) After review of #111, retain the grouping evidence for custom
  target stems even where Cargo also uses those names for unrelated outputs.
  Apply the container marker rule inside each per-unit package. Reuse the
  16-byte signed timestamp encoding, pinned assertion and generated property
  from #115 (`4f1db35b`) here, where the digest first appears. Nothing persists
  that digest. Keep an explicit example for a time of `10**19` nanoseconds.
  Against `1c17f924` these changes take production from 929 to 935 net lines
  and tests from 1,201 to 1,259. Allow those totals and the existing 26 files.

- (2026-12-26) `EP-M4` details, sent to the lead and to 2.2.2 before coding.
  `assemble` takes three arguments, since lint allows four at most. Recent
  groups are not counted. `preserved` is bounded at 64 entries a target, with
  the rest counted, because "Memory" allows nothing but counts for what is
  preserved. Link paths are charged to a candidate along with its top-level
  paths, so that the byte limit covers them.

- (2026-12-26) `EP-M3` accepted at `8ef9e10`, 18 files granted. For `EP-M4`:
  counts of all preserved entries by reason replace the number omitted; one
  order key, taken from 2.2.2, lives in `artefact_contracts`, with 15 more
  production lines; and a test runs from the sweep's checker to the inventory.
  Nothing in the command sets `renewed` yet: 2.2.2 wires `checker_for`'s
  `on_normal_read` to it and tests that where it does so.
- (2026-12-27) `renewed` is a required keyword of `assemble`, not an attribute
  of the collector with a `False` default, which a caller could forget to set
  and so accept renewed times without knowing. `WalkResult` no longer has it.
  Decided at the desk after the architecture checks on `EP-M4`.

- (2026-12-26) `EP-M4` accepted, 17 files and 490 production lines granted.
  `EP-M1` to `EP-M4` then replayed above 2.2.1 (`cdbb613`) without conflicts.
  2.2.1 adds the settings and leaves the inventory to its callers: `assemble`
  does not read `policy.enabled`, so 2.2.2 must not call it for a disabled
  policy.
- (2026-12-26) Review of `EP-M4` (`rc-112-execplan-1`), ruled at the desk. A
  fingerprint file with a link count above one keeps its group wherever the
  other name is. This reads the preservation table's "shares an inode" more
  widely than ADR 001 A3, which speaks of another member of the unit: a plain
  read of an output through such a name renews the time that dates the group.
  Outputs with several links stay candidates. Real builds of the certified
  toolchains gave no fingerprint file a second name. `Member` gains `nlink`, 0
  when unknown, which keeps. Link groups are charged to the byte budget, the
  order of reasons is stated, and the real-Cargo case pins each workspace
  unit's class. Files marked not to record access times are a documented limit.
- (2026-12-26) `EP-M4` with its review repairs is 1,141 test lines of 960 and
  19 files of 17, taken under the desk's standing rule. It is 514 production
  lines; on 2026-12-26 the desk granted up to 520 for review repairs.
- (2026-12-26) Second review of `EP-M4` (`rc-112-execplan-2`), ruled at the
  desk. A plain read through a file's other name stays: it sets the access time
  to the moment of the read, so once that name goes the group is kept for a
  full age limit from then. The acceptance wording says so, and a case shows it
  over records. Where the mount is `relatime`, a future time is usually not
  moved at all, and the group is kept longer still. The budget now charges each
  profile name once for each target; `preserves` and `MountClass` moved to the
  vocabulary; the assembler asks through two protocols. `target / directory`
  stays outside the port, and the sizer is not injected. The desk granted up to
  580 production lines, 1,350 test lines, and two more files.
- (2026-12-26) `EP-M4` with the second review's repairs is 577 production lines
  of 580, 1,315 test lines of 1,350, and 23 files of 21, the excess of files
  taken under the desk's standing rule.
- (2026-12-26) Why `GroupBudget` takes no sizer: the charges for a record and a
  profile and the 90 MB limit were measured together, with `sys.getsizeof` on
  CPython, so another sizer would make the limit mean something else. There is
  no second one to supply, the call only reads the size of an object already
  held, and the property over generated offers checks the charge against traced
  memory. Tests set the limits instead. A second supported interpreter would
  reopen this.
- (2026-12-26) Third review of `EP-M4` (`rc-112-execplan-3`): no acceptance
  failure. The classifier's mount point is now asserted exactly, over prepared
  tables, and `assemble` supplies no candidate for a disabled policy instead of
  trusting its caller. A property holds the byte charge against traced memory;
  it found one record with many link groups charged 8 bytes less than it
  retains, and up to about 250 less under the property's own tracing, so a
  profile is now charged 1,200 bytes, not 800. The budget bounds what it is
  offered and nothing else; injecting the sizer stays declined. ADR 001 gained
  A4 for a fingerprint file with another name. `EP-M4` is granted up to 600
  production lines. With these, `EP-M4` is 583 production lines of 600, 1,403
  test lines of 1,350, and 24 files of 21 with this plan; the test lines and
  files are taken under the desk's standing rule, dated 2026-12-26.
- (2026-12-28) Review of #112. Use `MountClass.preservation_reason` wherever
  mount evidence can veto a group. A supplied reason stands even when the class
  conflicts with it. A missing reason permits only the two working classes.
  Keep the existing CPython charge calculation as agreed above. The byte
  estimate cannot guarantee a memory ceiling. Against `8afaf219`, the mount
  regressions and repeated audit trial take tests from 1,410 to 1,419 net
  lines. Allow that total and the existing 24 files. Production remains within
  600 lines.

## Surprises & discoveries

- (2026-12-26) `inventory_target` marks every inventory unavailable for want of
  groups, so `assemble` replaces that mark and judges the walk itself: a
  partial listing, a collector that saw no target, or an unknown newest time.
  Records alone had not shown it; the first test over a real directory did.
- (2026-12-26) The recorded corpus selections include output-less groups (P2).
- (2026-12-26) The generated-records properties never pass through the
  collector, so they missed that it dropped `doc`, `examples`, and
  `incremental` directories inside a hashed member of a profile: a partial
  group, found in review. A property over real directories now walks them.
- (2026-12-26) The fallback looks for fingerprint records in `.fingerprint/`
  and for rustc output in `deps/` only, so a partially cleaned target of the
  per-unit layout alone may not be recognized, and is then kept. Its
  incremental files are still read plainly, which renews their access times;
  they date no group. 1.2.3 stops the renewal.

## Progress

- [x] (2026-12-26) Plan drafted.
- [x] (2026-12-26) `EP-M1` and `EP-M2` approved.
- [x] (2026-12-26) `EP-M1`: implemented, repaired after review, and gated
  locally; the image witnesses run only in hosted CI, on the pull request.
- [x] (2026-12-26) `EP-M2`: implemented and gated locally (2,274 passed, 513
  skipped), and the real-Cargo dry-run witness passed on a `relatime` mount.
- [x] (2026-12-26) `EP-M3`: implemented, reviewed, review fixes made, and
  gated locally.
- [x] (2026-12-26) `EP-M4`: implemented and gated locally (2,493 passed, 528
  skipped), real units classed as recorded on all five toolchains; roadmap box
  checked. Over its file limit (see "Outcomes").
- [x] (2026-12-27) Replayed onto main with the stack: the `EP-M1` layer. The
  inventory holds main's three properties. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` and `test`
  all pass, the tests on four workers (`PYTEST_XDIST_WORKERS=4`): 2,300 passed,
  513 skipped.
- [x] (2026-12-27) Replayed onto main with the stack: the `EP-M2` layer. The
  inventory holds main's three properties. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` pass.
  `test`, on four workers (`PYTEST_XDIST_WORKERS=4`): 2,302 passed, 513
  skipped, and 4 real sweeps ended with status 3 on a host whose disk was over
  the pressure threshold; their files pass with `--basetemp` on tmpfs.
- [x] (2026-12-27) Replayed onto main with the stack: the `EP-M3` layer. The
  leftover `deadline=None` settings are removed. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` pass.
  `test`, on four workers (`PYTEST_XDIST_WORKERS=4`): 2,434 passed, 513
  skipped, and 4 real sweeps ended with status 3 on a host whose disk was over
  the pressure threshold; their files pass with `--basetemp` on tmpfs.
- [x] (2026-12-27) Replayed onto main with the stack: the `EP-M4` layer. Its
  leftover `deadline=None` settings are removed. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` pass.
  `test`, on four workers (`PYTEST_XDIST_WORKERS=4`): 2,521 passed, 528
  skipped, and 4 real sweeps ended with status 3 on a host whose disk was over
  the pressure threshold; their files pass with `--basetemp` on tmpfs.
- [x] (2026-12-27) No test held the mount ID in the classifier's cache key.
  One now classes two directories alike but for that ID; with the ID dropped
  from the key, it alone of the classifier's tests fails.
- [x] (2026-12-28) Reproduced the two #112 defects before repair. Six cases
  admitted a group on conflicting or incomplete mount evidence. The second
  audit trial saw the previous control write. Each trial now collects fresh
  observations and requires its own control write. The focused eligibility,
  preservation, budget, memory, mount and combined suites passed 227 tests.
  After Vulture flagged the hook fixture, both trials now run inside one test
  so xdist cannot separate them. All 45 eligibility tests passed again.
- [x] (2026-12-28) Reproduced both review findings before the fix. The parser
  lost the end of a 9p option containing a space. A writable btrfs subvolume
  named `/a,ro,b` looked read-only. Keep the complete field and read its
  leading mode only. A contrary `statvfs` reading still preserves the group.
  The focused suite passed 182 tests and skipped six Cargo and 16 image
  witnesses. Those skips provide no native qualification.
- [x] (2026-12-28) Reproduced all three #111 findings before repair. The
  collection, layout and manifest tests had eight failures. With the repairs,
  those suites and the grouping properties, corpus, combined, inventory and
  shipped-contract tests passed 312 cases. The 12 opt-in cargo-sweep cases were
  skipped. A disposable XFS tree on `relatime` retained an exact `mtime_ns` of
  `10**19` through collection and manifest creation under `doc/debug`. Adding
  `doc/.rustc_info.json` suppressed the group. The fixture was removed. This
  check exercised no Cargo process.

## Outcomes & retrospective

`EP-M4`, locally: sixteen planted faults each fail a test. The assembly was
written before its tests, so they were shown failing by those faults and not
red first, except the real-directory test, which failed first on the
unavailable mark. A run of five targets of 4,002 members retained about 411
bytes a candidate (limit 900), and one target's transient memory was about 410
to 500 bytes a member (limit 600). The real-Cargo case, which assembles each
built workspace ten days on, gave exactly the eligible units with output on all
five toolchain rows for `build`, `check`, and `doc`. Of the faults planted
later, the older key (paths as strings, layout before hash), counting only the
listed entries, and ignoring `renewed` each fail a test, and so do four in the
mount-point lookup. Three reviews added the wider rule for a fingerprint file
with another name, the link and profile charges, the refusal of a disabled
policy, and the property on the byte charge. Net lines after them: production
583 of 600, tests 1,403 against 1,350, and 24 files with this plan against 21.
The test lines and files are taken under the desk's standing rule.

`EP-M3`, locally: every corpus tree gave its recorded selection from the
production grouping at its first run, so the empty grouping was shown failing
afterwards, as a planted fault, not red first. Fourteen planted faults each
fail a test; leaving the entry count out of the digest failed none until the
encoding was pinned, because every entry delimits itself. Two defects were
found by the tests and fixed: a link or other device at a hashed `build` entry
kept that entry but still grouped the rest of its hash, and a per-unit package
whose only unit was a link was called an unrecognized name. A `Member` costs
400 bytes retained (`tracemalloc`, 20,000 members). Net lines after the
reviews, without this plan: production 929, tests 1,201, documentation 50,
configuration 1, 26 files with this plan. The desk granted up to 930 production
lines on 2026-12-26; the excess over 820 is the rule for marks, the walk
change, the container bar, and the refusal of a partial walk, all of which only
keep more. One test line over 1,200 and two files over 24 are taken under the
desk's standing rule, dated 2026-12-26. Nothing the command does changes.

Read through on 2026-12-26: three faults that the verification plan names and
no record showed were planted on `EP-M3`, and each fails a test: joining hashes
across profiles (4 tests), taking last use from the first listing only (3), and
taking the oldest fingerprint (3). The collector faults below were planted
again with the same results. Record: `readthrough-faults.txt`.

Review of `EP-M3` then found two defects, both fixed. The collector dropped
skipped names under a hashed member at a profile (red first on the
real-directory property), and `is_profile` took any unit name. Planted on that
property, dropping each of the six names inside a member fails it, as does
removing `.fingerprint` or `build` from the containers; removing `deps` or
`native` did not, and was taken to be harmless. It is not: under a target
triple the collector then drops what that directory holds, and a group comes
out without it. The property compared a group only with what lay under the
roots it had listed. It now requires every written member to be listed, and
removing any of the four fails it. The on-disk read witness now fails, not
skips, on a hosted runner.

`EP-M2`: `INV-noatime` failed first with a moved access time. It takes no
`requires_git` marker and fails, not skips, when `GITHUB_ACTIONS` is set and a
plain read moves no time, so it needs no configuration. The real-Cargo witness
in `tests/test_atime_evidence.py` asserted the old renewal for a fallback
target; it now requires every fingerprint file's time to stay. On a GitHub
runner the witness names the filesystem it ran on in the warnings summary;
record it here from the pull request's run (locally: ext4, `relatime`). Four
planted faults each fail a test. A later planted fault, `ELOOP` retried like
`EPERM`, fails the errno property. Net lines from
`git diff --numstat origin/roadmap-2-1-2-m1...HEAD` (then from `ef6c67e`),
after three reviews and without this plan: production 122, tests 273,
documentation 38; 19 files with it. The 19 are over the first limit, because
the required notice reaches `sweep.py` and four test modules. On 2026-12-27 the
desk granted `EP-M2` 40 documentation lines and 19 files. Locally 2,274 tests
passed and 513 were skipped.

`EP-M1`, locally: the crafted cases failed on import before the module existed.
Five planted faults each fail a test (a `disabled` or an `unavailable` mount
treated as usable, parse errors escaping, a descriptor left open, no per-mount
cache). A second, looser parser of `mountinfo` was replaced by the one
`mount_table` owns: an odd path of an unrelated mount made the looser one
preserve everything with a misleading reason (four cases, red first). The path
filter of `mount-witness.yml` names the three production files the change adds
to what the witnesses depend on: the classifier and its two imports. Two
reviews then added the read-only, overlay, cache, parsing, and empty-type
repairs, with seven planted faults for the first and properties over generated
tables for the second, and a third the refusal of a NUL and of odd types. Net
lines from `git diff --numstat origin/roadmap-2-2-1...HEAD` (then from
`39eed7b`), additions minus deletions: production 305, tests 422, documentation
20, configuration 3. This plan's lines are left out of those; the 18 files
include it.

## Conformance basis

`docs/roadmap.md` task 2.1.2, `docs/design-doc.md` §§11.2–11.4 and 11.7, ADR
001 with amendments A2 and A3, issue 80, and
`docs/design/upstream-corpus.json`, all at `255c763`.

| Success text of the roadmap                            | Milestone |
| ------------------------------------------------------ | --------- |
| direct, custom, and triple profiles match the corpus   | M3        |
| orphans, links, devices, empty, unsupported unselected | M3, M4    |
| fallback leaves access times, or reports unavailable   | M2, M4    |
| production classifier passes cases and image witnesses | M1        |
| manifest identity, link groups, unit kinds and reasons | M3, M4    |

## Verification plan

- `INV-corpus` (M3): the production grouping and age rule give each tree's
  recorded selection. Fails if a rule differs; planted fault: join hashes
  across profiles.
- `INV-confined` (M3): for generated trees, every member lies in a recognized
  position of the profile and group that lists it, no member belongs to two
  groups, and nothing under a nested target root is a member. Hypothesis over
  `artefact_trees`, both layouts and mixed; a second property over real
  directories walks containers and skipped names inside members and compares
  each group with an independent listing of its roots and requires every
  written member to be listed; events require each class of entry to be drawn,
  and random data alone must find the planted faults (follow a link, group an
  orphan, cross a nested root).
- `INV-manifest` (M3): a group's digest equals that of an independent `lstat`
  listing of its members and descendants; reading a fingerprint file leaves the
  digest equal and moves last use (shown on records, and on disk after a
  control read shows that the mount moves times); changing the type, path,
  device, inode, size, modification time, or change time of any one of them, or
  adding or removing one, changes it. Planted faults: omit the descendants of a
  directory; omit one field; omit the entry count; take last use from the first
  listing only.
- `INV-last-use` (M3): for generated groups whose times are all old, making one
  source recent keeps the group. The source is drawn from: the `atime` or
  `mtime` of any fingerprint child; the `mtime` of the fingerprint directory,
  or of the unit, `out`, or `run` directory. The test fails unless every source
  occurred. Times of legacy outputs, however new, keep nothing. Of several
  fingerprints with one hash, the newest counts. Planted faults: drop one
  source at a time, count an output time, take the oldest fingerprint.
- `INV-paths` (M3): `..`, an absolute path, an empty or `.` part, and NUL are
  refused; with `a`, `a-b`, `a/c`, a name that is not UTF-8, a private-use and
  a supplementary-plane character, the order is component by component, a
  second listing gives the same digest, and `os.fsencode` returns the bytes on
  disk. Planted fault: plain string order.
- `INV-partial` (M3): one call without status anywhere gives no group.
- `INV-preserved` (M4): each row of the table, as examples; a relaxation of the
  `disabled` or `unavailable` rule fails.
- `INV-noatime` (M2): admission leaves unchanged the access times of the
  records it reads as fingerprint evidence.
- `INV-no-mutation` (M4): grouping under an audit hook raises no
  `os.remove`, `os.rmdir`, `os.rename`, `os.truncate`, or write-mode `open`.
- `INV-memory` (M4): as under "Memory", over several targets.

Trusted, not verified: `lstat` gives times without renewing them; `mountinfo`,
`fdinfo`, and `statvfs` behave as the kernel documents; Cargo's layouts are the
witnessed ones.

### M3 review follow-up on 28 December 2026

Separate gathering legacy names, vetoing a profile and freezing the listing.
Preserve refusal priority and independent per-unit grammar. Against 02880b7d,
500 generated forests with seed 111 gave equal records and equal expected
groups in both versions of the fixture. Forward and reversed inputs gave 1,000
equal layouts including preservation reasons. The separate filesystem property
still compares listings with an independent walk. These checks do not qualify a
new Cargo layout.

## Validation and acceptance

At each milestone, one at a time: `make check-fmt`, `lint`, `typecheck`,
`audit`, `test`, `markdownlint`, `nixie`, `sweep-witness`; `cargo-witness` for
`EP-M4` with `CARGO_WITNESS_SELECT` and one toolchain locally, the rest in CI.

```gherkin
Feature: Old groups are found, and nothing is removed

  Scenario: a corpus target is grouped as recorded
    Given a corpus tree with its recorded ages
    When its inventory is assembled
    Then the groups older than the limit are the recorded selection

  Scenario: a mount without access times keeps every group
    Given fingerprint directories on a noatime mount
    When the inventory is assembled
    Then every group is preserved with the reason atime-disabled
```

## Idempotence and recovery

Every step can be repeated. Tests write only in temporary directories. A failed
milestone is abandoned by returning to the previous milestone's commit on a new
branch; shared history is not rewritten.

## Interfaces and dependencies

New modules: `atime_mounts`, `artefact_collect`, `artefact_layout`,
`artefact_members`, `artefact_manifest`, `artefact_kinds`,
`artefact_inventory`. Changed: `bounded_reads`, `cargo_artefacts`, `fallback`,
`fallback_survey`, `artefact_contracts`, `artefact_vocabulary` (four reason
codes). No dependency is added.

For 2.2.2, the first consumer (names as built):

- `ArtefactCollector(target)`, given to `inventory_target`; it is the target's
  listing;
- `assemble(inventory, listing, invocation, *, renewed)` (`EP-M4`) returns that
  `TargetInventory` with its candidates, touching no budget; `Invocation` holds
  `now`, `policy`, and `mounts`, and `renewed`, with no default, says whether
  the survey needed a normal read of the target;
- `order_key(group)` in `artefact_contracts`: last use, target, profile, hash,
  then layout, the planning order of design §11.5, which the budget uses;
- `GroupBudget` (`EP-M4`) with `offer(inventory)`, `finish()`, which returns the
  inventories in offer order with `run-group-cap` added to each one's
  `preserved_groups`, and `dropped`, apart from assembly, so that a target
  removed whole takes no budget; the caller keeps at most 512 groups for a
  reclaim unit before offering, and the run's 100,000 is a backstop that keeps
  the oldest;
- `TargetInventory`: `target`, `newest_mtime`, `unavailable`, `groups`
  (candidates only), `preserved` (at most 64 entries), `preserved_entries`
  (counts of every preserved entry by reason), `preserved_groups` (counts by
  reason of the groups that age selects and a mark keeps), and
  `unusable_mounts` (mount point and reason, never in events);
- `ArtefactGroup`: `target`, `profile`, `hash`, `layout`, `last_used`, `roots`,
  `digest`, `entries`, `logical_bytes`, `links`;
- groups of a profile with a missing or unlisted lock are preserved, and counted
  under `guard-lock-missing` or `guard-lock-unlisted`.

## Artefacts and notes

Evidence goes in the scratch sidecar under `evidence/roadmap-2-1-2/`.

### M1 review follow-up on 28 December 2026

CodeScene flagged nine paths through `classify_sources`. Separate the final
flag comparison while preserving the order of all refusals. Against fc525104,
4,032 bounded comparisons agreed, including conflicting flags, absent and
duplicate mount IDs, unreadable tables, overlay and a subvolume name containing
`,ro,`. These comparisons exercise parsing and agreement only. Native mount
qualification still requires the host fixtures.

### Review of EP-M4 on 28 December 2026

Keep the shared fingerprint veto first. A private helper in `artefact_kinds`
separates immediate fingerprint filenames from outputs outside every
fingerprint subtree in the same pass. It retains empty lists for directories
with no kind evidence. Only `unit_reason` decides their priority. The walk
fault injector and the per-package Cargo classification assertion remain local
to their respective tests.

Compared with `d8592c08`, all 25,344 generated listings gave the same reason
across both layouts, every recorded kind, an unknown kind, nested paths, output
suffixes, entry types and link counts. The 72 focused tests passed before and
after extraction. Synthetic build, check and documentation cases accepted each
complete package list and rejected missing or duplicate units, a linked
fingerprint and a missing selected group. The comparison exercised the witness
assertions without invoking Cargo. Real recovery remains a separate acceptance
lane.
