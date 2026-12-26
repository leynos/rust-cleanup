# 2.1.2 Extract fingerprint groups and age evidence

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: IN PROGRESS (`EP-M1`, `EP-M2` approved; `EP-M3`, `EP-M4` approved in
shape, to be revised before `EP-M3` is coded)

Branch: `roadmap-2-1-2`, made from `255c763` (the head of the 2.1.1 layer).
That commit is the replay boundary: `git rebase --onto <new-base> 255c763`.

Roadmap item: `2.1.2` in `docs/roadmap.md`.

`EP-M1` is on branch `roadmap-2-1-2-m1`; `EP-M2` goes on top of it.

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
deletes nothing and the command's behaviour does not change, with one
exception: admitting a partially cleaned target no longer renews the access
times of its fingerprint files. A maintainer sees it work by running
`make test`, where the library reproduces the selections recorded in
`docs/design/upstream-corpus.json`.

Cargo has two layouts, and both are in scope. The *legacy* layout keeps
`<profile>/.fingerprint/<name>-<hash>/` beside outputs of the same hash in
`build`, `deps`, `native`, and the profile itself. The *per-unit* layout, the
default of Cargo 1.100.1, keeps `<profile>/build/<package>/<hash>/` with
`fingerprint`, `out`, and `run`. Issue 80 records that nothing cleans the
second today. A *profile* is `<target>/<name>` or `<target>/<triple>/<name>`.

## Constraints

- Nothing in this task deletes, renames, truncates, or writes inside a target.
- Whole-target decisions, reports, and counts are unchanged.
- The grouping reads names and metadata only. It opens no file content. The one
  existing reader that does, the fallback survey's fingerprint-record parser,
  opens with `O_NOATIME`.
- One planning traversal per target: groups come from the entries the 2.1.1
  walk hands to a collector. No second walk.
- A set of entries with any call that has no status is partial: it yields no
  group for that target.
- `rust_cleanup/holding.py` is unchanged (the frozen walk of 2.1.1 shares it).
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
| `EP-M1`   | 180        | 300   | 30            | 0             | 10    |
| `EP-M2`   | 130        | 330   | 30            | 0             | 11    |
| `EP-M3`   | 520        | 750   | 60            | 0             | 14    |
| `EP-M4`   | 320        | 550   | 60            | 0             | 11    |

Also stop and report when:

- an existing test needs a changed assertion, other than those named below;
- a corpus tree's recorded selection has to change;
- the memory figure below is exceeded;
- the listing count of 2.1.1's `INV-listings` changes;
- a gate fails after three attempts.

The limits are about one and a half times the estimates in "Estimates by file".
2.1.1 came in at twice its first production and test estimates, mostly from
docstrings that lint requires and checks of what decides deletion, and its
caller and file counts missed three files. The estimates below start from that.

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
from `/proc/self/fdinfo/<fd>`, require exactly one matching `mountinfo` entry,
take the class from its options and from `os.fstatvfs`, and give `disabled`,
`coalesced`, `strict`, or `unavailable` with its reason code. One lookup per
mount per invocation. `tests/atime_support.py` and `tests/mount_entry.py` use
the production functions, and the test classifier is deleted. The crafted
`mountinfo` cases and the mount-image witnesses run against production.

Red first: the crafted cases import the production function. Acceptance:
`make test`; the `mount-witness` workflow on the pull request; a planted fault
that treats `disabled` or `unavailable` as usable fails a test.

### `EP-M2` The fallback survey reads without renewing access times

`rust_cleanup/bounded_reads.py` opens with `O_NOATIME` when asked, and on
`EPERM` opens normally and says so. `cargo_artefacts.has_fingerprint_record`
asks, and the survey passes "a normal read was needed" to the checker that was
built for the sweep, which records the target's path. `EP-M4` reads that set.
To stay within the module limit, `_git_view_at` moves from `fallback_survey.py`
to `fallback.py`.

Acceptance: a dry run over a fallback-admitted target leaves every fingerprint
access time unchanged, on a mount where a plain read moves them (the test skips
otherwise, and the control shows the plain read does); with `os.open` made to
refuse the flag, the target is recorded. Roadmap 1.2.3 stays open until the
mount witness confirms it.

### `EP-M3` Profiles, groups, and manifests

`rust_cleanup/artefact_collect.py` is the collector. It keeps only entries that
can matter (profile positions, `.fingerprint`, `build`, `deps`, `native`, and
hashed names in the profile), as compact records; `incremental`, `examples`, and
`doc` subtrees are dropped as they arrive. It remembers any call without a
status. `rust_cleanup/artefact_layout.py` is a pure function from those records
to profiles, groups, and preserved entries with reasons, by design §11.2.

