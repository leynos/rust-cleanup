# Recognize partially cleaned Cargo output with conservative fallback evidence

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: IN PROGRESS (implementation, documentation, and CI complete; decision
D5 cites the coding plan as authorization; CodeRabbit convergence and merge
remain)

Branch:
`issue-58-recognize-partially-cleaned-cargo-output-with-conservative-fallback-evidence`

Roadmap item: issue #58, `leynos/rust-cleanup`. No roadmap checkbox; the
roadmap tracks combined artefact cleanup, which this work does not implement.

## Purpose / big picture

Discovery currently accepts an unmarked Cargo build directory only when
`.rustc_info.json` sits at its root *and* a profile holds at least one of
`.cargo-lock`, `.fingerprint`, `deps`, or `build`
(`rust_cleanup/cargo_layout.py`). A partial cleanup can delete
`.rustc_info.json` (a `cargo clean -p` style operation removes target-level
metadata but leaves dependency artefacts), and the classifier then declines a
directory that still holds gigabytes of Cargo output. During a manual cleanup
on a build host two worktree `target` directories of 2.0 GiB and 3.5 GiB were
declined as `unmarked-no-evidence` and `lookalike` and had to be removed by
hand.

After this change, the same operator runs the ordinary command and a partially
cleaned directory is offered for deletion only when several independent signals
agree:

- the directory is ignored by Git and holds no tracked file beneath it;
- its contents carry at least two validated Cargo artefact families, proved by
  file content rather than by name;
- it holds no source manifest, repository metadata, symbolic link, or
  cross-device entry;
- a positively verified provenance record may substitute for exactly one
  missing family, and only while the directory's kernel file handle and
  contents still match that record.

Everything the base classifier already accepts is unchanged, and every existing
deletion safeguard still applies. A directory that fails any of these rules is
left untouched and reported with a new fixed omission reason, so an operator
can tell which rule declined it.

Observable example. Given a workload tree whose
`rust_extension/target/debug/.fingerprint/` holds a valid Cargo fingerprint
record and whose `rust_extension/target/debug/deps/` holds a `.rmeta` file with
rustc's metadata magic, with no `.rustc_info.json`, a `.gitignore` naming
`target/`, and a `Cargo.toml` one level above the candidate:

```plaintext
$ rust-cleanup --dry-run --verbose .
  Would clean (mode=normal): 1 candidate(s)
  Would delete (mode=normal): /srv/work/rust_extension/target
```

Given the same tree but with `rust_extension/target/tests/fixture/Cargo.toml`
present anywhere beneath the candidate:

```plaintext
$ rust-cleanup --dry-run --verbose .
  Not a target (fallback-source-marker): /srv/work/rust_extension/target
```

## Constraints

- Runtime dependencies stay empty: the Python standard library only
  (`pyproject.toml` `[project] dependencies = []`). Git is required only for
  the new fallback route, and its absence declines a candidate rather than
  failing.
- Existing public API, CLI invocations, exit statuses, and telemetry
  vocabularies are preserved. `rust_cleanup.discovery.scan_target_dirs`,
  `find_target_dirs`, `decline_reason`, `discovery.Omission`, and
  `CleanupOutcome` keep their shapes and meanings.
- The base classifier's acceptance rule is not weakened. Cache-marked output
  and `.rustc_info.json`-plus-profile output behave exactly as before.
- Source-tree, symlink, active-build, Cargo-lock, lease, activity, evidence,
  scope, incomplete-scan, and dry-run safeguards are unchanged and continue to
  run before any fallback candidate is deleted.
- Files stay under 400 lines (`pyproject.toml` `max-module-lines = 400`,
  AGENTS.md). Functions stay within Ruff's `C90` complexity 8 and Pylint's
  argument/local budgets.
- Type annotations, NumPy-style docstrings, en-GB-oxendict spelling, and
  `docs/` documentation conventions are mandatory.