`artefact_contracts.Member` gains `ctime_ns`, and its `relative_path` becomes a
POSIX string (see "Memory"). A group's manifest lists every member and
descendant with device, inode, size, modification time, and change time, and
its link groups (members sharing device and inode).

The corpus test uses the production grouping, the test-local grouping in
`tests/upstream_corpus_support.py` is deleted, and
`tests/test_inventory_reuse.py` loses its pure-path view, since the production
function takes records.

Red first: the corpus test against an empty grouping. Acceptance: every corpus
tree gives its recorded selection by age alone.

### `EP-M4` Eligibility marks and the assembled inventory

`rust_cleanup/artefact_kinds.py` classifies a unit from its fingerprint file
names. `rust_cleanup/artefact_inventory.py` assembles a `TargetInventory`: the
groups, the preserved entries, and `unavailable` with its reason when the walk
was partial or the survey needed a normal read. It applies the mount class of
each fingerprint directory. A group that age would select is marked preserved
when its kind has no recovery witness (build script run units among them), it
holds split debug information, it lists no output, a fingerprint file shares an
inode with another member, or its mount is `disabled` or `unavailable`.

Acceptance: the preservation table below; the memory test; the `cargo-witness`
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

A future-dated time is not a reason of its own: it gives age zero.

## Memory

Records are kept per member, so the bound is per member: **at most 600 bytes of
retained Python memory for each member of an assembled inventory**, and nothing
retained for entries outside the grouping. At 100,000 members that is 60 MB.

The measure (2026-12-26, CPython 3.14, `tracemalloc`, 100,000 members) is why
`Member.relative_path` changes: a `Member` holding a `PurePosixPath` costs 453
bytes when built and 1,488 once the path has been compared, as the manifest
order check does; a tuple with a string path costs 329.

`tests/test_artefact_memory.py` builds a generated target of 20,000 members
with realistic name lengths, measures the `tracemalloc` growth that is still
held after assembly, divides by the members, and requires at most 600. A second
target adds 20,000 files under `incremental` and requires growth under 1 MB.
The command supplies no collector in this task, so `make baseline` memory must
be unchanged.

## Estimates by file

| File                                                                       | `EP` | Net lines |
| -------------------------------------------------------------------------- | ---- | --------- |
| `rust_cleanup/atime_mounts.py` (new)                                       | M1   | +115      |
| `tests/test_atime_mounts.py` (new)                                         | M1   | +170      |
| `tests/atime_support.py`, `tests/mount_entry.py`                           | M1   | -70       |
| `tests/test_atime_evidence.py`, `test_mount_witness.py`                    | M1   | +25       |
| `tests/workload_baseline.py`, `test_baseline_counts.py`                    | M1   | +5        |
| developers' guide, design §11.7                                            | M1   | +20       |
| `rust_cleanup/bounded_reads.py`                                            | M2   | +35       |
| `rust_cleanup/cargo_artefacts.py`                                          | M2   | +25       |
| `rust_cleanup/fallback.py`, `fallback_survey.py`                           | M2   | +25       |
| `rust_cleanup/sweep.py`                                                    | M2   | 0         |
| `tests/test_fallback_noatime.py` (new)                                     | M2   | +200      |
| existing fallback tests and support                                        | M2   | +15       |
| developers' guide, design §11.7                                            | M2   | +15       |
| `rust_cleanup/artefact_collect.py` (new)                                   | M3   | +100      |
| `rust_cleanup/artefact_layout.py` (new)                                    | M3   | +220      |
| `rust_cleanup/artefact_contracts.py`, vocabulary                           | M3   | +25       |
| `tests/artefact_trees.py` (new strategy)                                   | M3   | +150      |
| `tests/test_artefact_layout.py` (new)                                      | M3   | +230      |
| `tests/test_artefact_properties.py` (new)                                  | M3   | +140      |
| `tests/upstream_corpus_support.py`                                         | M3   | -90       |
| `tests/test_upstream_corpus.py`, `_properties.py`                          | M3   | +30       |
| `tests/test_inventory_reuse.py`                                            | M3   | -90       |
| `tests/test_combined_contracts.py`, `_properties.py` (callers of `Member`) | M3   | +10       |
| design §§11.2 and 11.4, developers' guide                                  | M3   | +40       |
| `rust_cleanup/artefact_kinds.py` (new)                                     | M4   | +70       |
| `rust_cleanup/artefact_inventory.py` (new)                                 | M4   | +130      |
| `rust_cleanup/artefact_vocabulary.py`, contracts                           | M4   | +15       |
| `tests/test_artefact_eligibility.py` (new)                                 | M4   | +230      |
| `tests/test_artefact_memory.py` (new)                                      | M4   | +70       |
| `tests/test_cargo_witness_removal.py`                                      | M4   | +30       |
| design §§11.2–11.4, developers' guide, roadmap                             | M4   | +35       |