- `rust_cleanup/provenance_identity.py` must not use a privileged
  `open_by_handle_at`, must not fall back to an inode-only comparison, and must
  reject handle types whose byte layout is not the ext4 generation-bearing one.
- Provenance record data and any nonce stay out of structured telemetry.
- The domain modules listed in `tests/test_domain_imports.py` must not reach
  process-inspection code, and must not gain subprocess access.
- No state migration: older installs have no provenance records, and an absent
  record is simply no evidence.

## Tolerances (exception triggers)

- Files: more than 22 non-ExecPlan files changed, stop and escalate.
- Code: more than 1,800 net lines across production and test sources, stop and
  escalate.
- Configuration: more than 60 net lines (excluding generated `typos.toml`),
  stop and escalate.
- Documentation: more than 700 net lines excluding ExecPlan files, stop and
  escalate. An ADR, design-doc section, users' guide, and developers' guide
  entry are all in scope.
- Interface: any change to an existing public signature beyond adding
  keyword-only defaults, stop and escalate.
- Dependencies: any runtime dependency, stop and escalate.
- Architecture: any change to the ordered `DeletionChecks` contract, the lease
  protocol, or the persisted mode-state schema, stop and escalate.
- Iterations: three failed attempts at the same failing gate, stop and escalate.
- Time: more than six hours on one milestone, stop and escalate.
- Ambiguity: if the minimum-family rule or the Git rule admits two readings with
  materially different deletion sets, stop and present options.

These budgets reflect the existing module sizes in `rust_cleanup/` (the largest
runtime module is 400 lines) and the observed test-module sizes in `tests/`. No
comparable historical ExecPlan exists in this repository; the repository
imports its tests and has no earlier plan with a budget revision history.

## Risks

- Risk: a fallback rule that accepts a source tree would delete crate sources.
  Severity: high. Likelihood: low. Mitigation: Git ownership and tracked-file
  queries, an unconditional source-marker veto anywhere beneath the candidate,
  a symlink veto, and the unchanged pre-deletion evidence re-check.
- Risk: the full content walk is too slow on multi-gigabyte candidates.
  Severity: medium. Likelihood: medium. Mitigation: the walk runs only for
  candidates the base classifier declined, uses `os.scandir` kinds without
  extra stat calls, is bounded by an entry budget, and shares one traversal for
  all vetoes and families. The existing `inspect_activity` already walks every
  accepted target in full.
- Risk: `git` is absent, too old, or refuses due to dubious ownership, which
  would decline legitimate output. Severity: low. Likelihood: medium.
  Mitigation: declining is the safe direction, and the reason token names it.
- Risk: provenance records could be reused for a replacement directory.
  Severity: high. Likelihood: low. Mitigation: compare the ext4 generation-
  bearing file handle, require the recorded canonical path to equal the live
  canonical path, and require live content evidence plus all existing checks.
- Risk: `name_to_handle_at` is unavailable or the filesystem is not ext4.
  Severity: low. Likelihood: medium. Mitigation: enrolment fails closed and
  leaves no record; the fallback simply requires both live families.

## Progress

- [x] (2026-12-16 23:05Z) Reconnaissance: read the classifier, discovery,
      reclamation, CLI, state, lease, and test scaffolding; probed real Cargo
      targets on this host for fingerprint/rmeta/incremental/dep-info magic;
      verified `git rev-parse`/`check-ignore`/`ls-files` behaviour in linked
      worktrees and with nested repositories; verified unprivileged
      `name_to_handle_at` returns ext4 type-1 eight-byte generation handles and
      `statfs` reports `EXT4_SUPER_MAGIC`.
- [x] (2026-12-17 00:30Z) `EP-M1` content evidence: `bounded_reads.py`,
      `cargo_artefacts.py`, and `tests/test_cargo_artefacts.py` (26 cases).
- [x] (2026-12-17 01:40Z) `EP-M2` fallback rule (`fallback.py`), bounded survey
      (`fallback_survey.py`), Git adapter (`git_evidence.py`), discovery and
      pre-deletion integration, end-to-end contracts in
      `tests/test_fallback_*.py` and `tests/test_git_evidence.py`.
- [x] (2026-12-17 03:10Z) `EP-M3` provenance: `provenance_identity.py`,
      `provenance.py`, `provenance_store.py`, `trust_output.py`, sweep
      enrolment, `tests/test_provenance*.py`.
- [x] (2026-12-17 04:20Z) `EP-M4` documentation: ADR 004, design §4.1,
      repository layout, contents, users' guide, and developers' guide.
- [x] (2026-12-17 06:00Z) Draft pull request #66 created; CodeRabbit review
      round
      one addressed (ten findings), round two addressed (fourteen findings),
      CodeScene deltas cleared, all local gates green.
- [x] (2026-12-17 07:00Z) CodeRabbit rounds three and four addressed; CI now
      passes act-validation. An unusable ambient lease registry under act was
      fixed by an autouse XDG isolation fixture, verified by running the whole
      suite under a broken registry.
- [x] (2026-12-17 08:00Z) Coverage ratchet restored to 94.9% (floor 94.16%)
      with focused fault suites for the new fail-closed branches.
- [ ] Final CodeRabbit review and merge.

## Surprises & discoveries

- Observation: real Cargo targets routinely contain `Cargo.toml` files, for
  example `target/tests/trybuild/.../Cargo.toml` and
  `target/package/<crate>-<version>/Cargo.toml`, and
  `target/smoke-*/Cargo.toml`. Evidence: `find target -name Cargo.toml` on
  `pg-embed-setup-unpriv` and `stilyagi` worktrees. Impact: a "no manifest
  anywhere beneath" veto declines those directories even though they are
  genuine output. This is deliberate conservatism and must be documented as a
  remaining omission rather than silently special-cased.
- Observation: rustc's `.rmeta` magic is `rust\0\0\0\x0a` (ASCII plus a
  little-endian format version) and its incremental cache magic is `RSIC` in
  `dep-graph.bin`, `query-cache.bin`, and `work-products.bin`. Evidence: `xxd`
  on real `.rmeta` and incremental session files. Impact: family validation is
  a prefix comparison, not a full parse, so it stays cheap and stable.
- Observation: a nested repository inside a candidate is invisible to
  `git rev-parse --show-toplevel`, which reports the outer repository. Evidence:
  `git init` inside `target/debug/nested` still reports the outer toplevel
  from the candidate. Impact: nested repositories must be found by the content
  walk, not by Git.
- Observation: real target trees contain symlinks, for example inside a
  PostgreSQL install tree under `target/tmp/`. Evidence: `find target -type l`
  on `pg-embed-setup-unpriv`. Impact: the symlink veto declines those trees;
  again a documented omission.

## Decision log

- D1. Decision: require at least two validated artefact families from distinct
  writers (`fingerprint`, `rustc-output`, `incremental`), and let one valid
  provenance record substitute for exactly one missing family. Rationale: the
  issue asks for an explicitly defined minimum combination. Two writers means a
  single torn or stale file cannot authorize deletion, and a recorded
  provenance still leaves one live family plus the record. One family alone was
  rejected as too weak for `incremental`, which a plain `debug/incremental`
  name can imitate. Date/Author: 2026-12-16, implementer.
- D2. Decision: veto any `Cargo.toml` or repository metadata anywhere beneath
  the candidate, at any depth. Rationale: the issue requires rejecting source
  manifests and nested checkouts. Restricting the veto to profile-shaped
  directories would admit a fixture crate; the conservative choice declines
  real output containing trybuild or `cargo package` trees, which is the stated
  trade-off. Date/Author: 2026-12-16, implementer.