Totals: production about 760, tests about 1,160, documentation about 110, no
configuration.

Existing assertions expected to change: the corpus tests and
`test_inventory_reuse.py`, which move to the production grouping, and tests
that construct `Member`.

## Risks

- Risk: a grouping rule admits something Cargo still needs. Severity: high.
  Nothing deletes yet, but 3.1.1 will trust these groups. Mitigation: the
  preservation table, a property that no path outside a recognized position is
  ever a member, and the corpus.
- Risk: `O_NOATIME` is refused for a root cleaner on some filesystem, or
  silently ignored. Severity: medium. Mitigation: the access-time assertion on
  the real mounts of the mount witness; refusal is recorded, never assumed.
- Risk: the 600-byte bound forces an awkward record shape. Severity: medium.
  Mitigation: measure a prototype at the start of `EP-M3`; stop if it needs
  more.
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
  through the checker the sweep builds. The alternative, probing each
  fingerprint with `O_NOATIME` at grouping time, needs no threading but opens
  files the design says grouping does not open.
- P4. `Member.relative_path` becomes a string, for the memory bound. The type
  is unused by the command, so no compatibility layer.
- (2026-12-26) P1, P2, P3, and P5 approved; P4 approved on condition that the
  plan says where a relative path is checked. Conditions on `EP-M1` and
  `EP-M2`: CI fails if the `INV-noatime` test skipped there, and its control
  runs in the same test; fall back only on `EPERM`; a filesystem that ignores
  the flag makes times newer, which keeps the group, and no detection is
  claimed; the classifier answers `unavailable` for every failure and closes
  its descriptor on every path; `EP-M2` leaves the fallback's whole-target
  result unchanged.
- (2026-12-26) `EP-M1` is 232 production lines against a tolerance of 180,
  and one configuration line against 0 (`mount-witness.yml` filters by path and
  must name the new module). Both await a ruling. The excess is the docstrings
  and examples of five public names; no behaviour was added to the test
  classifier beyond one lookup per mount.
- P5. A partial walk withholds every group of the target, not only those under
  the unread path. It is simpler to prove and only keeps more.

## Surprises & discoveries

- (2026-12-26) The recorded corpus selections include output-less groups (P2).
- (2026-12-26) The fallback reads fingerprint records only in the legacy
  layout; a target of per-unit profiles alone is admitted on other evidence, so
  no per-unit access time is renewed by admission today.

## Progress

- [x] (2026-12-26) Plan drafted.
- [x] (2026-12-26) `EP-M1` and `EP-M2` approved.
- [ ] `EP-M1`: implemented and gated locally (2,031 passed, 513 skipped); the
  image witnesses run only in hosted CI, on the pull request; two tolerance
  exceptions await a ruling.
- [ ] `EP-M2`.
- [ ] `EP-M3`.
- [ ] `EP-M4`, roadmap checkbox.

## Outcomes & retrospective

`EP-M1`, locally: the crafted cases failed on import before the module existed.
Five planted faults each fail a test (a `disabled` or an `unavailable` mount
treated as usable, parse errors escaping, a descriptor left open, no per-mount
cache). Net lines: production 232, tests 108, documentation 5, configuration 1,
10 files.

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
  `artefact_trees`, both layouts and mixed; events require each class of entry
  to be drawn, and random data alone must find the planted faults (follow a
  link, group an orphan, cross a nested root).
- `INV-manifest` (M3): a group's manifest equals an independent listing of its
  members and descendants, with `lstat` identity. Planted fault: omit
  descendants of a directory.
- `INV-partial` (M3): one call without status anywhere gives no group.
- `INV-preserved` (M4): each row of the table, as examples; a relaxation of the
  `disabled` or `unavailable` rule fails.
- `INV-noatime` (M2): admission leaves fingerprint access times unchanged.
- `INV-no-mutation` (M3, M4): grouping under an audit hook raises no
  `os.remove`, `os.rmdir`, `os.rename`, `os.truncate`, or write-mode `open`.
- `INV-memory` (M4): as under "Memory".

Trusted, not verified: `lstat` gives times without renewing them; `mountinfo`,
`fdinfo`, and `statvfs` behave as the kernel documents; Cargo's layouts are the
witnessed ones.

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
`artefact_kinds`, `artefact_inventory`. Changed: `bounded_reads`,
`cargo_artefacts`, `fallback`, `fallback_survey`, `artefact_contracts`,
`artefact_vocabulary` (three reason codes). No dependency is added.

## Artefacts and notes

Evidence goes in the scratch sidecar under `evidence/roadmap-2-1-2/`.