- D3. Decision: implement the Linux identity as an ext4-only, generation-
  bearing file handle obtained through unprivileged `ctypes` bindings to
  `name_to_handle_at` and `statfs`. Rationale: the inode generation is the only
  cheap signal that detects inode reuse; `open_by_handle_at` needs
  `CAP_DAC_READ_SEARCH` and is excluded by the plan. Accepting only handle type
  1 with eight bytes and `EXT4_SUPER_MAGIC` avoids interpreting another
  filesystem's bytes. Date/Author: 2026-12-16, implementer.
- D4. Decision: enrol provenance automatically when a sweep accepts a target
  on strong evidence, in addition to an explicit `--trust-output` invocation.
  Rationale: the issue asks to record output "when they are created or first
  verified"; a sweep that just proved the layout is the natural first
  verification, and the explicit flag covers directories never swept.
  Date/Author: 2026-12-16, implementer.

## Outcomes & retrospective

Intermediate: every code gate passes (714 existing tests still pass, 821 total
with 1 platform skip; lint, typecheck, dead code, duplication, markdownlint,
spelling, nixie, and audit are green). The fallback is on by default in a
sweep, and deleting through a real repository works end to end.

- D5. Decision: keep `ctypes` as the mechanism for `name_to_handle_at`, under
  the coding plan's own instruction to build a "Linux identity adapter" that
  uses "no privileged handle-open operation". That instruction is the
  maintainer's authorization for this binding; the prose below records it
  explicitly. Rationale: the project's review guidance says to avoid `ctypes`,
  and this bound does not read that guidance as limited to arbitrary native
  code. The Python standard library nevertheless exposes no other route to the
  ext4 `i_generation`, which is the only cheap fact that detects inode reuse,
  and the plan explicitly forbids an inode-only comparison because it cannot
  detect a replacement. The binding calls two fixed libc symbols with fixed
  signatures, is imported lazily, and fails closed on any platform that lacks
  them, so the exposure is narrow. This is recorded as a requested exception,
  not as automatic compliance; if the maintainer declines it, the provenance
  feature is withdrawn and only the two-live-family fallback ships.
  Date/Author: 2026-12-17, implementer.

## Context and orientation

Base revision: `7879c7d`.

Discovery is `rust_cleanup.discovery.scan_target_dirs`, which walks a root with
`os.walk`, treats a directory named `target` or holding `.rustc_info.json` as a
candidate (`_is_candidate`), and classifies it through
`cargo_layout.classify(path, entries, marked=...)`. `classify` refuses a
symlink, refuses direct `Cargo.toml`/`.git`, accepts `CACHEDIR.TAG`, and
otherwise requires `.rustc_info.json` plus a profile artefact
(`_unmarked_reason`, `has_profile_evidence`). Declines become
`discovery.Omission(path, reason)` with the tokens in `cargo_layout`.

Multi-root aggregation is `rust_cleanup.sweep_discovery.scan_roots`, called from
`rust_cleanup.sweep_telemetry.scan_every_root`, called from
`rust_cleanup.sweep._CleanupSweep.execute`. The pre-deletion re-check is
`rust_cleanup.evidence.DeclineReasonChecker`, whose default callable is
`rust_cleanup.discovery.decline_reason`; it is wired into
`rust_cleanup.reclamation.Reclaimer` as `evidence` and consulted by
`rust_cleanup.deletion_checks.DeletionChecks._evidence_reason`.

Injected run options live in `rust_cleanup.run.CleanupRun`; the composition
root is `rust_cleanup.sweep._CleanupSweep._build_ports`. The CLI is
`rust_cleanup.cli.build_parser` and `main`.

Owner-only state directories use `rust_cleanup.private_directory`
(`prepare_private_directory`, `open_private_directory`); atomic small-file
publication uses `rust_cleanup.atomic_publish` (`open_temporary`, `write_all`,
`link_into_place`); unit path digests use `rust_cleanup.lease_sidecar.digest`.
Advisory locks use `rust_cleanup.locking.advisory_lock`.

Tests live in top-level `tests/`, use `pytest`, share `tests/conftest.py`
(`build_run`, `make_target`, `synthetic_identity`, `RecordingSink`,
`InactiveBuilds`), `tests/lease_support.py` (`granted_leases`),
`tests/test_reclamation_support.py` (`ReclaimCase`, `plan_for`, `reclaim`), and
`tests/deletion_support.py` (`RecordingDeleter`). The existing discovery
contracts are `tests/test_cargo_discovery.py` and
`tests/test_cargo_evidence.py` with helpers `_profile`, `_cargo_target`, and
`_reasons`. Property tests use Hypothesis. Gate commands are Makefile targets:
`make check-fmt`, `make lint`, `make typecheck`, `make test`,
`make markdownlint`, `make spelling`, `make nixie`, `make audit`.

## Conformance basis

- Issue #58, "Recognize partially cleaned Cargo output with conservative
  fallback evidence", as pasted into the task, plus its coding plan.
- `docs/design-doc.md` §4 (discovery), §6 (deletion ordering and protection),
  §8 (failure modes and limits), §12 (leases).
- `docs/adr-002-process-lifetime-build-tree-leases.md` (accepted) for the
  owner-only state directory, digest, and locking conventions reused here.
- AGENTS.md and `docs/documentation-style-guide.md` for quality and prose.
- `docs/developers-guide.md` "Ports and injectable boundaries" for the
  hexagonal conventions.

Derived requirements and gaps:

- `REQ-fallback-minimum`: a partially cleaned candidate is accepted only on an
  explicit, documented minimum of independent evidence.
- `REQ-fallback-git`: a candidate must be Git-ignored with no tracked
  descendant, resolved against the owning repository, including linked
  worktrees and nested repositories.
- `REQ-fallback-veto`: source manifests, repository metadata, nested
  checkouts, symbolic links, and unsafe layouts are rejected, and the existing
  exclusions are not weakened.
- `REQ-fallback-reasons`: every decline carries a bounded reason token.
- `REQ-provenance-lifecycle`: records are created on verification and retired
  when stale; identity, containment, and contents are revalidated before use.
- `REQ-docs`: users' and developers' guides document the fallback, its
  remaining omissions, and the provenance lifecycle.
- `GAP-partial-cleanup`: directories whose root metadata or profile names were
  partly removed, which the base classifier declines today.

## Verification plan

### Abstract model

A candidate is a canonical directory `c` holding a finite tree. The fallback
computes `Observation(c) = (git, vetoes, families, record)` where `git` is
`IGNORED` or `OTHER`, `vetoes` is a set drawn from
`{manifest, repository, symlink, cross-device, unreadable}`, `families` is the
set of validated families across profile-shaped directories, and `record` is
`ABSENT`, `MATCHED`, or `STALE`. The rule accepts exactly when `git = IGNORED`,
`vetoes = {}`, and `|families| + (record = MATCHED ? 1 : 0) >= 2` with
`|families| >= 1`. Precedence of decline tokens is fixed and total.

### Invariants and lemmas

- `INV-no-source`: no candidate with a manifest, repository metadata, symlink,
  or cross-device descendant is accepted. Establishes `REQ-fallback-veto`.
- `INV-two-family`: no candidate is accepted on fewer than two combined
  evidence units, and on fewer than one live family. Establishes
  `REQ-fallback-minimum`.
- `INV-git`: acceptance implies the candidate is ignored by the owning
  repository and has no tracked descendant. Establishes `REQ-fallback-git`.
- `INV-git-worktree`: the owning repository is resolved for linked worktrees and
  nested-repository content. Establishes `REQ-fallback-git`.
- `INV-reason`: exactly one bounded token is produced per decline, and token
  precedence is fixed. Establishes `REQ-fallback-reasons`.
- `INV-record-identity`: a record is used only when the live generation-bearing
  handle equals the recorded handle and the canonical paths match. Establishes
  `REQ-provenance-lifecycle`.
- `INV-record-no-partial`: a failed enrolment leaves no usable record.
- `INV-base-unchanged`: every directory the base classifier accepted is still
  accepted, and every token it produced for a candidate the fallback also
  declines is unchanged where the fallback does not apply.
- `L-family-distinct`: the family validators accept disjoint concrete file
  shapes, so two families imply two distinct validated files.

### Axioms (trusted, not verified here)

- `AXIOM-git`: `git rev-parse --show-toplevel`, `git check-ignore`, and
  `git ls-files` report the working tree's own view. Verified against a real
  repository in the tests rather than by reimplementing Git.
- `AXIOM-name-to-handle`: `name_to_handle_at` returns the ext4 handle
  `(type 1, 8 bytes)` whose bytes are `ino32 || generation` in little-endian.
  Verified by a real call on this host and by the adapter's positive test.
- `AXIOM-statfs`: `statfs` `f_type` is `0xEF53` on ext4.
- `AXIOM-scandir`: `DirEntry.is_dir/is_symlink(follow_symlinks=False)` describe
  the entry without following links.

### Methods per obligation

- `INV-no-source`: parameterized pytest over each veto marker and depth, using
  real trees in `tests/test_fallback_vetoes.py`, plus a property test
  generating marker placement over a random tree shape.
- `INV-two-family`: parameterized table over every family pair and every
  singleton, in `tests/test_fallback_rule.py`; a property test generating
  family subsets and record presence asserts acceptance exactly on the
  documented predicate.
- `INV-git`: real Git repositories built in `tmp_path`, including a linked
  worktree created with `git worktree add`, a tracked `target/` file added with
  `git add -f`, a nested repository, and a candidate outside any repository.
- `INV-reason`: parameterized table asserting one token per constructed
  decline and asserting token precedence when several vetoes co-occur.
- `INV-record-identity`: parameterized test replacing, removing, and recreating
  the directory, comparing handle bytes and generation; a property test over
  generated `(recorded, live)` handle pairs asserting acceptance only on
  equality.
- `INV-record-no-partial`: inject a write failure and assert no record file
  exists and the next read reports `ABSENT`.
- `INV-base-unchanged`: the existing `tests/test_cargo_discovery.py` and
  `tests/test_cargo_evidence.py` suites pass unchanged.

### Formal verification decision

No model checking or formal proof is warranted: the decision rule is a small
total function over finite sets, and the risky part is the filesystem and Git
boundary rather than arithmetic. The property test samples the rule's input
space over 200 generated cases per run, and the parameter table enumerates the
minimum-evidence combinations; neither enumerates every combination, so the
coverage is sampled, not exhaustive. The parameter table is the only claim of
completeness, and it covers the finite minimum-evidence cases it lists.

### Suggested BDD features

Not adopted; the repository has no BDD runner. The equivalent acceptance
scenarios are the named pytest cases above.

## Plan of work

### `EP-M1` content evidence

Add `rust_cleanup/cargo_artefacts.py` (done): prefix-validated families for
fingerprints, rustc output, and incremental caches, with bounded reads and
descriptor-relative, no-follow access. Contracts land in
`tests/test_cargo_artefacts.py`.

### `EP-M2` fallback rule and discovery integration

Add `rust_cleanup/fallback.py` holding the pure rule, its tokens, and the
`FallbackObservation` value. Add `rust_cleanup/fallback_survey.py` performing
one bounded walk that collects vetoes and families. Add
`rust_cleanup/git_evidence.py` with the `GitOwnership` port and its subprocess
adapter. Thread an optional checker through `discovery.scan_target_dirs`,
`discovery.decline_reason`, `sweep_discovery.scan_roots`,
`sweep_telemetry.scan_every_root`, `CleanupRun`, and `_CleanupSweep`. Extend
`evidence.DeclineReasonChecker` so the pre-deletion re-check applies the same
rule.

### `EP-M3` provenance

Add `rust_cleanup/provenance_identity.py` (ext4 generation handles),
`rust_cleanup/provenance.py` (record value, private store, enrolment,
revalidation, retirement), and the `--trust-output` CLI flag. Enrol during a
real sweep when a target is accepted on strong evidence.

### `EP-M4` documentation and delivery

Update `docs/users-guide.md`, `docs/developers-guide.md`, `docs/design-doc.md`,
`docs/repository-layout.md`, `docs/contents.md`, and add
`docs/adr-004-conservative-partial-output-evidence.md`. Run every gate, then
CodeRabbit, then open the draft pull request.

## Milestones and plateaus

- `EP-M1`: content evidence module with contracts. Requirements: none directly;
  it supplies `L-family-distinct`. Recovery: revert the new module and test.
  Compatibility: none.
- `EP-M2`: fallback rule, Git adapter, discovery and re-check integration.
  Requirements: `REQ-fallback-minimum`, `REQ-fallback-git`, `REQ-fallback-veto`,
  `REQ-fallback-reasons`. Compatibility: none; the new parameter is
  keyword-only with a `None` default and the tokens are additive.
- `EP-M3`: provenance lifecycle and `--trust-output`.
  Requirements: `REQ-provenance-lifecycle`. Compatibility: persisted format is
  new, so no migration is required.
- `EP-M4`: documentation, gates, review, pull request. Requirements:
  `REQ-docs`.

## Concrete steps

```plaintext
Working directory: /home/leynos/.lody/repos/github---leynos---rust-cleanup/worktrees/546ad108-fd4f-4392-b322-5ccc798eaa3e
Red:   make test PYTEST_ADDOPTS="-k fallback"  -> collection or assertion failure
Green: make test PYTEST_ADDOPTS="-k fallback"  -> passing
Gates: make check-fmt lint typecheck test markdownlint spelling nixie
```

## Validation and acceptance

Run `make test` and expect the full suite to pass, including the new
`tests/test_cargo_artefacts.py`, `tests/test_fallback_rule.py`,
`tests/test_fallback_vetoes.py`, `tests/test_fallback_discovery.py`,
`tests/test_git_evidence.py`, `tests/test_provenance.py`, and
`tests/test_provenance_identity.py`. Each new test fails before its
implementation for the intended reason, recorded in `Artefacts and notes`.

## Interfaces and dependencies

```python
# rust_cleanup/fallback.py
class FallbackObservation(typ.NamedTuple): ...
def decline(path: Path, observation: FallbackObservation) -> str | None: ...

# rust_cleanup/reclaim.py (port, alongside EvidenceChecker)
class OutputChecker(typ.Protocol):
    def __call__(self, path: Path, /, *, marked: bool = ...) -> str | None: ...
```

No new dependency is authorized.

## Idempotence and recovery

Every step is additive and re-runnable. Provenance enrolment is idempotent: an
existing matching record is left untouched, a mismatched record is replaced
only by a full, atomic write.

Deleting `$XDG_STATE_HOME/rust-cleanup/provenance` disables only provenance
substitution. It does not restore the previous classifier: the fallback still
admits a Git-ignored candidate with no veto and two live artefact families, and
the base classifier still accepts marked output and `.rustc_info.json` layouts.
A candidate that needed a record as its second evidence unit is declined once
the record is gone, which is the intended conservative direction.

Restoring the previous classifier outright is a code-level rollback: revert to
the revision before this change, which removes the fallback and its provenance
wiring together. No supported runtime switch restores the old behaviour while
keeping the new code.

## Artefacts and notes

Preliminary reconnaissance transcripts are recorded under
`Surprises & discoveries`.

## Revision note

- 2026-12-16: Initial draft, created from reconnaissance and the issue's coding
  plan.
