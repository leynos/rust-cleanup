# 1.1.1 Ratify ADR 001 and the initial compatibility scope

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE on 2026-12-16, reworked the same day under owner decisions D13
(`EP-M7`), D14, and D15 (`EP-M8`). Approved by the owner on 2026-12-16,
including decisions D3 and D5, with the final design review's wording fixes
applied; delivered `EP-M0` to `EP-M6`, with the local CodeRabbit review owed

Branch: `roadmap-1-1-1`

Roadmap item: `1.1.1` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` is a Python command that deletes stale Rust build output (Cargo
"target" directories) on space-constrained hosts that run many coding agents.
Today it deletes only whole target directories, and only when the newest file
anywhere inside a target is older than the current pressure mode's time-to-live
(TTL). Agents keep their targets "young" with constant small writes, so old
build outputs inside those targets are never reclaimed.

Architecture Decision Record (ADR) 001,
`docs/adr-001-combined-target-and-artefact-cleanup.md`, proposes extending the
same sweep so that it also prunes old *artefact groups* inside retained
targets. Two terms are used throughout this plan:

- A *profile directory* is a Cargo build profile inside a target, such as
  `target/debug`, `target/release`, or
  `target/x86_64-unknown-linux-gnu/release`.
- An *artefact group* is the set of build outputs in one profile that Cargo
  identifies by one 16-hexadecimal-digit hash, together with the fingerprint
  (Cargo's record of how and when that unit was built) whose access time
  (atime) says when the unit was last used.

Two exclusion mechanisms are also named precisely, because design §11 used the
bare word "lease" for the first before ADR 002 introduced the second (D11):

- The *profile guard* is the set of Cargo's own lock files
  (`.cargo-lock`, `.cargo-build-lock`, `.cargo-artifact-lock`) in one profile,
  acquired without waiting by the cleaner for exactly one group attempt.
  Roadmap 3.1.1 calls it a "profile mutation lease". Roadmap 4.2.1's "lease"
  coverage, roadmap 4.2.2's "cancellation releases leases", and the
  `lease_state` field (values `acquired`, `busy`, `unsupported`) and
  `release-lease-and-report-partial-work-without-rollback` outcome in
  `docs/design/combined-sweep-cases.json` also mean the profile guard.
- The *build-tree lease* is ADR 002's exclusive lease on a reclaim unit
  (design §12), taken without waiting by the cleaner once per batch of groups.

The ADR is still `Proposed`. Its "Outstanding decisions" section blocks
acceptance until the compatibility boundary is recorded. Roadmap task 1.1.1
exists to close that block. Its success criterion, verbatim from
`docs/roadmap.md`, is:

> an accepted decision identifies supported profile shapes, orphan/unknown
> preservation, atime limitations, default combined operation, and the
> explicit deferred scope.

After this work a reader can open ADR 001 and find: the status line
`Accepted (2026-12-16).` followed by a short summary; the supported profile
shapes and the two Cargo group layouts the first release recognizes; the rule
that orphan hashes, unknown names, and unsupported layouts are preserved; how
atime capability is established, the evidence that Cargo refreshes per-unit
fingerprint atimes, and the accepted limits of atime as evidence (the
`relatime` duty-cycle bound, under which a hot but unrewritten dependency group
is eligible for most of every day, and what users can do about it); that the
completed feature runs both strategies by default with explicit opt-outs; how
partial cleanup nests the per-group profile guard inside the per-batch
build-tree lease of the already-accepted ADR 002; and the explicit deferred
scope. Where the ADR constrains a later roadmap task it states the constraint
and names the task identifier, nothing more.

Design document section 11 (`docs/design-doc.md`) carries the detailed
contracts the ADR summarizes, so it receives the minimal consistent edits that
the accepted decision requires. The roadmap's status wording changes from
"proposed" to "accepted" and task 1.1.1 is ticked. No runtime behaviour
changes: the command still deletes whole targets only, and the users' guide
continues to say the artefact keys and flags are not available.

Observable outcome: the command below prints the `## Status` heading, the line
`Accepted (2026-12-16).` exactly, and the summary (the form the style guide
requires for an accepted ADR: status, date, and brief summary); every element
of the success criterion appears under a named ADR section; `make all`,
`make markdownlint`, and `make nixie` pass.

```bash
git show HEAD:docs/adr-001-combined-target-and-artefact-cleanup.md | sed -n '/^## Status/,/^## Date/p'
```

## Constraints

- Documentation only. Do not modify any file under `rust_cleanup/`, `tests/`,
  `scripts/`, `examples/`, `.github/`, `pyproject.toml`, `uv.lock`, or the
  `Makefile`.
- Do not modify `rust_cleanup/lease_launcher.py`,
  `rust_cleanup/lease_registry.py`, or `rust_cleanup/lease_identity.py`, and do
  not change any semantics that ADR 002
  (`docs/adr-002-process-lifetime-build-tree-leases.md`) or design §12
  describe. ADR 002 and design §12 may be cited but must not be edited. The
  separate lease-wiring work must not be delayed or blocked by this branch.
- Scope (owner decision, binding): deliver exactly the 1.1.1 success
  criterion. Do not add delivery-gate machinery for later roadmap tasks: no
  gate lists, fragment maps, runnability maps, `check_gates.py` or similar
  scripts, no new roadmap tasks, no edits to later tasks' success criteria, and
  no BDD scenarios tagged to later tasks. Where the ADR constrains a later
  task, it states the constraint and names the roadmap id.
- Do not change `docs/design/combined-sweep-cases.json`; finalizing that
  contract is roadmap task 1.1.2. Owner decision D15 and the lead's direction
  of 2026-12-16 add one exception: `docs/design/artefact-policy-proposal.toml`
  is edited for the whole-day age limit, and nothing else in it changes.
- Do not rename `docs/adr-001-combined-target-and-artefact-cleanup.md` or any
  heading in design §11. Every §11 heading is an anchor target from
  `docs/roadmap.md`, `docs/users-guide.md`, `docs/v0-1-0-migration-guide.md`,
  or the ADR itself (D6). New §11 text goes inside existing subsections.
- Do not describe unimplemented flags, keys, or behaviour as available in any
  guide (design §11.8: "proposed keys and flags belong in the users' guide only
  once implemented"). `docs/users-guide.md` and
  `docs/v0-1-0-migration-guide.md` are not edited.
- Do not weaken any guard in design §§11.2, 11.5, 11.6, or 11.7. Accepted text
  may only narrow, make precise, or (D3) extend recognition to a further Cargo
  layout under the same conservative rules.
- Prose follows `docs/documentation-style-guide.md` and en-GB Oxford spelling
  ("-ize", "-yse", "-our"). Paragraphs and bullets wrap at 80 columns; tables
  and headings do not wrap; bullets use dashes; footnotes use `[^name]`.
- An accepted ADR carries no "Outstanding decisions" section and keeps the
  required sections Status, Date, and Context and problem statement first and
  in that order (style guide, "Architectural decision records (ADRs)").
- Work only in the dedicated worktree for this branch (`$WT` in
  `Concrete steps`); never edit the control checkout. Run every gate through
  the operator's gate wrapper with `-m 16G` (`$GATE` in `Concrete steps`),
  sequentially and in the foreground. Do not push to `main`, merge, open pull
  requests, or post GitHub comments. Commit messages carry no attribution lines
  or session links. Never kill processes this work did not start.
- If a lease change lands on `origin/main` before implementation finishes,
  rebase onto it (load the `rebase` skill) and re-read design §12 before
  editing §§11.5–11.6 or the ADR lease section.
- Implementation begins only after this plan is approved.

## Tolerances (exception triggers)

Comparison base: `origin/main` at `7879c7dd8530dbf774989de9e8ee6bd2950d29b1`
(confirmed by `git fetch` on 2026-12-13). Count with:

```bash
git diff --numstat origin/main...HEAD -- . ':(exclude)docs/execplans/'
```

ExecPlan files under `docs/execplans/` are excluded from every size limit and
file count. Limits measure churn (additions plus deletions) per category and
are enforced independently; spare capacity in one category never offsets
another.

- Code (anything under `rust_cleanup/`, `tests/`, `scripts/`, the `Makefile`):
  0 lines. Any code change is a scope breach; stop and escalate.
- Configuration (`pyproject.toml`, `uv.lock`, `typos.local.toml`,
  `typos.toml`, `.markdownlint-cli2.jsonc`, workflow files): 0 lines, with one
  pre-authorized exception of at most 6 lines in `typos.local.toml` if
  `make markdownlint` rejects a genuine technical term (for example
  `strictatime`), written as an exact pattern. If `make spelling` regenerates
  `typos.toml` for reasons unrelated to this work, stop and escalate: AGENTS.md
  requires a separate base pull request.
- Documentation: at most 660 lines of churn across at most 6 files
  (`docs/adr-001-combined-target-and-artefact-cleanup.md`, `docs/design-doc.md`,
  `docs/roadmap.md`, `docs/contents.md`, `docs/developers-guide.md`, and
  `docs/design/artefact-policy-proposal.toml`). The lead raised the limit from
  500 to 600 lines and the file count from 5 to 6 on 2026-12-16, for owner
  decision D15, and from 600 to 660 lines on 2026-12-17, for the access-time
  rule that ADR 004 made necessary and for review corrections; the figures
  below that mention 500 or 600 are history. Estimate: ADR about 218 (the
  current 97-line file is largely rewritten; round 2 adds the probe citation,
  the `relatime` limit, the btrfs consequence, and the unit-wide veto
  consequence; round 3 adds the duty-cycle bound and the guard/lease nesting);
  design §11 about 206 (§11.2 shapes, layouts, and the per-unit age-rule
  evidence 48, §11.4 table row 2 (the new cell is narrower than its column, so
  mdtablefix does not realign the table), §11.5 per-plan batch order and the
  unit-batched order name 16, §11.6 lock rule 20, profile-guard qualifications
  and the bridging sentence 14, and build-tree lease composition with nesting
  50, §11.7 atime capability, duty-cycle bound, and btrfs 42, §11.8 preview
  representation 4, §11.9 "Build exclusion" cell and the two coverage
  dimensions 4 (the cell stays inside its column), Figure 2 one node 2, §11.10
  4, §11 introduction and header date 4); roadmap 6; contents 4; developers'
  guide 2. Round 5 adds about 14 lines for the whole-target veto and the slot
  rule (§11.6 8, §11.8 2, ADR 4). Total about 454, with about 10% contingency.
  The limit was 420 in round 1, 460 in round 2, and is raised a final time,
  before approval, to 500 because the round-3 design review required in-scope
  1.1.1 text (B2 duty-cycle bound, B3 terminology qualification of existing
  §11.4, §11.6, and §11.9 sentences, B4 Figure 2 node); this is approved-scope
  precision, not later-task scope. Budget history: the earlier over-scoped plan
  for this task (archived in a scratch directory outside the repository) raised
  its documentation limit three times (260, 400, 600, 660 lines), each time for
  reviewer-added delivery-gate scope in later roadmap tasks: new task 1.2.3,
  edits to eleven later success criteria, and the mechanical checker. That
  scope is now excluded by owner decision, which removes the source of every
  increase; its ADR and §11 estimates (about 170 and 190 lines before gate
  text) inform the figures above. The limit must not be raised during
  execution; a breach is a stop-and-escalate event, and the first remedy to
  propose is replacing ADR restatement of §11 detail with links.
- Interface and dependencies: none may change. Any need to do so is a scope
  breach.
- Scope: if ratification appears to require a decision not listed in
  `Decision log` (for example changing the artefact age limit, adding a guard
  state, or changing lease semantics), stop and escalate. If the approver
  rejects D3 (both Cargo layouts) or D5 (lease composition), set this plan to
  `BLOCKED` and revise.
- Evidence: if any `EP-M0` go/no-go check returns no-go, stop, record the
  result, and escalate rather than adjusting a decision silently. In
  particular, a no-go on `R1`, `R2`, or `R3` (for some reused unit, *no*
  `fingerprint/` child is read, so the unit's newest child atime is not
  refreshed) falsifies the per-unit age rule of D3: set this plan to `BLOCKED`
  and escalate D3 before writing any text. A child that stays backdated while a
  sibling is refreshed is information, not no-go, because the rule reads only
  the newest child; the go/no-go criteria in `EP-M0` are fixed and must not be
  reinterpreted during execution.
- Gates: if a gate fails twice for the same reason after a fix attempt, stop
  and escalate. A failure that also reproduces on unmodified `origin/main` is
  recorded as a baseline failure with evidence, not waived.
- Time: if a single milestone takes more than 3 hours of active work, stop and
  record why before continuing.

## Risks

- Risk: Reviewers or the approver judge recognition of Cargo's per-unit layout
  (D3) to be scope growth. Severity: medium. Likelihood: medium. Mitigation: D3
  records the evidence that stable Cargo 1.100.1 writes only that layout by
  default, so a legacy-only scope would ratify a feature that reclaims nothing
  under the host's current Cargo; the rejected option is stated so the approver
  can choose it explicitly.
- Risk: The lease composition (D5) is read as changing ADR 002 semantics.
  Severity: high. Likelihood: low. Mitigation: D5 adds a new *consumer* of the
  existing exclusive lease through the existing `LeaseGuard.try_exclusive` port
  and changes no registry format, identity, or launcher behaviour; the ADR says
  so and cites design §12.3;
  `git diff origin/main -- rust_cleanup
  docs/adr-002-process-lifetime-build-tree-leases.md`
  must stay empty.
- Risk: Host Cargo behaviour drifts from the planning-time observations
  recorded in `Surprises & discoveries`. Severity: medium. Likelihood: low.
  Mitigation: `EP-M0` re-runs the probes with go/no-go checks before any text
  is written.
- Risk: Cargo 1.100.1 reads none of a reused per-unit unit's
  `fingerprint/` children on a no-op or incremental build, so the unit's newest
  child atime never refreshes and every per-unit group looks permanently old;
  the first release would then prune hot dependencies on every sweep. Severity:
  high. Likelihood: unknown (cargo-sweep validated the read-refreshes-atime
  model only for the legacy `.fingerprint/<name>-<hash>/` layout). Mitigation:
  `EP-M0` atime-refresh probes `R1`–`R4` on a strict-atime filesystem, with a
  negative control, test exactly the D3 rule (newest child atime per reused
  unit) and are a go/no-go gate on D3; their result is recorded in
  `Surprises & discoveries` and cited by the ADR and design §11.2 as the basis
  of the per-unit age rule.
- Risk: the probe tests a stricter property than the rule and so reports a
  false no-go. Each per-unit `fingerprint/` holds `invoked.timestamp`, a marker
  Cargo compares by mtime and need not read, beside the hash, JSON, dep-info,
  and output files (archived transcript). Severity: medium. Likelihood: high if
  every child were required. Mitigation: go is defined on the newest child
  atime per reused unit, matching D3 and cargo-sweep; per-child results are
  recorded as information only.
- Risk: Under `relatime` the kernel refreshes atime on a read about once a day,
  so a recorded age is trustworthy to about a day. The inherited sub-day TTL
  made a group in constant use eligible for up to 24 h − `T` of every 24 h
  (D13); D15 removes that by making the artefact age whole days, `2d` by
  default. Residual: with `1d` a group in daily use can briefly pass the limit
  before its next read refreshes it, which is rebuild cost, not safety, and the
  build-tree lease, profile guard, and revalidation still exclude concurrent
  writers. A second residual is that partial cleanup does not free artefacts
  used within the limit even when the disk is nearly full (D15 item 3).
  Severity: low. Likelihood: certain for the second. Mitigation: the ADR and
  design §§11.3 and 11.7 state both plainly; whole-target cleanup keeps its own
  2-hour, 10-minute, and 2-minute limits.
- Risk: the mount-ID lookup (D13) is unverified on btrfs, which the planning
  host does not have. Severity: low. Likelihood: low. Mitigation: unmatched,
  unreadable, or conflicting evidence yields `unavailable` and preserves the
  candidates, and roadmap 1.2.2 tests detection on btrfs subvolumes.
- Risk: the word "lease" names two mechanisms in §11 (the per-group profile
  guard in §§11.4, 11.6, and 11.9, and the ADR 002 build-tree lease added by
  `EP-M4`), so ratified text would contradict itself on how long "a lease" is
  held. Severity: medium. Likelihood: certain without action. Mitigation: D11
  and `INV-TERMS`, whose script flags every unqualified "lease" in §11 (7 at
  base, 1 after `EP-M3`, 0 after `EP-M4`).
- Risk: relabelling a profile-guard use of "lease" as "build-tree lease"
  would silently swap one guarded dimension for another. The §11.9
  combinatorial-coverage dimension "lease state" is the profile-guard result:
  the contract file's concurrency cases use `lease_state` with the §11.6 results
  `busy`, `unsupported`, and `acquired`. Severity: high for roadmap 4.2.1,
  which consumes §11.9's dimensions. Likelihood: certain if the dimension were
  renamed. Mitigation: D11 classifies each use by what it guards, not by its
  word; `EP-M3` renames the dimension "profile guard state" and `EP-M4` adds
  "build-tree lease state" beside it, so both are listed; `L-NO-WEAKEN` names
  the dimension and the §11.4 row explicitly.
- Risk: The spelling gate rejects mount-option names. Severity: low.
  Likelihood: medium. Mitigation: wrap option names in backticks (the gate
  ignores backticked spans); fall back to the 6-line `typos.local.toml`
  allowance.
- Risk: `coderabbit review --agent` needs re-authentication. Severity: low.
  Likelihood: high. Mitigation: record the review as owed in `Progress` and
  `Outcomes & retrospective` and continue, per operator instruction.
- Risk: A concurrent agent holds both gate slots for a long time. Severity:
  low. Likelihood: medium. Mitigation: the gate wrapper waits; never bypass it
  or run gates in parallel.

## Progress

- [x] (2026-12-13 00:00Z) Reconnaissance: read roadmap 1.1.1, ADR 001, ADR
  002, design §§1, 6, 11, 12, the style guide ADR and roadmap sections,
  AGENTS.md, and the archived over-scoped plan and its six review rounds.
- [x] (2026-12-13 00:00Z) Draft plan written (replaces the untracked
  over-scoped plan in this worktree).
- [x] (2026-12-13) Round-2 revision: resolved design-review blocking points
  B1–B7 (see `Revision note`).
- [x] (2026-12-13) Round-3 revision: resolved design-review blocking points
  B1–B4 (see `Revision note`).
- [x] (2026-12-13) Round-4 revision: resolved design-review blocking points
  B1–B2 (see `Revision note`).
- [x] (2026-12-16) Round-5 revision: resolved design-review blocking point
  B1 (see `Revision note`).
- [x] (2026-12-16) Plan approved by the owner, including D3 and D5.
- [x] (2026-12-16) Final design review round: two wording blockers (B1 dates, B2
  preview acceptance line) and four advisories, all applied as worded; the
  reviewer stated that no further round is needed.
- [x] (2026-12-16) `EP-M0` evidence re-confirmed, including the per-unit
  atime-refresh go/no-go probes `R1`–`R4` (no commit). `L1`–`L7` and `A1` are
  go; `R0` is strict; `R1`, `R2`, and `R3` are go; `R4` is valid. Base red
  checks recorded. Baseline gates on the unmodified branch: `make all` exit 0
  (688 passed, 1 skipped), `make nixie` exit 0, and `make markdownlint` exit 2
  with six MD013 line-length errors, all in this untracked plan file and none
  elsewhere, fixed before the plan was committed.
- [x] (2026-12-16) `EP-M1` plan committed; design §11.2 and §11.10 record
  supported shapes, layouts, preservation, and deferred scope.
- [x] (2026-12-16) `EP-M2` design §11.7 records how atime capability is
  established, the `relatime` duty-cycle bound, and the btrfs limitation.
- [x] (2026-12-16) `EP-M3` design §11.6 records the cumulative profile-lock
  admission rule; §§11.4, 11.6, and 11.9 say "profile guard" where they meant
  it.
- [x] (2026-12-16) `EP-M4` design §§11.5–11.6, §11.8, §11.9, and Figure 2 record
  the nesting of profile guards inside ADR 002 build-tree leases.
- [x] (2026-12-16) `EP-M5` ADR 001 accepted; roadmap and indexes reconciled;
  1.1.1 ticked.
- [x] (2026-12-16) `EP-M6` closure: `make all` exit 0 (688 passed, 1
  skipped) on the `EP-M5` head, with `make check-fmt`, `make markdownlint`, and
  `make nixie` passing at every commit; the local CodeRabbit review is owed
  (`reauthentication_required`); outcomes and the `L-NO-WEAKEN` reading
  recorded.
- [x] (2026-12-16) `EP-M7` owner decision D13 applied after the pull request
  review: scan roots decide, per-filesystem-type certification removed, mount
  lookup by mount ID, roadmap 1.2.2 criterion replaced, the `relatime`
  consequence and its remedies stated, host-specific wording reworded.
- [x] (2026-12-16) `EP-M8` owner decisions D14 and D15 applied: whole-day
  artefact age (default `2d`, no inheritance, no sub-day warning), XDG config
  path and Cyclopts recorded in the ADR and design §11.3, the proposed TOML
  updated, roadmap 1.1.2 names the contract cases to rewrite; `make all`,
  gates, and checks re-run at the head.

## Surprises & discoveries

Planning-time observations, carried over from the archived plan's probe
transcripts (2026-12-13, host Cargo 1.100.1) and to be re-confirmed by `EP-M0`:

- Observation: plain `cargo build --offline` with stable Cargo 1.100.1 and no
  Cargo configuration writes the *per-unit layout*: `target/debug/` has no
  `.fingerprint` and no `deps`; each unit lives in
  `target/debug/build/<pkg>/<16-hex>/` with `fingerprint/` (regular files only),
  `out/`, and for build-script runs `run/`. Hashed outputs carry the unit
  directory's hash
  (`build/widget/c348da19a59e886f/out/libwidget-c348da19a59e886f.rlib`); the
  profile root keeps uplifted unhashed outputs. Evidence: archived plan,
  "Surprises" round 3. Impact: D3.
- Observation: building one crate with Cargo 1.94.1, then 1.96.0, then 1.100.1
  into one target leaves *legacy* entries (`.fingerprint/`, `deps/`,
  `build/<pkg>-<16-hex>/`) and per-unit `build/<pkg>/<16-hex>/` directories
  side by side; hashes differ between layouts for the same unit. Impact: D3
  mixed-profile rule; toolchain upgrades are a main source of stale groups
  inside young targets.
- Observation: Cargo 1.94.1 created only `.cargo-lock`; Cargo 1.96.0 and
  1.100.1 created `.cargo-lock`, `.cargo-build-lock`, and
  `.cargo-artifact-lock` in each profile, in both layouts. Impact: D4.
- Observation: `cargo build --target x86_64-unknown-linux-gnu` writes
  `CACHEDIR.TAG` into the triple directory but no `.rustc_info.json` and no
  lock file; `cargo build --target-dir target/nested` writes
  `target/nested/.rustc_info.json` and `CACHEDIR.TAG`. Impact: D2 nested-root
  discriminator.
- Observation: Python 3.14 exposes `os.ST_NOATIME` and `os.ST_RELATIME`;
  `statvfs` alone cannot distinguish `strictatime` from "flags not reported".
  The worktree's filesystem is `xfs` mounted `relatime`; `/tmp` is `tmpfs`
  mounted without `relatime` or `noatime` (strict atime, 4 GiB); `/dev/shm` is
  `tmpfs` mounted `noatime` (confirmed with `findmnt -T`, 2026-12-13). Impact:
  D7; the `EP-M0` atime-refresh probe runs under `/tmp`.
- Observation: the crate `probe` (a binary with `build.rs`) produces three
  per-unit directories under `target/debug/build/probe/` and `widget` one under
  `target/debug/build/widget/`. Each `fingerprint/` holds a hash file, its
  `.json`, a `dep-*` dep-info file, `invoked.timestamp`, and usually an
  `output-*` file: for `widget`,
  `dep-lib-widget invoked.timestamp lib-widget
  lib-widget.json output-lib-widget`;
  for the `probe` binary,
  `bin-probe bin-probe.json dep-bin-probe invoked.timestamp output-bin-probe`.
  The archived transcript identifies the binary unit (`166260ec582455ea`) and
  the build-script run unit (`04ef88e68e89632a`, members `fingerprint`, `out`,
  `run`); the third is the build-script compile unit. Hashes are not stable
  across hosts or toolchains, so `EP-M0` identifies units by fingerprint child
  names, not by hash. `invoked.timestamp` is a marker Cargo compares by mtime
  and is not expected to be read. Evidence: archived plan,
  `Artefacts and notes`. Impact: `EP-M0` go is defined on the newest child, as
  in D3.
- Observation (settled by `EP-M0` on 2026-12-16 with Cargo 1.100.1): Cargo
  refreshes the newest fingerprint child atime of every per-unit unit it
  reuses. The probe ran on `tmpfs` mounted with neither `relatime` nor `noatime`
  (`R0`: `statvfs` reports neither `ST_RELATIME` nor `ST_NOATIME`, and a
  canary read refreshed an atime that was already newer than its mtime). Every
  child of eight units (debug `W`, `B`, `S`, `R` and release `Wr`, `Br`, `Sr`,
  `Rr`) was backdated to 2026-12-01. `R1`, a no-op build: `W`, `B`, `S`, and
  `R` were all reused and not rewritten, and each one's newest child atime
  exceeded `T0`. `R2`, a build after editing `main.rs`: `W` and `S` reused and
  refreshed; `B` and `R` were rewritten, as the plan predicted. `R3`, a no-op
  check after one priming check: the check-mode units `Wc` and `Bc` and the
  build-script units `S` and `R` (Cargo created no check-specific build-script
  units) were reused and refreshed, while `W` and `B`, which a check does not
  consult, stayed backdated. `R4`, the negative control: all four release units
  kept the 2026-12-01 newest atime and no rewritten child, so the newest-child
  measure can report "not refreshed". Per child, the hash file (for example
  `lib-widget`), `dep-*`, and `output-*` children were refreshed;
  `invoked.timestamp` and the `.json` children stayed backdated, as predicted
  for files Cargo compares by mtime or does not read. A supplementary pass with
  `CARGO_INCREMENTAL=1` (the host sets `0`, behind a compiler wrapper that
  refuses incremental builds, which the pass disabled) gave the same outcome.
  Impact: the D3 per-unit age rule is ratified on this evidence; the ADR and
  design §11.2 cite it.
- Observation: `EP-M0` re-confirmed the layout facts. `L1`: a plain build
  writes `build/<pkg>/<16-hex>/fingerprint/` and no `.fingerprint` or `deps`.
  `L2`: `libwidget-<H>.rlib` carries its unit directory's hash. `L3`: every
  `fingerprint/` entry is a regular file. `L4`: the `--target` triple directory
  holds `CACHEDIR.TAG`, no `.rustc_info.json`, and no lock files, and its
  `debug/` holds the three locks. `L5`: `--target-dir target/nested` writes
  `.rustc_info.json`. `L6`: Cargo 1.94.1, then 1.96.0, then 1.100.1 in one
  target leaves legacy `.fingerprint`, `deps`, and `build/<pkg>-<H>` entries
  beside per-unit `build/<pkg>/<H>` directories. `L7`: the only lock names are
  `.cargo-lock`, `.cargo-build-lock`, and `.cargo-artifact-lock`; Cargo 1.94.1
  created only `.cargo-lock`. `A1`: on this host `statvfs` and mountinfo agree
  for the worktree (XFS, `relatime`), `/tmp` (strict), and `/dev/shm`
  (`noatime`).
- Observation (2026-12-16, `EP-M7`): the mount ID from `/proc/self/fdinfo/<fd>`
  selected exactly one mountinfo entry on every mount tested (XFS, ext4, tmpfs,
  overlay, 9p, and stacked tmpfs mounts), agreeing with `statvfs`, while
  `st_dev` matched two entries for the `/data` XFS bind mount, two for `/` and
  for `/dev/shm`, and three for `/run/user`. No btrfs mount exists on the host.
  Impact: D13.
- Observation: two `EP-M0` runs were redone because of probe-script faults,
  not Cargo behaviour: the layout probe's second-copy step first ran in the
  wrong directory, and the first atime run classified the `R4` control against
  `T0 = 0`, which made every unit look rewritten although the raw output showed
  all release atimes still at the backdate. Both were corrected and rerun in
  fresh directories; only the corrected runs are cited.
- Observation: design §11 already uses "lease" for the per-group Cargo lock
  set (§11.4 table row "Profile mutation guard", §11.6 "Proceed only while an
  acquired lease is held", "Hold a lease for one group attempt", §11.9 "Build
  exclusion" row), and roadmap 3.1.1 is titled "non-blocking profile mutation
  leases". ADR 002's build-tree lease is a different mechanism with a different
  scope. Impact: D11; `INV-TERMS`.
- Observation: the §11.9 combinatorial-coverage dimension "lease state" is
  also the profile guard. `docs/design/combined-sweep-cases.json`, which §11
  links as its contract, gives the concurrency cases
  `build-starts-after-planning`, `unknown-lock-protocol`, and `cancelled-group`
  a `lease_state` of `busy`, `unsupported`, and `acquired` (the §11.6
  profile-guard results), and the last expects
  `release-lease-and-report-partial-work-without-rollback`. Roadmap 4.2.1
  ("pairwise … lease … coverage", linking §11.9) and roadmap 4.2.2
  ("cancellation releases leases") inherit that meaning. The JSON is owned by
  roadmap 1.1.2 and the roadmap tasks by their own plans, so none is edited
  here. Impact: D11 classification and bridging sentence; `EP-M3`;
  `L-NO-WEAKEN`.
- Observation: design §11.6 cites a Cargo 1.99.1 experiment; the host now has
  Cargo 1.100.1. The §11.6 sentence remains a true historical record and is
  kept. Impact: none.
- Observation: `leta grep` locates the cited symbols in this worktree:
  `LockProbe` (`rust_cleanup/cargo_locks.py:51`), `reclaim_unit`
  (`rust_cleanup/lease_identity.py:219`), `lease_units`
  (`rust_cleanup/lease_identity.py:250`), `LeaseRegistry.inspect`
  (`rust_cleanup/lease_registry.py:113`), `LeaseRegistry.try_exclusive`
  (`rust_cleanup/lease_registry.py:189`), `LeaseGuard.try_exclusive`
  (`rust_cleanup/reclaim.py:125`), `Reclaimer._delete_candidate`
  (`rust_cleanup/reclamation.py:228`), `_CleanupSweep._process_filesystem`
  (`rust_cleanup/sweep.py:337`), and the launcher's `_acquire_all`
  (`rust_cleanup/lease_launcher.py:101`). `sem blame` shows every ADR 001
  section unchanged since import commit `c4674135`. Impact: citations in D5.

## Decision log

- D1 (scope). The plan delivers the 1.1.1 success criterion and the minimal
  consistent edits it forces, and nothing that belongs to later tasks. The
  archived over-scoped plan is design input: its semantic decisions on layouts,
  preservation, atime, lock admission, and lease composition are reused (D2 to
  D5, D7); its gate apparatus (task 1.2.3, eleven edited success criteria, gate
  lists, fragment maps, `check_gates.py`, roadmap-tagged scenarios) is dropped.
  Rationale: owner decision. Date/Author: 2026-12-13, planner.
- D2 (supported profile shapes and nested-root discriminator). Within an
  accepted target root `T`, a *direct profile* is `T/<profile>` and a
  *target-specific profile* is `T/<intermediate>/<profile>`; `<profile>` may be
  any name, including custom profiles. A profile must be a real directory (not
  a symbolic link) on `T`'s device and contain, on the same device, a real
  `.fingerprint` directory, a real `build` directory holding at least one
  per-unit group (D3), or both. `<intermediate>` is admitted only if it is a
  real same-device directory that is not itself a profile, holds no
  `.rustc_info.json`, and has at least one profile child; `CACHEDIR.TAG` is
  permitted, because Cargo writes it into every `--target` triple directory.
  Intermediate names are not matched against a triple grammar, because custom
  target-spec outputs are named after the JSON file's stem. Any entry of `T`
  holding `.rustc_info.json` is a *nested target root* (for example
  `target/rust-analyzer`, used through `--target-dir`); it and everything
  beneath it are preserved and not recursed into for partial cleanup. A
  separate build directory (`build.build-dir` or `CARGO_BUILD_BUILD_DIR`) and
  fingerprint directories at any other depth are unsupported and preserved.
  Rationale: design §11.2 requires "structurally verified" profiles; the
  observed markers make the check structural rather than name-based. Rejected:
  treating any `CACHEDIR.TAG` holder as a nested root (rejects every
  cross-compiled profile).
- D3 (both Cargo group layouts; requires approval). The first release recognizes
  the legacy layout, the per-unit layout, and mixed profiles holding both. A
  per-unit group is `P/build/<pkg>/<H>/` where `<H>` is exactly 16 ASCII
  hexadecimal characters, containing a real `fingerprint/` directory with at
  least one regular file; recognized members are `fingerprint`, `out`, and
  `run`, and a unit directory with any other entry is unknown and preserved.
  Age is the newest atime among the immediate children of `fingerprint/`, as in
  cargo-sweep; a child that Cargo does not read, such as `invoked.timestamp`,
  need not be refreshed for the rule to hold. This age rule is ratified only on
  the evidence of `EP-M0` probes `R1`–`R4` (for every reused unit, the newest
  fingerprint child atime is refreshed by a no-op build, an incremental build,
  and a no-op check, on a strict-atime filesystem, with a negative control
  showing an untouched unit's newest child atime stays backdated); the ADR and
  §11.2 cite that probe (Cargo version, date, and outcome) as the basis of the
  rule. On a no-go the plan is `BLOCKED` and D3 is escalated; the fall-back
  options to present are legacy-only scope or a different per-unit age signal.
  Removal order is `out` and `run`, then `fingerprint`, then the emptied `<H>`
  directory; `P/build`, `P/build/<pkg>`, uplifted unhashed outputs,
  `incremental`, and `examples` are preserved. A legacy group is exactly design
  §11.2's existing definition, with only `build/<name>-<H>` entries joining it.
  In a mixed profile every group belongs to exactly one layout by grammar; an
  ambiguous `build` child is preserved; hashes never join across layouts.
  cargo-sweep 0.8.0 has no rule for the per-unit layout, so the ADR constrains
  roadmap 1.2.2 and 2.1.2 to compare it against these restated semantics rather
  than against upstream output. Rationale: stable Cargo 1.100.1 writes only the
  per-unit layout by default (Surprises). Rejected: legacy-only scope, because
  the ADR would then ratify a feature that reclaims nothing under the host's
  current default Cargo. Never call the per-unit layout "unstable".
- D4 (cumulative profile-lock admission rule). The cleaner does not invoke
  Cargo (design §1) and cannot know which toolchain will next write a profile;
  the lock files present record past writers only. A certified-protocol row
  names a Cargo version range, the writer command classes witnessed, the
  layouts written, and every lock name that population may create or take in a
  profile. The guard holds one *cumulative exclusion set* `E`; admitting a row
  requires real-Cargo evidence that holding the enlarged set excludes every
  writer of every admitted row, so admitting rows can enlarge `E`, never shrink
  it. At runtime the guard opens only existing regular lock files and returns
  `acquired` only if every lock in `E` exists and is acquired; a missing lock of
  `E`, or a lock name no admitted row lists, gives `unsupported`. Consequence:
  once a Cargo 1.96.0-or-later row is admitted, a profile last written only by
  Cargo 1.94.1 is preserved by partial cleanup. Writers outside every admitted
  population fall to the fresh process inspection §11.6 already requires. The
  matrix itself is roadmap 1.2.1's deliverable, recorded in design §11.6; at
  acceptance no row is certified, so the guard cannot return `acquired` until
  1.2.1 lands. Adding or narrowing a row does not amend ADR 001; changing the
  rule does. This retires the ADR's "Before acceptance, record the … matrix"
  precondition. Rejected: per-row exclusion sets chosen at runtime (unsound
  across versions); delaying acceptance until 1.2.1 (inverts the roadmap order).
- D5 (composition with ADR 002 build-tree leases; requires approval). Partial
  cleanup is a new consumer of the ADR 002 exclusive build-tree lease on
  retained trees. Throughout, "lease" means the build-tree lease and "profile
  guard" the per-group Cargo lock set (D11). Every rule is scoped per *(reclaim
  unit, filesystem plan)* pair, because design §11.5 and
  `_CleanupSweep._process_filesystem` carry out one filesystem plan at a time
  and `lease_identity.reclaim_unit` ignores devices. A reclaim unit is the
  outermost ancestor of a candidate named `target` or holding
  `.rustc_info.json` or `CACHEDIR.TAG` (`reclaim_unit`,
  `rust_cleanup/lease_identity.py:219`), so one unit can contain several
  retained targets (for example several targets beneath one outer directory
  that holds `CACHEDIR.TAG`). A nested `target/rust-analyzer/` root is not such
  a case: discovery stops descending once it accepts a target, and D2 preserves
  nested roots.
  - Unit-wide scope, a deliberate narrowing of R5 (design §11.1, applied in
    §11.5: "active or uncertain build ownership … do not" permit planning).
    R5 vetoes partial cleanup per *target*. Under D5 the planning-time
    veto, the once-per-plan acquisition, and the batch apply to the whole
    reclaim unit: a lease held on any target of the unit, or an unknown lease
    state, preserves the groups of every retained target in that unit for
    that filesystem plan, and one batch spans the unit's targets. This only
    removes candidates relative to a per-target reading, so it is permitted
    under `L-NO-WEAKEN`; it follows from ADR 002 leases being keyed by reclaim
    unit and from the constraint not to change `lease_identity`. The ADR
    Consequences and the §11.6 lease paragraph state it explicitly.
  - If planning records `lease-held` or `lease-unknown` for a retained
    target's reclaim unit, no groups of that unit are planned in that
    filesystem plan.
  - The artefact stage takes the unit's exclusive build-tree lease at most
    once per filesystem plan per invocation, non-blocking, through the same
    `LeaseGuard.try_exclusive` port whole-target reclamation uses (design
    §12.3). It never takes a reclaim unit that contains any planned
    whole-target operation in this filesystem plan: the *whole-target veto*.
    The veto is fixed when the plan is made and does not depend on whether the
    whole-target stage went on to attempt an acquisition at run time. On
    `lease-held` or `lease-unknown` every group of the unit in that plan is
    preserved for the invocation; there is no retry.
  - On success the unit's eligible groups in that plan run as one bounded
    batch, each group inside its own profile guard (D4), fresh process
    inspection, and member revalidation. Nesting: the build-tree lease is
    the outer exclusion, taken once per batch; the profile guard is the
    inner exclusion, taken and released per group attempt inside it. Both
    are acquired without waiting, so the cleaner never waits for an agent's
    build: a busy profile guard preserves that group and the batch moves to
    the next group. The order (build-tree lease, then Cargo locks) is the
    order a launched build takes them, because `rust-cleanup-lease` holds
    its lease before Cargo starts. The batch bounds are a maximum group
    count and a maximum hold time, checked only *between* groups. Every group
    taken from the unit's unit-batched sequence uses one slot of the group
    count whatever its outcome (deleted, busy, unsupported, invalidated, or
    failed), so which groups fall beyond the cap is fixed by the plan; a started
    group attempt runs to completion or failure, because abandoning a
    recursive delete would create the partly removed group §11.6 treats only as
    a reported failure. The build-tree lease is released before the next
    batch, so the sweep never holds two partial-cleanup build-tree leases at
    once.
  - Stated consequences: a `rust-cleanup-lease --no-wait` workload sharing the
    unit is refused while a batch holds it; a waiting launcher's added wait
    per invocation is at most `k × (maximum hold time + one group attempt)`,
    where `k` is the number of batches the sweep runs on units the launcher
    shares (at most one per shared unit per filesystem plan), and there is no
    unconditional ceiling because a group attempt has none; reclamation per
    unit and plan is capped at one batch per invocation, a lease-held unit
    contributes nothing that invocation, a lease on any one target of a
    multi-target reclaim unit withholds partial cleanup from all of the
    unit's targets, one whole-target operation planned in a shared unit (for
    example one stale target beside several retained ones) withholds partial
    cleanup from all of the unit's retained targets for that plan, busy or
    failed groups use up batch slots and so lower what one batch reclaims, and
    on a fleet where agents build continuously under the launcher partial
    reclamation may approach zero.
  - Preview representation (design §11.8, R9). Because the planning-time
    lease veto, the whole-target veto, and the group-count cap (one slot per
    group taken, whatever its outcome) are deterministic given planning-time
    state, a preview must not label as planned a group the real run would
    deterministically not attempt. A preview counts as preserved, not planned:
    groups of a unit recorded `lease-held` or `lease-unknown` at planning;
    groups of a unit that contains any planned whole-target operation in that
    filesystem plan; and groups beyond the unit's group-count cap in that
    plan. It
    still cannot predict runtime acquisition failure, the hold-time cutoff,
    or which deletions satisfy recovery. The exact operation and outcome
    representation (reason codes and counters) is a constraint on roadmap
    1.1.2's contracts, named there.
  - Ordering within a filesystem plan: whole-target operations keep priority
    and existing order; reclaim units are ordered by the position of their
    first group in the §11.5 sort, and groups within a unit follow the §11.5
    sort (*unit-batched order*). This acknowledged departure from a strict
    global group order lets a younger eligible group in an earlier unit
    precede an older one in a later unit; safety is unchanged, because every
    removed group is TTL-eligible and fully guarded. Figure 2's node
    "Take next oldest group from retained targets" states the replaced
    strict order, so `EP-M4` relabels it "Take next group in unit-batched
    order" (B4 of round 3).
  - Later-task constraints, named only: numeric batch bounds and the preview
    representation above are fixed by roadmap 1.1.2; roadmap 3.2.1 and 4.1.1,
    which integrate group mutation into the normal-mode sweep and into
    pressure and critical recovery, take the build-tree lease as stated here;
    roadmap 4.2.2 measures hold time, overrun, and groups reclaimed per
    invocation under many-agent load. Roadmap 3.1.1 implements only the
    profile guard and does not take the build-tree lease. The default (D10)
    is not conditional on those measurements: if 4.2.2 shows a shortfall, the
    remedy is a future amendment of ADR 001, not a gate on roadmap 5.1.1.
    (Round 1 made 5.1.1's default enablement conditional on an undefined
    "reclaims too little" judgement, and round 2 asked the lease-wiring owner
    to review before 3.1.1; both are dropped because they could not be
    falsified, and the second named the wrong task.)
  - No lease state, registry format, lease identity, or launcher behaviour
    changes. Rejected: one acquisition per group (starves queued builders and
    maximizes `--no-wait` refusals); an invocation-wide once rule (one
    filesystem's batch would starve another's recovery); splitting reclaim
    units by device (changes `lease_identity` semantics, forbidden); aborting
    a group at the deadline.
- D6 (no renames). Keep the ADR filename and every §11 heading, including the
  word "proposed" in the §11 and §11.3 headings, because they are anchor
  targets. The §11 introduction states that the design is accepted and not yet
  implemented. Rationale: avoids breaking inbound links in documents this plan
  must not edit.
- D7 (how atime capability is established; superseded in part by D13: the
  `st_dev` matching key, every certification rule, the "no type is certified"
  rule, and the btrfs limitation are replaced; the classes, the cross-check,
  the duty-cycle bound, and preservation on disabled or unreadable evidence
  stand. The text below is the original decision, kept as history). Evaluate
  once per device holding a candidate fingerprint directory, without opening
  fingerprint contents. Match `os.stat(fingerprint_dir).st_dev` (as
  `major:minor`) against field 3 of `/proc/self/mountinfo`; every matching
  entry must agree on filesystem type and atime class, otherwise `unavailable`.
  Class from mountinfo options: `noatime` disabled, `relatime` coalesced,
  neither strict; from `os.statvfs(path).f_flag`: `ST_NOATIME` disabled,
  `ST_RELATIME` coalesced, neither strict. Results: `disabled` when both
  sources say disabled (preserve partial candidates); `coalesced` when both say
  coalesced and the type is certified for `relatime` (eligible at the inherited
  TTL, report carries a coalesced-confidence marker, warn once per filesystem
  when the effective TTL is under one day); `strict` when both say strict and
  the type is certified for `strictatime`; `unavailable` otherwise, including
  an uncertified type, disagreement, read errors, and no or conflicting matches
  (preserve partial candidates). Whole-target policy is unaffected. No type is
  certified at acceptance; the certified list lives in design §11.7 and is
  extended with real-filesystem evidence by roadmap 1.2.2 without amending the
  ADR. Atime is read from regular-file children of the fingerprint directory, so
  `nodiratime` is irrelevant. Stated limits, which the ADR "Access-time
  evidence" section and §11.7 must both carry:
  - Duty-cycle bound under `relatime`. Under `relatime` (the default on
    this host's XFS) the kernel updates atime on a read only when the old
    atime is not newer than mtime or ctime, or is more than 24 hours old.
    After the first read following a write, atime therefore does not move
    again for up to 24 hours however often the group is used. A group that
    agents use continuously but Cargo does not rewrite has a recorded age
    that cycles through [0, 24 h). With an effective TTL `T` below 24 hours
    it is eligible for up to 24 h − `T` of every 24 hours: about 22 hours a
    day at the inherited 2-hour normal default, about 23 h 50 min at the
    10-minute pressure default, and about 23 h 58 min at the 2-minute
    critical default (design §5 and §11.3). Consequence: hot dependency
    groups, the ones agents reuse most, are routinely eligible and pruned
    between builds, then rebuilt by the next build that needs them, after
    which the cycle restarts; on a certified `relatime` type the age signal
    for an unrewritten group is no stronger than "first read since the last
    rewrite". This is rebuild cost, not a safety failure: the build-tree
    lease (D5), the acquired profile guard (D4), fresh process inspection,
    and member revalidation still exclude every concurrent writer. The TTL is
    not silently lengthened; the coalesced-confidence marker and the
    once-per-filesystem warning make the effect visible. Constraint named on
    roadmap 1.2.2: this bound is the decisive input to its decision whether
    to certify any filesystem type for the `relatime` class; until a type is
    certified, `relatime` evidence is `unavailable` and partial candidates
    are preserved, so the bound costs nothing at acceptance.
  - btrfs. The D7 matching key compares `st_dev` with mountinfo field 3. On
    btrfs, files in a subvolume report an anonymous `st_dev` that never
    matches any mountinfo entry, so the result is always `unavailable`,
    which preserves every partial candidate on btrfs (btrfs is also not a
    certified type, so certification by 1.2.2 cannot change this without a
    new matching key). This is accepted as a conservative limitation, not a
    defect; a different matching key would be an ADR amendment.
  Rejected: `statvfs` flags plus a type allowlist (cannot tell `strictatime`
  from unreported flags); a read-then-stat canary (refreshes the evidence being
  measured).
- D8 (status reconciliation outside §11 and the roadmap). Two index lines state
  ADR 001's status as a label: `docs/developers-guide.md` line 6 ("proposed ADR
  001") and `docs/contents.md` lines 34–35 ("Proposed ADR 001 … records the
  proposed shared-inventory design"). They change in the acceptance commit,
  because an accepted ADR labelled "proposed" is a false statement that
  AGENTS.md requires to be corrected. Lines that describe the *feature* as
  proposed or not yet available (`docs/users-guide.md` lines 11–12,
  `docs/v0-1-0-migration-guide.md` line 27, design-doc header line 3 and §1
  lines 38–40, roadmap lines 4 and 60–71) remain true and are not edited.
  Rationale: minimal consistency; this is the only extension beyond §11 and the
  roadmap, and it is two label edits.
- D9 (verification for a documentation-only change). Add no pytest files and no
  committed scripts. AGENTS.md requires unit and behavioural tests for new
  functionality and behaviour changes; this work changes neither. Verification
  is a per-element reading checklist against the success criterion, focused
  `grep` checks with base-revision red runs, an uncommitted scratchpad link
  check with a seeded negative control, the `EP-M0` real-Cargo probes, and the
  full gates.
- D10 (default operation; superseded in part by D15: the artefact TTL is no
  longer inherited). The completed feature's default is both strategies
  enabled, with `[cleanup.artefacts] enabled = false` and `--no-artefacts` as
  opt-outs (design §11.3); development previews may stay opt-in until roadmap
  5.1.1. The ADR restates this; it is already the requested direction. The
  default is unconditional: no later measurement gates it (D5), and any change
  to it requires amending ADR 001.
- D11 (one word per mechanism). In design §11 and the ADR, "profile guard"
  means the per-group Cargo lock set of §11.6 and D4, and "build-tree lease"
  means the ADR 002 lease on a reclaim unit taken per batch (D5). The bare word
  "lease" is not used for either. Existing §11 text that uses "lease" for the
  profile guard is qualified in place, inside §11 and without renaming any
  heading: the §11.4 table row "Profile mutation guard", the §11.6 sentences
  "Proceed only while an acquired lease is held", "if the complete lease cannot
  be obtained", and "Hold a lease for one group attempt", the §11.9 "Build
  exclusion" row, and the §11.9 "lease state" coverage dimension, which becomes
  "profile guard state" (all `EP-M3`); then the §11.6 sentence "a lease does
  not prove protection against arbitrary non-cooperating writers", which names
  both mechanisms, and a new §11.9 coverage dimension "build-tree lease state"
  listed beside "profile guard state" (both `EP-M4`). Each use is classified by
  what it guards, not by its word: the §11.9 "lease state" dimension is the
  profile guard, because the linked contract file gives `lease_state` the §11.6
  results `busy`, `unsupported`, and `acquired`; it is therefore qualified as
  the profile guard and keeps every value, and the build-tree lease dimension
  is added rather than substituted. Uses of "lease" for the profile guard in
  artefacts this task may not edit are classified too: roadmap 3.1.1's "profile
  mutation leases", roadmap 4.2.1's "lease" coverage, roadmap 4.2.2's
  "cancellation releases leases", and the contract file's `lease_state` field
  and `release-lease-and-report-partial-work-without-rollback` outcome all mean
  the profile guard. §11.6 gains one bridging sentence (`EP-M3`) that maps each
  of these to the profile guard and its `acquired`, `busy`, and `unsupported`
  results and names roadmap 1.1.2, which owns the contract file, as the task
  that decides whether to rename the field. None of those texts is edited (D1);
  roadmap 4.2.1 reaches the new build-tree lease dimension through its existing
  link to §11.9. Rationale: without this, §11.6 would say a lease is held for
  one group and for a batch, and a relabel of the §11.9 dimension would drop
  profile-guard state from the pairwise coverage that 4.2.1 consumes. Rejected:
  renaming roadmap 3.1.1 (edits a later task, out of scope); leaving the
  profile guard called a lease and calling ADR 002's lease something else
  (contradicts ADR 002 and design §12).

- D12 (`L-NO-WEAKEN` reading, recorded at `EP-M6`, 2026-12-16). The whole §11
  diff was read against the base guards. §11.2: every base bullet is kept, one
  bullet is added, and the final paragraph is replaced by D2's rules, which add
  structural checks and preserved cases (nested target roots) and extend
  recognition only to the per-unit layout under the same conservative grammar
  (D3). §11.5: recovery and order text is only added to. §11.6: "proceed only
  while the acquired profile guard is held" and the open-without-creating,
  release-on-incomplete, and never-wait rules are kept; D4 narrows (a missing
  or unlisted lock gives `unsupported`); R5's veto is widened from the target
  to the reclaim unit, which only removes candidates. §11.7: preservation on
  disabled or unavailable atime is kept; the new `unavailable` cases (an
  uncertified type, disagreeing sources, btrfs) add preserved cases and no TTL
  is lengthened. §11.8: a preview now counts withheld groups as preserved, not
  planned. §11.4: the "Profile mutation guard" cell keeps both "supported" and
  "released after the group attempt". §11.9: "profile guard state" keeps the
  meaning and values of the old "lease state", and "build-tree lease state" is
  added beside it; the "Build exclusion" cell keeps its claim. The §11.6
  bridging sentence changes no rule. No guard was weakened. Limit: prose
  semantics cannot be machine-checked; roadmap 1.1.2 and 2.1.2 turn these rules
  into executable contracts.

- D13 (owner decision, 2026-12-16, after the pull request review: scan roots
  decide). rust-cleanup is a public tool, so the question is how users tell it
  which filesystems to clean, not which filesystems it may run on. The owner
  chose "scan roots only": whatever `[scan].roots` covers, or the roots given
  on the command line, gets both whole-target and partial cleanup, with the one
  global switch `[cleanup.artefacts] enabled` (and `--artefacts` or
  `--no-artefacts`) and no per-filesystem setting. The proposed keys `enabled`
  and `stale_after` and their switches are unchanged.
  - Per-filesystem-type certification is removed everywhere: the rule that no
    type is certified so that all is preserved until roadmap 1.2.2, the
    `relatime` certification decision, and the roadmap 1.2.2 criterion added in
    the first review round. Certification of Cargo lock-protocol rows (roadmap
    1.2.1, D4) is a separate matter and stays.
  - Detection stays as a safety check, not an approval list. Strict and
    coalesced (`relatime`) mounts are both eligible; the coalesced-confidence
    marker stays; the sub-day TTL warning is removed by D15. Disabled,
    unreadable, conflicting, or unmatched evidence preserves partial candidates,
    and the run says which mount and why, in terms a user can act on.
  - The lookup key changes from `st_dev` against mountinfo field 3 to the mount
    ID in `/proc/self/fdinfo/<fd>` of the opened fingerprint directory against
    mountinfo field 1, with exactly one match required and the `os.fstatvfs`
    cross-check kept. Evidence: on the planning host's XFS, ext4, tmpfs,
    overlay, and 9p mounts the ID selects exactly one entry and agrees with
    `statvfs`, including bind mounts where `st_dev` matched two or three
    entries, so D7's "every matching entry must agree" rule could have failed
    spuriously. The host has no btrfs mount, so btrfs is unverified and roadmap
    1.2.2 tests it. The btrfs limitation no longer applies. Caveats: mount IDs
    can be reused after an unmount, so a lookup should be made fresh per sweep
    and not cached across sweeps; `statx` with `STATX_MNT_ID` (Linux 5.8) would
    avoid `/proc`, but Python 3.14 has no binding, so it is a possible later
    refinement.
  - The `relatime` consequence was stated plainly here, with a longer
    `stale_after` as the remedy and the inherited-TTL default left unchanged.
    D15 supersedes that: the age is whole days and no longer inherited, so the
    22-hours-a-day figure, the remedy, and the sub-day warning are gone.
  - Roadmap 1.2.2 now records evidence that detection and selection behave
    correctly on the common Linux filesystems and access-time modes, including
    btrfs and bind mounts. That evidence tests the feature and does not decide
    where users may run it.
  - Host-specific reasoning in the ADR is reworded for a public audience.
  - `L-NO-WEAKEN`: base §11.7 already preserved where support is "known disabled
    or cannot be established"; that is kept. The "uncertified type" preservation
    was added by this plan, not by the base, and is removed on the owner's
    authority; no base guard is weakened, and the rules on build-tree leases,
    profile guards, and revalidation are unchanged. This supersedes D7 in part
    and the §11.7 sentences of the D12 reading.

- D14 (owner decision, 2026-12-16, Cyclopts and XDG config). The owner said to
  use Cyclopts and the XDG config directory for configuration. The ADR's
  Default operation section and design §11.3 state that the partial-cleanup
  settings live in the existing `$XDG_CONFIG_HOME/rust-cleanup/config.toml`,
  falling back to `~/.config`; that `--artefacts`, `--no-artefacts`, and
  `--artefact-stale-after` are defined through Cyclopts; and that precedence
  stays command line, then file, then defaults. Moving the existing
  `rust-cleanup` command from argparse to Cyclopts is separate code work on its
  own branch and is not described as done.
- D15 (owner decision, 2026-12-16, artefact age is whole days). Under
  `relatime` the kernel refreshes atime about once a day, so a shorter limit
  cannot be trusted. cargo-sweep 0.8.0 also takes only whole days
  (`--time DAYS`) and has no default; its source does not say why, and no
  reason is claimed. The owner said: "If days is all you get, then that's what
  we have to deal with". This overrides the lead's earlier instruction not to
  change the inherited-TTL default. The details below are the lead's reading of
  that decision, recorded as the lead's so the owner can correct them:
  1. `[cleanup.artefacts] stale_after` and `--artefact-stale-after` accept only
     a positive whole number of days, such as `2d`. Shorter units are a
     configuration error that explains why.
  2. The default is `2d`. `1d` is allowed; under `relatime` an artefact in daily
     use can briefly pass one day before its next read refreshes it.
  3. The one value applies in normal, pressure, and critical modes; nothing is
     inherited from the modes' `stale_after`. Whole-target cleanup keeps its own
     2-hour, 10-minute, and 2-minute limits. The cost is that partial cleanup
     does not free artefacts used within the limit, even when the disk is nearly
     full.
  4. Whether partial cleanup is on by default does not change (D10).
  - Supersedes: the D13 statement that the inherited-TTL default is unchanged,
    the D13 remedy "a longer `stale_after`", the D13 sub-day warning, the 22 h a
    day duty-cycle consequence in D7, D13, `EP-M2` item 2, ADR item 8, the BDD
    scenario, and the risk entry, the D10 reading that the artefact TTL follows
    the mode, and the "inherited TTL" wording of ADR item 1 and the Status
    summary. The relatime kernel rule and the [0, 24 h) cycle stand.
  - Contract files: the TOML is edited, as the lead directed, because it
    showed inheritance. `docs/design/combined-sweep-cases.json` is not edited:
    it is a proposed vector file that no test or script reads, and roadmap 1.1.2
    owns it, so roadmap 1.1.2's success criterion now names the cases to rewrite
    (all five `ttl_cases`, whose expected TTL equals the mode TTL, and the
    `age_cases` `recent`, `at-cutoff`, `older`, `future`, and `empty-fingerprint`,
    whose `ttl_seconds` is below one day; `explicit-seven-days` stands). No
    contradiction is left unrecorded.
  - Roadmap: R3 and tasks 1.1.2, 2.2.1, 4.1.2, and the section 5 and 6 ideas
    drop "inherited"; the section 2.2 heading becomes "Make artefact retention
    and disjoint plans inspectable" (no link targets it).
  - Budget: the lead raised the documentation limit to 600 lines and 6 files.

## Outcomes & retrospective

Delivered on 2026-12-16: all of `EP-M0` to `EP-M8`, with no deviation from the
plan's decisions. The documentation limit was reached once, on 2026-12-17, after
`main` was merged: churn rose to 624 lines against a limit of 600. Hosted
review reported it, and the lead then raised the limit to 660.

- Result: ADR 001 is accepted. Its `## Status` section opens with the line
  `Accepted (2026-12-16).`; named sections state the supported compatibility
  scope, orphan and unknown preservation, access-time evidence (including the
  `relatime` duty-cycle bound and its remedies, the mount-ID lookup, and the
  2026-12-16 probe behind the per-unit age rule), the profile mutation guard,
  composition with build-tree leases, the default operation, and the deferred
  scope. Design §11 carries the matching detail, roadmap 1.1.1 is ticked, and
  the two index labels are corrected. No code, configuration, guide, ADR 002,
  or design §12 changed.
- Evidence: the `EP-M0` probes gave go on `R1`, `R2`, and `R3` with `R4` valid,
  so the D3 per-unit age rule stood and no escalation arose. `INV-STATUS`,
  `INV-SECTIONS`, `INV-FIGURE2`, `INV-S12-UNCHANGED`, and `INV-NO-CODE` went
  from their red base values to green (after `EP-M8`, `INV-NO-CODE` lists the
  proposed TOML, an intended D15 change); `TERMS` printed 7, 7, 7, 1, 0, 0
  unqualified at the base, after `EP-M1`, `EP-M2`, `EP-M3`, `EP-M4`, and
  `EP-M5`; the anchor check printed `0 broken` throughout. That first script
  skipped missing targets and subdirectories; see the 2026-12-16 review round in
  `Revision note` for the corrected script, which also prints `0 broken`.
- Rework (`EP-M7`, D13): after the pull request review the owner replaced
  per-filesystem-type certification with "scan roots decide". Partial cleanup
  applies under the scan roots with one global switch; strict and coalesced
  mounts are eligible; disabled, unreadable, or conflicting evidence still
  preserves and is reported; the mount is found by mount ID, which removes the
  btrfs limitation but leaves btrfs unverified until roadmap 1.2.2; the
  `relatime` consequence and its remedies are stated. The original
  certification text above is history.
- Budget: documentation churn ended at 600 of 600 lines across 6 files after
  `EP-M8` (it was 496 of 500 across 5 after `EP-M7`; the lead raised the limit
  and the file count for D15, and the edits were trimmed to fit); code and
  configuration churn 0.
- Rework (`EP-M8`, D14, D15): the owner made artefact age whole days with a
  `2d` default, independent of the mode, and asked for Cyclopts and the XDG
  config directory. The inherited TTL, the sub-day warning, and the
  22-hours-a-day consequence are gone; the TOML is updated;
  `combined-sweep-cases.json` is left for roadmap 1.1.2, which names the cases
  to rewrite, and no test reads it.
- Owed: the local CodeRabbit review (`coderabbit review --agent` reports
  `reauthentication_required`; re-authenticate with `coderabbit auth login` and
  rerun it from the worktree).
- Lessons: the probe needs a driver script that computes the negative control
  against a snapshot of child mtimes rather than a `T0`; the host sets
  `CARGO_INCREMENTAL=0` behind a compiler wrapper that refuses incremental
  builds, so a truly incremental pass must disable the wrapper; `make fmt`
  reflows this plan, so run it before the first plan commit; linking in-page
  anchors (`#121-...`) is checked by markdownlint but not by the cross-file
  anchor check.

## Context and orientation

Inspected base: `origin/main` = `7879c7dd8530dbf774989de9e8ee6bd2950d29b1`
("Document the tool's API and first-sweep behaviour in the users' guide
(#55)"). The worktree branch `roadmap-1-1-1` sits at the same commit with only
this plan untracked. Line numbers below refer to that revision; relocate with
`grep -n '<text>' <file>`.

Files this plan edits:

- `docs/adr-001-combined-target-and-artefact-cleanup.md` (97 lines): sections
  Status ("Proposed."), Date, Context and problem statement, Decision drivers,
  Options considered (Table 1), Proposed direction, Outstanding decisions,
  Consequences, and footnote `[^upstream]`.
- `docs/design-doc.md` (932 lines): header lines 1–14 (`Updated: 2026-12-10`);
  §11 starts at line 457 with subsections 11.1 requirements R1–R10, 11.2
  cargo-sweep reference and compatibility boundary, 11.3 retention policy, 11.4
  shared inventory (Figure 2, a Mermaid flowchart), 11.5 disjoint planning and
  common recovery, 11.6 concurrent-build guards, 11.7 access-time and resource
  limits, 11.8 reporting, 11.9 verification gates, 11.10 deferred scope. §12
  (implemented leases) follows and is not edited.
- `docs/roadmap.md`: line 8 "ADR 001 … is proposed; ratification and
  compatibility evidence are delivery gates"; task 1.1.1 at line 52.
- `docs/contents.md` lines 34–35; `docs/developers-guide.md` line 6 (D8).

Code the documents describe (read, not edited): `rust_cleanup/cargo_locks.py`
(`LockProbe`, which observes and releases Cargo locks),
`rust_cleanup/reclaim.py` (`LeaseInspector.inspect`,
`LeaseGuard.try_exclusive`), `rust_cleanup/reclamation.py`
(`Reclaimer._delete_candidate`, the whole-target use of the exclusive lease),
`rust_cleanup/sweep.py` (`_CleanupSweep._process_filesystem`, one filesystem
plan at a time), `rust_cleanup/lease_identity.py` (`reclaim_unit`, the
outermost ancestor named `target` or holding `.rustc_info.json` or
`CACHEDIR.TAG`; `lease_units`), and `rust_cleanup/lease_registry.py`
(`LeaseRegistry.inspect`, read-only; `LeaseRegistry.try_exclusive`, `LOCK_EX`
without waiting).

Gates (Makefile at base): `make all` runs
`check-python-sources build check-fmt lint typecheck test` then `make spelling`;
`make check-fmt` includes mdtablefix 0.6.1 for Markdown tables;
`make markdownlint` runs markdownlint-cli2 over `**/*.md` and then
`make spelling` (typos-config-builder, en-GB-oxendict, scope `all`);
`make nixie` validates Mermaid diagrams; `make fmt` applies Ruff and
mdtablefix. No test reads `docs/` (checked with
`grep -rl 'adr-001\|roadmap.md\|design-doc' tests scripts rust_cleanup`, no
output).

Tools: host Cargo 1.100.1; rustup toolchains `stable-2026-03-26` (Cargo 1.94.1)
and `stable-2026-05-28` (Cargo 1.96.0) are installed. `leta` resolves symbols
in this worktree; `sem blame` works on Markdown headings.

Budget survey: no completed ExecPlan exists in this repository
(`docs/execplans/` is absent on `origin/main`). The only comparable history is
the archived over-scoped plan for this same task, whose three budget increases
were all reviewer-added later-task gate scope (see `Tolerances`). That scope is
excluded here, so the estimates start from its ADR and §11 figures less gate
text.

Signposts for the implementer (read before starting):

- `docs/roadmap.md` §1.1 and task 1.1.1.
- `docs/adr-001-combined-target-and-artefact-cleanup.md` (whole file).
- `docs/adr-002-process-lifetime-build-tree-leases.md` (decision outcome and
  consequences).
- `docs/design-doc.md` §§1, 6, 8, 11 (all, including Figure 2), 12.1, 12.3,
  12.5.
- The archived plan's `Artefacts and notes` section (kept in a scratch directory
  outside the repository) for the per-unit directory and fingerprint-child
  listings that `EP-M0` re-confirms, and Linux `mount(8)` on `relatime` for
  D7's duty-cycle bound.
- `docs/documentation-style-guide.md` sections "Spelling", "Markdown rules",
  "Architectural decision records (ADRs)" (required and conditional sections,
  template), and "Roadmap task writing guidelines".
- `AGENTS.md` "Change quality and committing", "Markdown guidance",
  "Spelling".
- Skills: `execplans` (this plan's format), `arch-decision-records` (ADR
  acceptance), `tech-design-doc` (design §11 edits), `en-gb-oxendict` (prose),
  `leta` (symbol citations), `sem` (history of ADR and design sections), the
  worktree-discipline skill, `commit-message` (commits), `python-router` then
  `python-errors-and-logging` only if the `EP-M0` atime probe snippet needs
  adjusting, `rebase` if `origin/main` moves.

## Conformance basis

Upstream artefacts at base `7879c7d`:

- Roadmap `docs/roadmap.md`, task 1.1.1 and step 1.1 (no Terms of Reference
  document exists in this repository).
- Technical design `docs/design-doc.md` §11, requirements R1–R10 (§11.1), and
  §12 (implemented leases).
- ADR 001 (Proposed, dated 2026-11-12); ADR 002 (Accepted).
- Governing standards: `AGENTS.md`, `docs/documentation-style-guide.md`.

Requirements derived from the success criterion:

- `REQ-ACCEPTED`: ADR 001 has status `Accepted` with date and summary, no
  "Outstanding decisions" section, and required sections in order.
- `REQ-SHAPES`: the ADR identifies the supported profile shapes and group
  layouts (D2, D3).
- `REQ-PRESERVE`: the ADR states that orphan hashes, unknown names, ambiguous
  entries, unsupported layouts, and uncertain guards are preserved (D2–D4).
- `REQ-ATIME`: the ADR states atime limitations and how capability is
  established (D7).
- `REQ-DEFAULT`: the ADR states default combined operation and its opt-outs
  (D10).
- `REQ-DEFERRED`: the ADR states the explicit deferred scope (§11.10 plus
  nested target roots).
- `REQ-CONSISTENT`: design §11, the roadmap, and the two index labels agree
  with the accepted ADR (D6, D8), and no guard is weakened.

Gaps at base:

- `GAP-OUTSTANDING`: ADR "Outstanding decisions" names three open items (lock
  matrix, profile layouts, atime capability).
- `GAP-LAYOUT`: §11.2 does not mention Cargo's per-unit layout, the
  target-specific intermediate check, or nested target roots.
- `GAP-LEASE`: §11 predates ADR 002 and does not say how partial cleanup uses
  the build-tree lease.
- `GAP-TERMS`: §§11.4, 11.6, and 11.9 call the per-group profile guard a
  "lease" (seven unqualified uses), which would collide with the ADR 002
  build-tree lease once `GAP-LEASE` is closed.
- `GAP-FIGURE`: Figure 2's node
  `Groups[Take next oldest group from retained targets]` states the strict
  global order that D5 replaces.

Trace links:

```plaintext
1.1.1 -> REQ-SHAPES -> OBL-ATIME-REFRESH -> EP-M0 R0-R4 -> D3 age rule -> §11.2, ADR "Access-time evidence"
1.1.1 -> REQ-SHAPES, REQ-PRESERVE -> GAP-LAYOUT -> D2, D3 -> EP-M1 -> §11.2, §11.10 -> ADR "Supported compatibility scope"
1.1.1 -> REQ-ATIME -> GAP-OUTSTANDING -> D7, D13 (relatime duty cycle, mount ID) -> EP-M2 -> §11.7
  -> ADR "Access-time evidence"; constraint on 1.2.2
1.1.1 -> REQ-PRESERVE -> GAP-OUTSTANDING -> D4 -> EP-M3 -> design §11.6 -> ADR "Profile mutation guard"
REQ-CONSISTENT -> GAP-TERMS -> D11 -> EP-M3 (§§11.4, 11.6, 11.9 profile guard;
  §11.6 bridging sentence: 3.1.1, 4.2.1, 4.2.2, contract lease_state -> profile guard; 1.1.2)
  -> EP-M4 (§11.6 both mechanisms; §11.9 adds build-tree lease state) -> INV-TERMS, L-NO-WEAKEN
R5, R6 -> REQ-CONSISTENT -> GAP-LEASE -> D5 (unit-wide veto, nesting) -> EP-M4 -> §11.5, §11.6
  -> ADR lease section, Consequences
REQ-CONSISTENT -> GAP-FIGURE -> D5 (unit-batched order) -> EP-M4 -> Figure 2 node -> INV-FIGURE2
R9 -> REQ-CONSISTENT -> GAP-LEASE -> D5 preview -> EP-M4 -> §11.8 -> ADR lease section; constraint on 1.1.2
1.1.1 -> REQ-ACCEPTED, REQ-DEFAULT, REQ-DEFERRED -> D8, D10 -> EP-M5 -> ADR, roadmap, contents, dev guide
```

## Verification plan

This change edits prose only. It introduces no executable invariant, so no
property test, model check, or proof applies (D9). The obligations are
documentary and are discharged by focused, falsifiable checks.

### Abstract model

The documentation set is a collection of claims. The model state is, for each
in-scope file, the set of statements about ADR 001's status and about each
success-criterion element. The required end state: the ADR asserts each element
once under a named section; §11 asserts the same rule in detail; no in-scope
file asserts a contradicting status or rule; every intra-repository link
resolves.

### Invariants and lemmas

- `INV-STATUS` (`REQ-ACCEPTED`, `REQ-CONSISTENT`): the first non-blank line
  after the ADR's `## Status` heading is exactly `Accepted (2026-12-16).`,
  followed by the summary; no file states ADR 001 is proposed.
- `INV-SECTIONS` (`REQ-ACCEPTED`): the ADR's first three `##` headings are
  Status, Date, Context and problem statement; there is no "Outstanding
  decisions" heading; there is a "Decision outcome" heading.
- `INV-ELEMENTS` (`REQ-SHAPES` to `REQ-DEFERRED`): each of the five
  success-criterion elements, plus lease composition, is stated under a named
  ADR section and its rule matches the corresponding §11 subsection; Figure 2
  agrees with §11.5; the ADR and §11 use "profile guard" and "build-tree lease"
  as D11 defines them.
- `INV-ANCHORS` (`REQ-CONSISTENT`): every Markdown link to a `.md` file or
  fragment in `docs/`, including subdirectories, resolves relative to its
  source document to an existing file and heading; a missing file or fragment
  is broken.
- `INV-TERMS` (`REQ-CONSISTENT`, D11): in design §11 every occurrence of
  the word "lease" or "leases" (not counting the hyphenated state names
  `lease-held` and `lease-unknown`) is immediately preceded by "build-tree",
  except the single §11.6 bridging sentence, which names roadmaps 3.1.1, 4.2.1,
  4.2.2, and 1.1.2 and maps their "lease" wording and the contract file's
  `lease_state` to the profile guard. The §11.9 coverage paragraph lists both
  "profile guard state" and "build-tree lease state".
- `INV-FIGURE2` (`REQ-CONSISTENT`, D5): Figure 2 no longer contains
  "Take next oldest group" and contains "Take next group in unit-batched
  order", matching the §11.5 ordering text.
- `INV-NO-CODE` (Constraints):
  `git diff origin/main --stat -- rust_cleanup tests scripts examples .github
  pyproject.toml uv.lock Makefile
  docs/adr-002-process-lifetime-build-tree-leases.md docs/design
  ':!docs/design/artefact-policy-proposal.toml'`
  is empty. The excluded proposal is the only file under `docs/design` that
  may change, as `EP-M8` approves.
- `INV-S12-UNCHANGED` (Constraints): the text of design §12, from the
  `## 12.` heading up to and including the first footnote definition line
  `[^cargo-clean]:`, is byte-identical between `origin/main` and `HEAD`.
- `OBL-ATIME-REFRESH` (`REQ-SHAPES`, D3): on Cargo 1.100.1, for every
  per-unit unit a command reuses, the newest atime among its `fingerprint/`
  children is refreshed on a strict-atime filesystem by a no-op build, an
  incremental build, and a no-op check. This is exactly the property D3's age
  rule consumes; it is an empirical precondition of that rule, not a
  documentary invariant.
- `L-NO-WEAKEN` (Constraints): every changed §11 sentence narrows, makes
  precise, or adds a preserved case; none removes a preservation rule or guard.
  Established by reviewer reading of the §11 diff against a checklist of the
  base guards: §11.2 bullets; §11.5 recovery rules; §11.6 acquired-only rule;
  §11.7 preservation on unknown atime; R5's veto, which D5 widens from the
  target to the whole reclaim unit (a narrowing of what may be cleaned, stated
  as such in §11.6 and the ADR); R9 and §11.8, where a preview now reports
  lease-vetoed, whole-target-vetoed, and batch-capped groups as preserved
  rather than planned (a narrowing of what a preview promises); the
  whole-target veto and the one-slot-per-group cap rule, which only remove
  candidates; the `relatime` duty-cycle bound, which adds a stated limit
  without lengthening any TTL, and the mount-ID lookup, which preserves on
  disabled, unreadable, or conflicting evidence (D13); and the D11
  qualifications, which name the mechanism in place without changing what it
  guards or for how long. The checklist names two D11 edits explicitly. The
  §11.4 "Profile mutation guard" cell keeps both base qualifiers, "supported"
  (the Cargo lock protocol, R6's "supported, acquired Cargo profile guard") and
  "released after the group attempt", and only adds that it is not a build-tree
  lease. The §11.9 combinatorial-coverage paragraph keeps the profile-guard
  dimension (renamed "profile guard state", matching the contract file's
  `lease_state` values `busy`, `unsupported`, `acquired`) and adds "build-tree
  lease state" beside it; no dimension is removed. The §11.6 bridging sentence
  changes no rule.

### Axioms (trusted, not verified here)

- `AXIOM-CARGO-LAYOUT`: Cargo 1.94.1, 1.96.0, and 1.100.1 write the layouts
  and lock names in `Surprises & discoveries`; source: `EP-M0` observations,
  and Cargo's build-cache reference treating the layout as internal.
- `AXIOM-MOUNTINFO`: `/proc/self/mountinfo` field 1 is the mount ID and field
  6 holds per-mount options (Linux `proc(5)`); `statvfs` `f_flag` carries
  `ST_NOATIME` and `ST_RELATIME` (Python `os` documentation).
- `AXIOM-RELATIME`: under `relatime` Linux updates atime on read only when
  the previous atime is not newer than mtime or ctime, or is more than 24 hours
  old; under `strictatime` every read updates it (Linux `mount(8)`, design
  footnote `[^access-times]`).
- `AXIOM-MOUNTID`: `/proc/self/fdinfo/<fd>` carries `mnt_id`, the ID of the
  mount that holds the open file, equal to field 1 of `/proc/self/mountinfo`
  (Linux `proc(5)`), and does not depend on `st_dev`. Checked on XFS, ext4,
  tmpfs, overlay, and 9p; unverified on btrfs, which the planning host lacks.
  This replaces `AXIOM-BTRFS-DEV` (D13).
- `AXIOM-FLOCK`: `flock` provides no fair queuing between shared and exclusive
  waiters (Linux `flock(2)`), which is why D5 limits acquisitions per unit.

### Methods per obligation

- Obligation: `INV-STATUS`. Method: focused grep. Artefact: none committed.
  Evidence: `grep -n -A2 '^## Status' docs/adr-001-*.md` prints `Proposed.` at
  base (red) and the exact line `Accepted (2026-12-16).` after `EP-M5` (green);
  `grep -c -x 'Accepted (2026-12-16).' docs/adr-001-*.md` prints `0` at base and
  `1` after;
  `grep -rn -i -E
  'proposed ADR 001|ADR 001\]\([^)]*\) is proposed' docs --include=*.md
  --exclude-dir=execplans`
  prints three lines at base (`contents.md:34`, `developers-guide.md:6`,
  `roadmap.md:8`) and none after. Non-vacuity: the base run must print those
  three lines; if it prints fewer, the pattern is wrong and must be fixed
  before relying on the green run.
- Obligation: `INV-SECTIONS`. Method: focused grep. Evidence:
  `grep -n '^## ' docs/adr-001-*.md` lists Status, Date, Context and problem
  statement first; at base it lists "Outstanding decisions" (red), after
  `EP-M5` it does not.
- Obligation: `INV-ELEMENTS`. Method: reviewer checklist, one line per element
  in `Validation and acceptance`, each naming the ADR section and the §11
  subsection that must state the same rule. Non-vacuity: at base the ADR has no
  section for shapes, atime capability, lease composition, or deferred scope,
  §11 uses "lease" for the profile guard, and Figure 2 states the strict global
  order, so the checklist fails at base on at least seven of its ten lines.
- Obligation: `INV-ANCHORS`. Method: uncommitted scratchpad check (below).
  Evidence: prints `0 broken` after each milestone. Non-vacuity: before
  `EP-M1`, temporarily change one roadmap link anchor in a scratch copy (not
  the worktree) to `#11-nonexistent`, and another to a missing file, and
  confirm the check prints `2 broken` naming both; delete the scratch copy.
- Obligation: `INV-NO-CODE`. Method: `git diff`, excluding the approved
  `docs/design/artefact-policy-proposal.toml`. Evidence: empty output after
  every commit. Non-vacuity: the command prints a stat line when run against a
  path known to differ (`docs/roadmap.md`) after `EP-M5`.
- Obligation: `INV-S12-UNCHANGED`. Method: extraction compare (script `S12`
  in `Concrete steps`), run after every milestone `EP-M1` to `EP-M6`, not only
  `EP-M4`. It extracts the range `/^## 12\./,/^\[\^cargo-clean\]/` from
  `git show origin/main:docs/design-doc.md` and from the working tree file and
  diffs them. Evidence: empty diff and exit status 0. Why it can fail: any
  changed byte of any §12 body line is inside the range, unlike the round-1
  grep for `§12` or `## 12`, which missed body edits and could fire on a
  legitimate §11 link to §12.3 (now outside the range, because §11 precedes
  `## 12.`). Non-vacuity: at `EP-M0`, copy the working file to the scratchpad,
  replace one word of a §12 body line in the copy (for example
  `sed -i '/^## 12\./,/^\[\^cargo-clean\]/s/exclusive/exclusivE/'`), run the
  same extraction against the copy, and confirm the diff is non-empty and names
  that line; also confirm both extractions are non-empty (more than 50 lines),
  so an unmatched start pattern cannot yield a vacuous empty diff. Delete the
  copy.
- Obligation: `OBL-ATIME-REFRESH`. Method: real-Cargo probe on a
  strict-atime filesystem (`EP-M0` `R1`–`R4`). Evidence: for each unit the
  triggering command is expected to *reuse*, the newest `st_atime` among its
  `fingerprint/` children is later than the recorded probe start `T0`, every
  child having been backdated to 2026-12-01 before the command. Units the
  command is expected to *rewrite* are reported but are not evidence, because a
  rewrite sets atime without any read. Per-child atimes are recorded as
  information only. Discharge: `R1`–`R3` go; transcript recorded in
  `Artefacts and notes`; result cited by the ADR and §11.2. Why it can fail:
  backdated atimes stay backdated unless Cargo reads at least one child.
  Non-vacuity: `R0` confirms the probe directory's mount is strict (`statvfs`
  lacks `ST_NOATIME` and `ST_RELATIME`, and mountinfo has neither option), so a
  read must refresh atime; negative control `R4` backdates every child of every
  `release`-profile unit, which the debug commands do not consult, and confirms
  each such unit's newest child atime is still the backdate, proving the same
  newest-child measure can report "not refreshed".
- Obligation: `INV-TERMS`. Method: uncommitted scratchpad script `TERMS`
  (`Concrete steps`). Evidence: prints `7 unqualified` at base (the §11.4 row,
  three §11.6 profile-guard sentences, the §11.6 non-cooperating-writer
  sentence, the §11.9 "Build exclusion" row, and the §11.9 "lease state"
  dimension), `1 unqualified` after `EP-M3` (the §11.6 non-cooperating-writer
  sentence), and `0 unqualified` after `EP-M4` and every later milestone.
  Non-vacuity: the base run must print exactly 7 named sentences; if it prints
  fewer, the pattern is wrong and is fixed before relying on the green run. The
  exemption is keyed to a sentence naming both 3.1.1 and 1.1.2, which no base
  sentence does, so it cannot hide a base use; at planning time a scratch copy
  of §11 with the `EP-M3` edits applied printed `1 unqualified`, and with the
  `EP-M4` replacements also applied printed `0 unqualified`. A seeded fault
  (the dimension left as bare "lease state") prints the coverage sentence.
  Residual gap: a reviewer still reads each "build-tree lease" sentence to
  confirm it means the ADR 002 lease; this is the `L-NO-WEAKEN` reading.
- Obligation: `INV-FIGURE2`. Method: focused grep on the design document.
  Evidence: `grep -c 'Take next oldest group' docs/design-doc.md` prints `1` at
  base (red) and `0` after `EP-M4`;
  `grep -c 'Take next group in unit-batched order' docs/design-doc.md` prints
  `0` at base and `1` after; `make nixie` passes after `EP-M4`.
- Obligation: `L-NO-WEAKEN`. Method: diff reading by the implementer and the
  reviewer, recorded in `Decision log` at `EP-M6`. Residual gap: prose
  semantics cannot be machine-checked; later tasks 1.1.2 and 2.1.2 turn these
  rules into executable contracts.

Anchor check, run from the worktree root (scratchpad only, never committed):

```bash
python3 -I - <<'PY'
import pathlib, re

def slug(h):
    h = re.sub(r"[^\w\- ]", "", h.strip().lower())
    return h.replace(" ", "-")

def headings(text):
    out, fence = set(), False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        elif not fence and (m := re.match(r"#+ (.+)$", line)):
            out.add(slug(m.group(1)))
    return out

root = pathlib.Path("docs").resolve()
files = {p.resolve(): p.read_text() for p in root.rglob("*.md")}
anchors = {p: headings(t) for p, t in files.items()}
broken = []
for src, text in files.items():
    for target, frag in re.findall(r"\]\(([^)#\s]*\.md|)(?:#([^)\s]*))?\)", text):
        if "://" in target or (not target and not frag):
            continue
        dest = src if not target else (src.parent / target).resolve()
        if dest not in anchors:
            if dest.suffix == ".md" and not dest.exists():
                broken.append(f"{src.relative_to(root)} -> {target}#{frag} (missing file)")
            continue
        if frag and frag not in anchors[dest]:
            broken.append(f"{src.relative_to(root)} -> {target}#{frag} (missing fragment)")
print(*broken, sep="\n"); print(f"{len(broken)} broken")
PY
```

Expected at base: `0 broken`. GitHub's slug rule drops punctuation such as `.`
and `–`; if the base run reports false positives, record them in
`Surprises & discoveries` and compare counts rather than expecting zero.

`TERMS` script for `INV-TERMS`. Save it as `$SCRATCH/experiments/terms.py`
(scratchpad only, never committed) and run it from the worktree root with
`python3 -I <script> docs/design-doc.md`. It flattens §11 (from `## 11.` to
`## 12.`), finds every "lease" or "leases" not followed by a hyphen or word
character, and flags it unless the preceding word is `build-tree`, or the
sentence names both roadmap 3.1.1 and roadmap 1.1.2 (the single §11.6 bridging
sentence; no base sentence names both). At planning time on base `7879c7d` it
printed the seven sentences listed under `INV-TERMS` and `7 unqualified`.

```python
import pathlib, re, sys
text = pathlib.Path(sys.argv[1]).read_text()
s11 = text[text.index("\n## 11. "):text.index("\n## 12. ")]
flat = re.sub(r"\s+", " ", s11)
bad = []
for m in re.finditer(r"(\S+) leases?(?![-\w])", flat):
    prev = m.group(1).strip("`*(").lower()
    start = max(flat.rfind(". ", 0, m.start()), flat.rfind("| ", 0, m.start())) + 2
    end = min(i for i in (flat.find(". ", m.end()), flat.find(" |", m.end()), len(flat)) if i >= 0)
    sentence = flat[start:end]
    if prev == "build-tree":
        continue
    if "3.1.1" in sentence and "1.1.2" in sentence:
        continue
    bad.append(sentence[:110])
print(*bad, sep="\n")
print(f"{len(bad)} unqualified")
```

### Formal verification decision

None is needed: there is no executable behaviour, state machine, or arithmetic
to model. The semantic rules recorded here become executable contracts in
roadmap 1.1.2 and later tasks, which own their own verification.

### Suggested BDD features

Proposed acceptance scenarios only (no feature file path: none is added); the
repository's pytest-bdd runner is for behaviour, and this change adds no
behaviour. Each scenario is exercised by the `INV-STATUS` grep and the
`INV-ELEMENTS` reading checklist (and the terminology scenario also by
`INV-TERMS`); they trace to `REQ-ACCEPTED`, `REQ-ATIME`, and `REQ-CONSISTENT`
and to milestones `EP-M2` to `EP-M5`.

```gherkin
Feature: ADR 001 records an accepted compatibility scope
  Scenario: A maintainer reads the accepted decision
    Given the repository at the branch head
    When the maintainer opens docs/adr-001-combined-target-and-artefact-cleanup.md
    Then the first line of the Status section is exactly "Accepted (2026-12-16)."
    And named sections state supported profile shapes, preservation rules,
      atime limitations, default combined operation, lease composition,
      and deferred scope

  Scenario: The atime limitations are quantified
    Given the accepted ADR and design section 11.7
    When the maintainer reads the access-time evidence
    Then both state that under relatime the kernel refreshes a read file's
      access time about once a day, so the artefact age is whole days with a
      default of 2d, not inherited from the mode, and a shorter unit is a
      configuration error
    And both state that partial cleanup does not free artefacts used within
      the limit, even when the disk is nearly full
    And both find the mount by mount ID, so bind mounts and btrfs subvolumes
      resolve like any other mount, and say that btrfs is unverified

  Scenario: Scan roots decide where partial cleanup runs
    Given the accepted ADR and design sections 11.3 and 11.7
    When the maintainer reads how filesystems are chosen
    Then partial cleanup applies to every target under the scan roots, with
      one global switch and no per-filesystem setting
    And disabled, unreadable, or conflicting access-time evidence preserves
      partial candidates and the run says which mount and why

  Scenario: Each exclusion mechanism has one name
    Given the accepted ADR and design section 11
    When the maintainer reads every sentence that holds or releases a lock
    Then the per-group Cargo lock set is called the profile guard
    And the ADR 002 reclaim-unit lease is called the build-tree lease
    And the build-tree lease is taken once per batch around per-group
      profile guards, both without waiting
    And the combinatorial coverage lists both profile guard state and
      build-tree lease state
    And roadmap 3.1.1, 4.2.1, and 4.2.2 wording and the contract file's
      lease_state are mapped to the profile guard

  Scenario: A lease on one target withholds partial cleanup from its whole unit
    Given a reclaim unit containing two retained targets
    And a build lease held on one of them at planning time
    When the maintainer reads ADR 001 and design sections 11.6 and 11.8
    Then both targets' groups are preserved for that filesystem plan
    And a preview reports them as preserved, not planned

  Scenario: A planned whole-target deletion withholds partial cleanup from its unit
    Given a reclaim unit containing one stale target and two retained targets
    And a whole-target operation planned for the stale target
    When the maintainer reads ADR 001 and design sections 11.6 and 11.8
    Then the retained targets' groups are preserved for that filesystem plan,
      whether or not the whole-target operation is attempted at run time
    And a preview reports them as preserved, not planned

  Scenario: The group-count cap is fixed by the plan
    Given a reclaim unit with more eligible groups than its group-count cap
    When the maintainer reads ADR 001 and design sections 11.6 and 11.8
    Then every group taken uses one slot whatever its outcome
    And a preview reports the groups beyond the cap as preserved, not planned

  Scenario: The design and the ADR agree on a preserved case
    Given a profile beneath a directory that holds .rustc_info.json
    When the maintainer reads ADR 001 and design section 11.2
    Then both classify it as a nested target root that partial cleanup preserves

  Scenario: No guide advertises unimplemented flags
    Given the accepted ADR
    When the maintainer reads docs/users-guide.md
    Then it still says the artefact keys and flags are not available
```

## Plan of work

Each work item below is one commit, independently gate-passable. Prose edits
use the en-GB Oxford spelling and the 80-column wrap. After every edit run
`make fmt` (applies mdtablefix) before the gates.

### `EP-M0` re-confirm the Cargo layout, lock, and atime evidence (no commit)

Question: do the facts D2, D3, D4, and D7 rely on still hold on this host? Read
first: Cargo's build-cache reference
(<https://doc.rust-lang.org/cargo/reference/build-cache.html>). Skills:
`python-router` (only for the atime snippet).

Work in a fresh directory under the scratchpad (`$SCRATCH/experiments/probe`).
Create crate `probe` (`cargo new --vcs none probe`) with a path dependency on
library crate `widget` (`cargo new --vcs none --lib widget`) and a `build.rs`
containing `fn main(){}`. Run, each followed by
`find target -maxdepth 5 -not -path '*/incremental/*' | sort` and
`find target -name '.cargo-*lock' | sort`:

1. `cargo build --offline`;
2. `cargo build --offline --target "$(rustc -vV | sed -n 's/^host: //p')"`;
3. `cargo build --offline --target-dir target/nested`;
4. in a second copy, `cargo +stable-2026-03-26 build --offline`, then
   `cargo +stable-2026-05-28 build --offline`, then `cargo build --offline`.

Then, for the worktree, `/tmp`, and `/dev/shm`, print `st_dev` as `major:minor`,
`hex(os.statvfs(p).f_flag)`, and every matching mountinfo entry's mount point,
type, and options.

Go/no-go (all must be "go"):

- L1: step 1 yields `target/debug/build/<pkg>/<16-hex>/fingerprint/`; record
  whether `.fingerprint` or `deps` also exist. If neither layout appears,
  escalate (D3).
- L2: `build/widget/<H>/out/libwidget-<H>.rlib` carries its unit directory's
  `<H>`. Otherwise escalate (D3 group identity).
- L3: every entry of each `build/<pkg>/<H>/fingerprint/` is a regular file.
  Otherwise escalate (D7 child-atime rule).
- L4: the triple directory holds `CACHEDIR.TAG`, no `.rustc_info.json`, and no
  `.cargo-*lock`; its `debug/` holds the locks. Otherwise escalate (D2).
- L5: `target/nested/.rustc_info.json` exists. Otherwise escalate (D2).
- L6: step 4 leaves legacy `build/<pkg>-<H>` and per-unit `build/<pkg>/<H>`
  children in one profile. Record only.
- L7: every lock name observed is one of `.cargo-lock`, `.cargo-build-lock`,
  `.cargo-artifact-lock`. Escalate if another name appears (D4).
- A1: for each mount, `statvfs` and mountinfo agree on the class. Escalate if
  `ST_RELATIME` appears without `relatime` or `ST_NOATIME` without `noatime`.

Per-unit atime-refresh probe (`OBL-ATIME-REFRESH`; settles the core bet of D3).
It tests exactly D3's age rule: the *newest* atime among a unit's
`fingerprint/` children. It needs a strict-atime filesystem, because under
`relatime` a refresh could be suppressed for reasons unrelated to Cargo. The
scratchpad is on `relatime` XFS and `/dev/shm` is `noatime`; `/tmp` is strict
`tmpfs`, so this probe alone runs in a fresh directory made with
`P=$(mktemp -d /tmp/probe-1-1-1-atime.XXXXXX)` and is removed with
`rm -rf "$P"` when done. Copy the `probe` and `widget` crates there (with
`build.rs` containing only `fn main(){}`, so it prints no `rerun-if` directive)
and set `CARGO_TARGET_DIR="$P/target"` explicitly. Record the `CARGO_*`
environment. Record `T0=$(date +%s)` immediately before each triggering command.

A helper (Python, run with `python3 -I`, using only `os.scandir` and `os.stat`,
never opening a fingerprint file) prints, for each unit directory: every
`fingerprint/` child's name, `st_atime`, and `st_mtime` (information only); the
unit's *newest child atime* and whether it exceeds `T0`; and the unit's
*classification*: `rewritten` if any child's `st_mtime` exceeds `T0`, otherwise
`not rewritten`. A rewritten unit's atime is not evidence of a read, because
creating or rewriting a file sets its atime.

Units are identified by fingerprint child names, never by hash (hashes differ
per host and toolchain). In each profile (`debug`, `release`, and the
check-mode units under `debug`), the crates produce four units:

- `W`, the `widget` library unit: a child named `lib-widget`.
- `B`, the `probe` binary unit: a child named `bin-probe`.
- `S`, the `probe` build-script compile unit: a child whose name starts with
  `build-script-` (expected `build-script-build-script-build`).
- `R`, the `probe` build-script run unit: a child whose name starts with
  `run-build-script-` and a sibling `run/` member next to `fingerprint/` (the
  archived transcript's `04ef88e68e89632a`).

If a profile's unit directories cannot be mapped one-to-one onto these roles,
stop and record the listing; do not guess (escalate D3).

1. `R0` (precondition): the A1 check for `$P` reports strict (no `relatime`
   or `noatime` in mountinfo, no `ST_RELATIME` or `ST_NOATIME` in `f_flag`). If
   not strict, stop and find a strict mount; do not run `R1`–`R4` elsewhere.
2. Set-up: `cargo build --offline`, then `cargo build --offline --release`
   (the release units are the negative control). Map the debug units `W`, `B`,
   `S`, `R` under `target/debug/build/` and the release units `Wr`, `Br`, `Sr`,
   `Rr` under `target/release/build/`. Then run `touch -a -d 2026-12-01` on
   every `fingerprint/` child of all eight units, and confirm the helper shows
   each unit's newest child atime is the backdate.
3. `R1` (no-op build). Expected reused (not rewritten): `W`, `B`, `S`, `R`.
   Expected rewritten: none. Set `T0`; run `cargo build --offline` (expect
   `Finished` with nothing compiled). Go if each of `W`, `B`, `S`, `R` is
   classified `not rewritten` and its newest child atime exceeds `T0`.
4. `R2` (incremental build). Backdate every `fingerprint/` child of `W`,
   `B`, `S`, `R` again; `touch src/main.rs` in `probe`; set `T0`; run
   `cargo build --offline`. Expected reused: `W` and `S` (neither `widget` nor
   `build.rs` changed). Expected rewritten: `B` (its source changed) and `R` (a
   build script that prints no `rerun-if` directive reruns when any file in its
   package changes). Go if `W` and `S` are classified `not rewritten` and each
   one's newest child atime exceeds `T0`. Record `B` and `R` as information; if
   either is classified `not rewritten`, it joins the go set and must also show
   a refreshed newest child atime.
5. `R3` (check). Run `cargo check --offline` once and record which unit
   directories it created: expected new check-mode units `Wc` (child
   `lib-widget`) and `Bc` (child `bin-probe`); the build-script units are
   expected to be `S` and `R` reused, or new `Sc` and `Rc` if Cargo creates
   check-specific ones (record which). Backdate every `fingerprint/` child of
   `Wc`, `Bc`, the build-script units the check uses, and `W` and `B`; set
   `T0`; run `cargo check --offline` again. Expected reused: `Wc`, `Bc`, and
   the check's build-script compile and run units. Expected rewritten: none. Go
   if each expected-reused unit is classified `not rewritten` and its newest
   child atime exceeds `T0`. Record `W` and `B` (build-mode units a check
   should not consult) as information.
6. `R4` (negative control, symmetric with the go rule): after `R1`–`R3`,
   each of `Wr`, `Br`, `Sr`, `Rr` is classified `not rewritten` and its newest
   child atime is still the 2026-12-01 backdate. If any release unit's newest
   child atime has moved, the probe cannot distinguish read from not-read; the
   whole probe is void, not go.

Per-child results (for example `invoked.timestamp` staying backdated while
`lib-widget` is refreshed) are recorded in `Artefacts and notes` as information
and do not affect go or no-go. If a unit's classification contradicts its
expectation in a way the step does not already handle, stop and escalate; do
not reclassify silently.

No-go on `R1`, `R2`, or `R3` (with `R0` and `R4` valid) means the per-unit age
rule is unsupported for that command class: stop, set the plan to `BLOCKED`,
record the transcript in `Surprises & discoveries`, and escalate D3. On go,
replace the open `Surprises & discoveries` entry with the result (Cargo
version, date, commands, units, outcome); `EP-M1` and `EP-M5` cite it.

Record transcripts in `Artefacts and notes`, then delete the probe directory
from inside the scratchpad. Also run the base red checks from the
`Verification plan` (status grep, section grep, anchor check with its negative
control, the `S12` extraction compare with its seeded negative control, the
`TERMS` script, which must print `7 unqualified`, and the `INV-FIGURE2` greps)
and record their output. Finally, run `make all`, `make markdownlint`, and
`make nixie` once on the unmodified branch through the gate wrapper to record
the baseline; a baseline failure is recorded, not waived.

### `EP-M1` design §11.2 and §11.10 record supported shapes, layouts, and preservation

Implements `REQ-SHAPES`, `REQ-PRESERVE`, part of `REQ-DEFERRED`; closes
`GAP-LAYOUT`; decisions D2, D3. Read: design §11.2, §11.10, §4 (target
discovery), Cargo build-cache reference. Skills: `tech-design-doc`,
`en-gb-oxendict`, `leta` (to confirm `reclaim_unit` wording).

First commit the plan itself (`git add docs/execplans/roadmap-1-1-1.md`;
subject "Add ExecPlan for roadmap task 1.1.1"), after `make markdownlint`
passes on it.

Then edit `docs/design-doc.md` §11.2:

- After the paragraph beginning "A hash is the final dash-separated
  component", add a paragraph naming the two group layouts: the *legacy layout*
  (the existing description, restricted to `build/<name>-<H>` for the `build`
  member) and the *per-unit layout* written by default by stable Cargo 1.100.1,
  with D3's group, member, age, and removal-order rules. State that cargo-sweep
  0.8.0 has no rule for the per-unit layout, so its semantics are restated
  rather than inherited, and state the basis of the per-unit age rule in one
  sentence: on Cargo 1.100.1 (probed on a strict-atime filesystem; give the date
  `EP-M0` ran `R1`–`R4`, as recorded in `Surprises & discoveries`) a no-op
  build, an incremental build, and a no-op check each refresh the newest
  fingerprint child atime of every unit they reuse. Use the exact outcome
  recorded by `EP-M0` `R1`–`R4`.
- Add one bullet to the "explicit conservative differences" list: in a mixed
  profile each group belongs to exactly one layout by grammar, ambiguous
  `build` children are preserved, and hashes never join across layouts; a
  per-unit directory with any entry other than `fingerprint`, `out`, or `run`
  is unknown and preserved.
- Replace the final paragraph ("Initially recognize structurally verified
  direct profiles…") with D2's direct and target-specific profile rules, the
  `.rustc_info.json` nested-root discriminator and the permitted
  `CACHEDIR.TAG`, and keep its sentence and footnote on the deferred separate
  build directory.

Edit §11.10: add nested target roots and fingerprint directories at other
depths to the excluded list. Update the header `Updated:` date to the date of
the edit.

Validation: `make fmt`, then through the gate wrapper `make check-fmt`,
`make markdownlint`, `make nixie`; anchor check prints `0 broken`;
`INV-NO-CODE` empty; `S12` extraction compare empty. Commit subject: "Specify
supported Cargo profile shapes and layouts".

### `EP-M2` design §11.7 records how atime capability is established

Superseded in part by `EP-M7` (D13): the certification rule, the `st_dev` key,
and the btrfs sentence below were replaced after the review. `EP-M8` (D15) also
replaces the inherited-TTL wording and the duty-cycle consequence in item 2.

Implements `REQ-ATIME`; part of `GAP-OUTSTANDING`; decision D7. Read: design
§11.7; Linux `proc(5)` mountinfo fields; Python `os.statvfs`. Skills:
`tech-design-doc`, `en-gb-oxendict`.

Edit `docs/design-doc.md` §11.7: after the first paragraph, add D7's
establishment procedure (matching key, two sources, the four results and their
effects) and the per-type, per-class certification rule. State that no type is
certified at acceptance, so every partial candidate is preserved until roadmap
1.2.2 certifies a type with real-filesystem evidence and records it in this
subsection; adding a certified type does not amend ADR 001. Keep the existing
sentence listing `strictatime`, `relatime`, known-disabled atime, and
unavailable mount-policy information. Wrap mount-option names in backticks.

Also in §11.7, after the first paragraph (which already says the heuristic
"matters particularly when inherited TTLs are minutes rather than days"), add
one paragraph stating D7's duty-cycle bound, in this order:

1. The kernel rule: under `relatime`, atime moves on a read only when it is
   not newer than mtime or ctime, or is more than 24 hours old, so after the
   first read following a write it does not move again for up to 24 hours.
2. The bound: a group that agents use continuously but Cargo does not
   rewrite has a recorded age cycling through [0, 24 h); with effective TTL `T`
   below 24 hours it is eligible for up to 24 h − `T` of every 24 hours, which
   is about 22 hours a day at the 2-hour normal default and more at the
   10-minute pressure and 2-minute critical defaults.
3. The consequence: hot dependency groups are routinely eligible and pruned
   between builds, then rebuilt; this is rebuild cost, not a safety failure,
   because the build-tree lease, the acquired profile guard, fresh process
   inspection, and member revalidation still exclude concurrent writers.
4. The constraint: this bound is the decisive input to roadmap 1.2.2's
   decision whether to certify any filesystem type for the `relatime` class;
   until then `relatime` evidence is `unavailable` and partial candidates are
   preserved.

Then add that on btrfs subvolumes the anonymous `st_dev` never matches
mountinfo, so the result is always `unavailable`, which preserves partial
candidates. Do not write "can be eligible between builds" or any wording that
presents the effect as occasional.

Validation as in `EP-M1`, plus `grep -n '24 h − \|22 hours' docs/design-doc.md`
prints at least one §11.7 line and
`grep -c 'can be eligible between builds' docs/design-doc.md` prints `0`.
Commit subject: "Define how atime capability is established".

### `EP-M3` design §11.6 records the profile-lock admission rule and names the profile guard

Implements part of `REQ-PRESERVE` and `REQ-CONSISTENT`; closes the lock-matrix
item of `GAP-OUTSTANDING` and most of `GAP-TERMS`; decisions D4, D11. Read:
design §11.6, §6 (current lock probe); `rust_cleanup/cargo_locks.py`
`LockProbe` via `leta show LockProbe`. Skills: `tech-design-doc`, `leta`,
`en-gb-oxendict`.

Edit `docs/design-doc.md` §11.6: after the paragraph ending "permission to
delete must not be inferred from a filename", add D4: what a certified row
names, the cumulative exclusion set, the runtime `acquired`/`unsupported` rule,
the Cargo 1.94.1-only consequence, writers outside every admitted population,
and that roadmap 1.2.1 records the matrix in this subsection with no row
certified at acceptance. Keep the existing Cargo 1.99.1 observation.

In the same commit, apply D11's profile-guard qualifications, changing only the
noun and keeping every rule:

- §11.4 table row "Profile mutation guard": "An acquired lease for the
  supported Cargo lock protocol, released after the group attempt." becomes "An
  acquired profile guard: the supported Cargo lock set, released after the
  group attempt; not a build-tree lease." This keeps both base qualifiers
  ("supported" and "released after the group attempt") and only names the
  mechanism. The new cell is 114 characters, inside the 131-character cell
  content width (133 with padding), so mdtablefix does not realign the table.
- §11.6: "Proceed only while an acquired lease is held" becomes "Proceed
  only while the acquired profile guard is held"; "if the complete lease cannot
  be obtained" becomes "if the complete profile guard cannot be obtained";
  "Hold a lease for one group attempt" becomes "Hold the profile guard for one
  group attempt". Add one bridging sentence after "Busy profiles never make the
  sweep wait for an agent's build.": "Roadmap 3.1.1's "profile mutation
  leases", the lease coverage of roadmap 4.2.1, roadmap 4.2.2's "cancellation
  releases leases", and the `lease_state` field and
  `release-lease-and-report-partial-work-without-rollback` outcome in the
  [contract cases](design/combined-sweep-cases.json) all name these profile
  guards and their `acquired`, `busy`, and `unsupported` results; roadmap
  1.1.2, which owns that file, decides whether to rename them." Edit neither
  the roadmap nor the JSON file.
- §11.9 table row "Build exclusion": "Real Cargo processes respect the held
  lease" becomes "Real Cargo processes respect the profile guard" (the cell
  grows by 3 characters, from 165 to 168 within a 185-character column, so the
  table is not realigned; the §11.4 cell stays within its column).
- §11.9, the combinatorial-coverage paragraph: "ownership, lease state,
  layout" becomes "ownership, profile guard state, layout". This is the
  profile-guard dimension (the contract file's `lease_state`), so it keeps its
  meaning and values.

Validation as in `EP-M1`, plus the `TERMS` script prints `1 unqualified` (the
§11.6 non-cooperating-writer sentence, qualified in `EP-M4`), and
`grep -c 'combined-sweep-cases.json' docs/design-doc.md` rises by one. Commit
subject: "Record the profile-lock admission rule".

### `EP-M4` design §§11.5–11.9 and Figure 2 record composition with ADR 002 build-tree leases

Implements `REQ-CONSISTENT`; closes `GAP-LEASE`, `GAP-FIGURE`, and the rest of
`GAP-TERMS`; decisions D5, D11. Read: ADR 002; design §§12.1, 12.3, 12.5;
`leta show _process_filesystem`, `leta show try_exclusive`,
`leta refs reclaim_unit`, and `leta show _acquire_all` with its call site in
`rust_cleanup/lease_launcher.py` (planning time: the shared leases are acquired
at line 318 before the workload is started with `subprocess.Popen`), to confirm
the acquisition order the nesting sentence states. Skills: `tech-design-doc`,
`leta`, `sem` (`sem blame docs/design-doc.md` to confirm §12 is unchanged),
`en-gb-oxendict`.

Edit `docs/design-doc.md`:

- §11.6: add a paragraph "Partial cleanup and build-tree leases" stating D5's
  per-(reclaim unit, filesystem plan) scope, planning-time `lease-held` and
  `lease-unknown` preservation, single non-blocking acquisition through
  `LeaseGuard.try_exclusive`, the whole-target veto (a reclaim unit that
  contains any planned whole-target operation in this filesystem plan is never
  taken by the artefact stage, fixed at planning time rather than by a run-time
  attempt), the between-groups batch bounds, the rule that every group taken
  from the unit-batched sequence uses one slot of the group count whatever its
  outcome (deleted, busy, unsupported, invalidated, or failed), release before
  the next batch, and the stated launcher and throughput consequences with the
  conditional wait bound, including that one planned whole-target operation in
  a shared unit withholds partial cleanup from all of the unit's retained
  targets for that plan. State the nesting explicitly: the build-tree lease is
  the outer exclusion, taken once per batch; the profile guard is the inner
  exclusion, taken and released per group attempt inside it; both are acquired
  without waiting, so the cleaner never waits for a build, and a busy profile
  guard preserves that group while the batch continues; the acquisition order
  matches a launched build's. State that the veto, the once-per-plan
  acquisition, and the batch apply to the whole reclaim unit, which may span
  several retained targets, so a build-tree lease on one target withholds
  partial cleanup from all of them, and that this deliberately narrows R5's
  per-target veto because build-tree leases are keyed by reclaim unit. Name
  roadmap 1.1.2 (numeric bounds and preview representation), 3.2.1 and 4.1.1
  (the tasks that integrate group mutation and therefore take the build-tree
  lease as stated), and 4.2.2 (measurement; a shortfall is handled by a future
  amendment of ADR 001, not by a gate on the default). Do not name 3.1.1 as a
  lease-wiring point and do not ask anyone to review anything. Do not name
  5.1.1 as conditional on anything. Link to §12.3 rather than restating lease
  mechanics. Every use of "lease" in the paragraph is "build-tree lease".
- §11.6 final paragraph: "a lease does not prove protection against
  arbitrary non-cooperating writers" becomes "neither the profile guard nor a
  build-tree lease proves protection against arbitrary non-cooperating writers"
  (D11).
- §11.9, the combinatorial-coverage paragraph: "profile guard state" (from
  `EP-M3`) becomes "profile guard state, build-tree lease state", adding the D5
  dimension beside the profile-guard dimension rather than replacing it (D11).
- §11.8: after the sentence "A preview lists disjoint operations and labels
  group counts as planned; it cannot predict which deletions will satisfy
  recovery during the later run.", add one sentence: groups of a reclaim unit
  recorded `lease-held` or `lease-unknown` at planning, groups of a reclaim
  unit that contains any planned whole-target operation in that filesystem
  plan, and groups beyond the unit's per-plan group-count cap (each group taken
  uses one slot whatever its outcome), are counted as preserved rather than
  planned, because the real run deterministically will not attempt them; a
  preview cannot predict runtime build-tree lease acquisition or the hold-time
  cutoff, and roadmap 1.1.2 fixes the operation and outcome representation.
- §11.5: in the paragraph beginning "Only retained targets enter artefact
  planning", add D5's within-plan unit ordering and the acknowledged departure
  from strict global group order; in the recovery paragraph, add that a
  lease-held or vetoed unit contributes nothing to that filesystem's recovery
  in the invocation, so recovery may remain unresolved while eligible groups
  remain, reported as unresolved under existing semantics.
- §11.5 ordering: name the order *unit-batched order* in the text, so the
  figure label below has a referent.
- Figure 2 (required, not optional): relabel the node
  `Groups[Take next oldest group from retained targets]` to
  `Groups[Take next group in unit-batched order]`, keeping the node identifier
  `Groups` so every edge is unchanged. No other node changes:
  `Guard{Profile guard and group checks clear?}` already uses D11's term, and
  the build-tree lease is described in §11.6 rather than added as a node, to
  keep the figure edit to one line.

Validation as in `EP-M1` (which already includes `make nixie` and the `S12`
extraction compare for `INV-S12-UNCHANGED`), plus: `make nixie` passes on the
relabelled figure; the `INV-FIGURE2` greps turn green (`Take next oldest group`
count `0`, `Take next group in unit-batched order` count `1`); the `TERMS`
script prints `0 unqualified`;
`grep -n 'lease-wiring\|review the contention' docs/design-doc.md` prints
nothing. Commit subject: "Compose partial cleanup with build-tree leases".

### `EP-M5` accept ADR 001 and reconcile status

Item 8 below was reworked by `EP-M7` (D13): no certification, mount-ID lookup,
and the `relatime` remedies; `EP-M8` (D15) replaces the remedies and the
"inherited TTL" wording of item 1 and the Decision outcome.

Implements `REQ-ACCEPTED`, `REQ-DEFAULT`, `REQ-DEFERRED`, `REQ-CONSISTENT`;
closes `GAP-OUTSTANDING`; decisions D1–D10. Read: style guide ADR sections and
template; the edited §11. Skills: `arch-decision-records`, `en-gb-oxendict`,
`commit-message`.

Rewrite `docs/adr-001-combined-target-and-artefact-cleanup.md` keeping the
title and filename:

1. `## Status`: the line `Accepted (2026-12-16).` exactly (this is the single
   form `INV-STATUS`, `Observable outcome`, `Validation and acceptance`, and
   the BDD scenario all check) on a line of its own, then a blank line, then a
   two-to-three sentence summary paragraph: combined whole-target and
   fingerprint-group cleanup in one sweep, whole-day artefact age (D15),
   conservative compatibility scope over both Cargo layouts, and partial
   mutation only under an acquired per-group profile guard nested inside a
   per-batch ADR 002 build-tree lease.
2. `## Date`: "2026-12-16."
3. `## Context and problem statement`: keep the base text; add one sentence
   noting that ADR 002 build-tree leases were accepted after this ADR was
   proposed.
4. `## Decision drivers`, `## Options considered` (Table 1): keep.
5. `## Decision outcome`: the base "Proposed direction" text in the
   indicative, keeping the design §11 link.
6. `### Supported compatibility scope`: D2 and D3 in summary, linking design
   §11.2.
7. `### Preservation of orphan and unknown entries`: orphan hashes, unknown
   names, ambiguous `build` children, unsupported layouts, nested target roots,
   links, cross-device members, and uncertain guards are preserved; never sweep
   the complement of a keep set.
8. `### Access-time evidence`: D7 in summary and the limits: heuristic only;
   the `relatime` duty-cycle bound stated as a bound, not as an occasional
   effect (a continuously used but unrewritten group's recorded age cycles
   through [0, 24 h), so with TTL `T` below 24 hours it is eligible for up to
   24 h − `T` of every 24 hours, about 22 hours a day at the 2-hour normal
   default and more at the 10-minute and 2-minute defaults), with the
   consequence that hot dependency groups are routinely pruned between builds
   and rebuilt (rebuild cost, not a safety failure, because the build-tree
   lease, profile guard, and revalidation still exclude concurrent writers);
   that this bound is the decisive input to roadmap 1.2.2's `relatime`
   certification of a type; no silent TTL lengthening; known-disabled or
   unavailable evidence, including any uncertified type, preserves partial
   candidates; btrfs subvolumes are always `unavailable` under the `st_dev`
   matching key and so preserved. Cite the `EP-M0` probe (Cargo 1.100.1, the
   date `EP-M0` ran `R1`–`R4`, as recorded in `Surprises & discoveries`,
   strict-atime filesystem, newest fingerprint child atime of every reused unit
   refreshed) as the basis for the per-unit age rule. Link design §11.7 and
   §11.2.
9. `### Profile mutation guard`: D4 in summary, naming 1.2.1 as owner of the
   matrix and retiring the pre-acceptance matrix requirement, linking §11.6.
   Define the term once: the profile guard is the per-group Cargo lock set,
   which roadmap 3.1.1 calls a "profile mutation lease", and is distinct from
   the ADR 002 build-tree lease (D11). State in one sentence that the "lease"
   wording of roadmaps 4.2.1 and 4.2.2 and the contract file's `lease_state`
   likewise mean the profile guard, and that roadmap 1.1.2 decides whether to
   rename that field.
10. `### Composition with build-tree leases`: D5 in summary with its stated
    consequences, including the nesting (build-tree lease outer, once per
    batch; profile guard inner, per group; both without waiting, so the
    cleaner never waits), the unit-wide scope over possibly several
    targets, the whole-target veto (a unit that contains any planned
    whole-target operation in this filesystem plan, fixed at planning time),
    the rule that every group taken uses one group-count slot whatever its
    outcome, the unit-batched order, and the preview representation
    (lease-vetoed, whole-target-vetoed, and batch-capped groups are preserved
    rather than planned), and named later tasks (1.1.2 for bounds and preview
    representation, 3.2.1 and 4.1.1 as the tasks that integrate group mutation
    and so take the build-tree lease, 4.2.2 for measurement), linking §11.5,
    §11.6, §11.8, and ADR 002. It names no review step and does not make 5.1.1
    or the default conditional on anything. Every "lease" in the ADR is
    "build-tree lease" (D11).
11. `### Default operation`: D10, stated unconditionally; a measured
    shortfall from 4.2.2 is handled by amending this ADR.
12. `### Deferred scope`: the §11.10 list (including nested target roots),
    linking §11.10 and roadmap phase 6.
13. Delete `## Outstanding decisions`.
14. `## Consequences`: keep the base text; add the D5 throughput and
    launcher-wait consequences in two sentences; add one sentence that the lease
    veto, acquisition, and batch apply to the whole reclaim unit, which may span
    several targets, a deliberate narrowing of R5's per-target veto; add one
    sentence that one planned whole-target operation in a shared unit withholds
    partial cleanup from all of its retained targets for that plan; add one
    sentence that, once a `relatime` type is certified, hot dependency groups
    are eligible for most of each day under sub-day TTLs and are rebuilt;
    do not add any condition on default enablement; and replace "Phase 1 must
    settle the supported compatibility matrix" with a statement that the rule is
    settled and roadmap 1.2.1 certifies rows.
15. Keep `[^upstream]`.

Edit `docs/design-doc.md` §11 introduction (line 461): "records the proposed
architectural choice" becomes "records the accepted architectural choice";
state that the section is accepted design, not yet implemented.

Edit `docs/roadmap.md`: line 8 becomes "[ADR 001](…) is accepted; compatibility
evidence remains a delivery gate."; tick task 1.1.1 (`- [x]`). Edit
`docs/contents.md` lines 34–35 to "Accepted ADR 001 … records the accepted
shared-inventory design" and `docs/developers-guide.md` line 6 to "accepted ADR
001" (D8).

Validation: the `INV-STATUS` and `INV-SECTIONS` greps turn green; the
`INV-ELEMENTS` checklist passes on every line; anchor check `0 broken`; then
through the gate wrapper `make check-fmt`, `make markdownlint`, `make nixie`.
Commit subject: "Accept ADR 001 with its compatibility scope".

### `EP-M7` owner decision D13 (added after the pull request review)

Implements D13. Edit design §11.3 (scan roots decide; one global switch) and
§11.7 (strict and coalesced eligible; mount-ID lookup; reasons and remedies;
`relatime` consequence), ADR 001 (access-time evidence, scope wording, default
operation, consequences), and roadmap 1.2.2 (detection evidence criterion).
Check that "certif" survives only for Cargo lock-protocol rows. Validation as in
`EP-M1`, with the full `INV-ELEMENTS` reading. Commit subject: "Let scan roots
decide, with no certified filesystem types".

### `EP-M8` owner decisions D14 and D15 (added after `EP-M7`)

Implements D14 and D15. Edit ADR 001 (Status summary, decision drivers,
Decision outcome, Access-time evidence, Default operation, Consequences),
design §§11.1, 11.3, 11.5, 11.7, and 11.9, roadmap R3 and tasks 1.1.2, 2.2.1,
and 4.1.2 with the section 5 and 6 ideas, `docs/contents.md`, and the proposed
TOML. Leave `combined-sweep-cases.json` and have roadmap 1.1.2 name its cases.
Check that "inherit" survives only for file descriptors and the "not inherited"
statements, and that "sub-day" and "22 hours" survive only in history.
Validation as in `EP-M1`, with the full `INV-ELEMENTS` reading and churn at
most 600. Commit subjects: "Set artefact age in whole days and name Cyclopts
and XDG config" and "Record owner decisions D14 and D15 in the 1.1.1 plan".

### `EP-M6` closure

Run `make all`, `make markdownlint`, and `make nixie` through the gate wrapper,
sequentially. Run `coderabbit review --agent` from the worktree; if it reports
`reauthentication_required`, record the review as owed. Address every
still-valid finding in a follow-up commit within the budgets. Complete
`Outcomes & retrospective`, record `L-NO-WEAKEN` in `Decision log`, set status
to `COMPLETE`, and commit the plan update ("Record ExecPlan outcomes for
1.1.1"). Leave the branch for the root agent: no push, merge, or pull request.

## Milestones and plateaus

- `EP-M1` to `EP-M4`: each ends with design §11 more precise while ADR 001 is
  still `Proposed`; this is coherent, because §11 is the detailed proposal the
  ADR points to and each addition narrows or makes precise. Acceptance
  evidence: gates pass; anchor check `0 broken`; `INV-NO-CODE` empty.
  Conformance check: assigned decision recorded in §11; no guard weakened; ADR
  002 and §12 untouched; no interface, dependency, or persisted-format change;
  trace links current. Recovery: `git revert` the milestone commit. Remaining
  gaps: ADR status. Compatibility decision: none.
- `EP-M5`: ADR accepted, status consistent everywhere. Acceptance evidence:
  `INV-STATUS`, `INV-SECTIONS`, `INV-ELEMENTS` green; gates pass. Conformance
  check as above, plus every success-criterion element present. Recovery:
  `git revert` the commit restores `Proposed` everywhere together. Remaining
  gaps: CodeRabbit review. Compatibility decision: none.
- `EP-M6`: closure. Remaining gaps: none in scope; executable contracts belong
  to roadmap 1.1.2 onward.

## Concrete steps

Working directory for everything is the branch's dedicated worktree, `$WT`. Let
`GATE` be the operator's gate wrapper (it runs a command under a shared slot
and memory cap) and `SCRATCH` a scratch directory outside the repository. Logs
go to `$SCRATCH/evidence/gates/`.

After every milestone (`EP-M1` to `EP-M6`), sequentially:

```bash
set -o pipefail
L=$SCRATCH/evidence/gates
mkdir -p "$L"
make fmt 2>&1 | tee "$L/fmt.log"
"$GATE" -m 16G make check-fmt 2>&1 | tee "$L/check-fmt.log"
"$GATE" -m 16G make markdownlint 2>&1 | tee "$L/markdownlint.log"
"$GATE" -m 16G make nixie 2>&1 | tee "$L/nixie.log"
git diff origin/main --stat -- rust_cleanup tests scripts examples .github \
  pyproject.toml uv.lock Makefile docs/adr-002-process-lifetime-build-tree-leases.md docs/design \
  ':!docs/design/artefact-policy-proposal.toml'
# TERMS: INV-TERMS unqualified-"lease" check (script kept in the scratchpad)
python3 -I "$SCRATCH/experiments/terms.py" docs/design-doc.md \
  | tee "$L/terms.log"
# INV-FIGURE2
grep -c 'Take next oldest group' docs/design-doc.md
grep -c 'Take next group in unit-batched order' docs/design-doc.md
# S12: INV-S12-UNCHANGED extraction compare
S12='/^## 12\./,/^\[\^cargo-clean\]/p'
git show origin/main:docs/design-doc.md | sed -n "$S12" > "$L/s12-base.txt"
sed -n "$S12" docs/design-doc.md > "$L/s12-head.txt"
wc -l "$L/s12-base.txt" "$L/s12-head.txt"
diff "$L/s12-base.txt" "$L/s12-head.txt"
```

Expected: each gate exits 0; the `git diff` prints nothing; `TERMS` ends
`7 unqualified` before `EP-M3`, `1 unqualified` after `EP-M3`, and
`0 unqualified` from `EP-M4` on; the two `INV-FIGURE2` counts are `1` and `0`
before `EP-M4` and `0` and `1` from `EP-M4` on; both `s12` files have about 100
lines (more than 50); the final `diff` prints nothing and exits 0. Run this
block after every milestone `EP-M1` to `EP-M6`. `make fmt` must leave no diff
outside the files this milestone edits; if it reformats an unrelated file,
revert that file and record it.

At `EP-M0` (baseline) and `EP-M6` (final), additionally:

```bash
"$GATE" -m 16G make all 2>&1 | tee "$L/all.log"
```

Expected: exit 0, pytest reporting all tests passed with no new failures
relative to the `EP-M0` baseline.

Commits: write each message to a file in the scratchpad and use
`git commit -F <file>`; check `git log -1` afterwards.

## Validation and acceptance

Acceptance is behaviour a maintainer can verify by reading and by commands:

- `grep -n -A4 '^## Status' docs/adr-001-combined-target-and-artefact-cleanup.md`
  prints the heading, a blank line, the exact line `Accepted (2026-12-16).`, a
  blank line, and the start of the summary; the command below prints `1`:

  ```bash
  grep -c -x 'Accepted (2026-12-16).' docs/adr-001-combined-target-and-artefact-cleanup.md
  ```

- `grep -n '^## ' docs/adr-001-combined-target-and-artefact-cleanup.md` lists
  Status, Date, Context and problem statement first and no "Outstanding
  decisions".
- The status grep in the `Verification plan` prints no lines.
- `INV-ELEMENTS` checklist, each line passing only if both documents state the
  same rule:
  - Profile shapes and layouts: ADR "Supported compatibility scope" ↔ §11.2.
  - Orphan and unknown preservation: ADR "Preservation…" ↔ §11.2 bullets.
  - Per-unit age-rule basis: ADR "Access-time evidence" and §11.2 both cite
    the `EP-M0` atime-refresh probe (Cargo 1.100.1) with the same date: the
    date `EP-M0` ran `R1`–`R4`, as recorded in `Surprises & discoveries`.
  - Atime limitations and capability: ADR "Access-time evidence" ↔ §11.7,
    both stating that strict and coalesced mounts are eligible, that the mount
    is found by mount ID and cross-checked with `statvfs`, that disabled,
    unreadable, or conflicting evidence preserves and is reported with what to
    change, that the artefact age is whole days (`2d` by default, not
    inherited, `1d` allowed with its brief overshoot under `relatime`) with
    rebuild as cost, not safety, and that btrfs is unverified and tested by
    roadmap 1.2.2 (D13, D15).
    Neither says "can be eligible between builds", and neither contains a
    per-filesystem-type certification rule.
  - Default combined operation: ADR "Default operation" ↔ §11.3, both saying
    partial cleanup applies under the scan roots with one global switch and no
    per-filesystem setting, with no
    condition attached to the default or to roadmap 5.1.1 in the ADR, §11.6,
    or §11.8.
  - Lease composition: ADR "Composition with build-tree leases" and
    "Consequences" ↔ §§11.5–11.6, both stating that the veto, acquisition,
    and batch apply to the whole reclaim unit, possibly spanning several
    targets, as a deliberate narrowing of R5; both stating the nesting
    (build-tree lease outer per batch, profile guard inner per group, both
    without waiting); both naming 3.2.1 and 4.1.1, not 3.1.1, as the tasks
    that take the build-tree lease, with no review step.
  - Terminology: ADR "Profile mutation guard" ↔ §§11.4, 11.6, 11.9: "profile
    guard" for the per-group Cargo lock set and "build-tree lease" for the
    ADR 002 lease; the §11.9 coverage paragraph lists both "profile guard
    state" and "build-tree lease state"; both the ADR and the §11.6
    bridging sentence map roadmaps 3.1.1, 4.2.1, and 4.2.2 and the contract
    file's `lease_state` to the profile guard and name 1.1.2; `TERMS`
    prints `0 unqualified`.
  - Figure 2 ↔ §11.5: the `Groups` node reads "Take next group in
    unit-batched order", §11.5 defines unit-batched order, and no node states
    a strict global oldest-group order; `make nixie` passes.
  - Preview representation: ADR "Composition with build-tree leases" ↔
    §11.8, both stating that lease-vetoed groups, groups of a unit that
    contains any planned whole-target operation in that filesystem plan, and
    batch-capped groups are preserved, not planned, in a preview; both stating
    that every group taken uses one slot whatever its outcome; and both naming
    1.1.2 as the task that fixes the preview representation. The ADR and
    §11.6 also name 1.1.2 for the numeric batch bounds, and neither leaves the
    slot rule itself to 1.1.2.
  - Deferred scope: ADR "Deferred scope" ↔ §11.10.
- `docs/users-guide.md` and `docs/v0-1-0-migration-guide.md` are unchanged
  (`git diff origin/main --stat` lists neither).
- `docs/roadmap.md` shows `- [x] 1.1.1.`, and
  `git diff origin/main -- docs/roadmap.md` touches only the following; every
  other task is unchanged:
  - the introduction's statement that ADR 001 is accepted, and the 1.1.1
    checkbox;
  - the wording that replaces inherited TTLs with a whole-day artefact age
    (D15): the introduction, the R3 row, the heading of 2.2, the ideas of
    phases 5 and 6, and tasks 1.1.2, 2.2.1, 4.1.2 and 5.1.1;
  - the evidence added to the success criterion of 1.2.2 (D13); and
  - the access-time rule added to the success criterion of 2.1.2 when `main`
    was merged.

Quality criteria: `make all`, `make check-fmt`, `make markdownlint`, and
`make nixie` pass; no test, lint, or typecheck regressions against the `EP-M0`
baseline. Quality method: the gate commands in `Concrete steps`, run
sequentially through the gate wrapper, plus `coderabbit review --agent` (or a
recorded owed review).

## Idempotence and recovery

All edits are text edits to tracked files; rerunning a milestone after
`git checkout -- <file>` is safe. Gates are read-only except `make fmt`, which
is idempotent. The `EP-M0` probe lives in the scratchpad and is deleted after
use; rerunning it in a fresh directory is safe. To abandon the branch,
`git reset --hard origin/main` inside the worktree restores the base (only
after confirming no other agent uses this worktree).

## Artefacts and notes

Reconnaissance transcripts (planning time, 2026-12-13):

```plaintext
$ cargo --version
cargo 1.100.1 (3acc79c0c 2026-11-05)
$ rustup toolchain list | head -3
stable-x86_64-unknown-linux-gnu (active, default)
stable-2026-03-26-x86_64-unknown-linux-gnu
stable-2026-05-28-x86_64-unknown-linux-gnu
$ git rev-parse origin/main
7879c7dd8530dbf774989de9e8ee6bd2950d29b1
$ leta grep reclaim_unit | head -1
rust_cleanup/lease_identity.py:219 [Function] reclaim_unit
```

`EP-M0` summary (2026-12-16, Cargo 1.100.1): the transcripts and red-check
outputs are kept outside the repository; their results are recorded in
`Surprises & discoveries` and `Progress`. Base red checks on `7879c7d`: the
status grep printed `Proposed.` and `0` exact matches of the accepted line, and
the three "proposed ADR 001" lines (`contents.md:34`, `developers-guide.md:6`,
`roadmap.md:8`); the ADR listed `Outstanding decisions`; the anchor check
printed `0 broken` and, on a scratch copy with one anchor changed, `1 broken`
naming it (first script; superseded by the corrected one in `Revision note`);
the `S12` extraction printed 100 lines for each side and an empty diff, and
four differing lines when `exclusive` was altered in a scratch copy; `TERMS`
printed the seven expected sentences and `7 unqualified`; the `INV-FIGURE2`
greps printed `1` and `0`; `INV-NO-CODE` was empty.

## Interfaces and dependencies

No code interface, dependency, configuration key, persisted format, or CLI flag
changes. Documentation interfaces preserved: the ADR filename and every design
§11 heading (anchor targets). New documentation content lives inside existing
§11 subsections and the ADR; no new files are created other than this plan.

## Revision note

- 2026-12-13: Re-scoped first-round plan replacing the archived over-scoped
  plan (six review rounds). Reuses its semantic decisions on profile shapes,
  Cargo layouts, atime capability, the cumulative lock rule, and per-(reclaim
  unit, filesystem plan) lease composition with batch bounds; drops all
  later-task gate machinery by owner decision. Remaining work: approval, then
  `EP-M0` to `EP-M6`.
- 2026-12-13 (round 2): Resolved design-review blocking points. B1: added
  `OBL-ATIME-REFRESH` and `EP-M0` go/no-go probes `R0`–`R4` (strict-atime
  `/tmp`, backdated fingerprint children, no-op build, incremental build, no-op
  check, release-unit negative control); no-go blocks the plan and escalates
  D3; the result is cited by §11.2 and the ADR. B2: D7, `EP-M2`, and ADR item 8
  now state the 24-hour `relatime` window against the 2-hour, 10-minute, and
  2-minute defaults as rebuild churn, not a safety failure, and the btrfs
  `unavailable` consequence. B3: dropped the undefined 5.1.1 condition from D5,
  `EP-M4`, and ADR items 10, 11, and 14; D10 states the default unconditionally
  and routes any shortfall to a future ADR amendment. B4: D5, the §11.6 lease
  paragraph, and ADR Consequences state that the veto, acquisition, and batch
  are unit-wide and deliberately narrow R5. B5: `EP-M4` adds one §11.8 sentence
  (lease-vetoed and batch-capped groups are preserved, not planned, in a
  preview) and names 1.1.2; `L-NO-WEAKEN` and `INV-ELEMENTS` gained matching
  lines. B6: replaced the vacuous `§12` grep with the `S12` extraction compare
  plus a seeded negative control, run after every milestone. B7: one status
  form, `Accepted (2026-12-13).`, used by every check. The documentation limit
  rises once, before approval, from 420 to 460 lines for the added in-scope
  text. Remaining work is unchanged in order: approval, then `EP-M0` to `EP-M6`.
- 2026-12-13 (round 3): Resolved design-review blocking points. B1: the
  `EP-M0` probe now tests D3's rule exactly. Go is "the newest `fingerprint/`
  child atime of each reused unit exceeds `T0`"; per-child results (for example
  `invoked.timestamp`, which Cargo compares by mtime) are information only;
  `R4` is symmetric ("each release unit's newest child atime is still the
  backdate"). Every unit is named by role and identified by fingerprint child
  names: `W` (`widget` library), `B` (`probe` binary), `S` (build-script
  compile), `R` (build-script run), with release and check-mode counterparts.
  Each step lists which units it expects to reuse and which to rewrite (in `R2`,
  `B` and `R`, because `build.rs` prints no `rerun-if` directive), and
  rewrites are detected by child mtime rather than assumed. B2: D7, `EP-M2`,
  ADR item 8, the risk entry, the `INV-ELEMENTS` line, and the BDD scenario now
  state the `relatime` duty-cycle bound (eligible for up to 24 h − `T` of every
  24 hours, about 22 hours a day at the 2-hour default), its consequence for
  hot dependency groups, and that it is the decisive input to roadmap 1.2.2's
  `relatime` certification; "can be eligible between builds" is banned by a
  grep. B3: new D11 and `INV-TERMS` (a scratchpad script that flags 7
  unqualified "lease" uses in §11 at base and must reach 0); `EP-M3` qualifies
  the §11.4 row, three §11.6 sentences, and the §11.9 "Build exclusion" row as
  "profile guard" and notes that roadmap 3.1.1's "profile mutation leases" are
  profile guards; `EP-M4` states the nesting (build-tree lease outer per batch,
  profile guard inner per group, both without waiting, in a launched build's
  order) and qualifies the remaining two uses; the lease-wiring review before
  3.1.1 is dropped and replaced by naming 3.2.1 and 4.1.1 as the tasks that
  take the build-tree lease. B4: `EP-M4` must relabel Figure 2's `Groups` node
  to "Take next group in unit-batched order", with `make nixie` and the
  `INV-FIGURE2` greps in its validation and a Figure 2 ↔ §11.5 line in the
  `INV-ELEMENTS` checklist. The documentation limit rises a final time, before
  approval, from 460 to 500 lines. Remaining work is unchanged in order:
  approval, then `EP-M0` to `EP-M6`.
- 2026-12-13 (round 4): Resolved design-review blocking points. B1: the
  §11.9 coverage dimension "lease state" is the profile guard (the contract
  file's `lease_state` takes the §11.6 results `busy`, `unsupported`, and
  `acquired`), so it is no longer relabelled "build-tree lease state". `EP-M3`
  renames it "profile guard state" and `EP-M4` adds "build-tree lease state"
  beside it, keeping both dimensions. D11 now classifies uses by what they
  guard and covers profile-guard uses of "lease" in texts this task may not
  edit (roadmap 3.1.1, 4.2.1, and 4.2.2, and the JSON `lease_state` and
  `release-lease-...` outcome); the single §11.6 bridging sentence, and ADR
  item 9, map each to the profile guard and name 1.1.2 as owner of any field
  rename. `INV-TERMS`, its script exemption (now keyed to the sentence naming
  both 3.1.1 and 1.1.2), and the expected counts (7, then 1 after `EP-M3`, then
  0) were updated and checked against scratch copies of §11. B2: the §11.4
  "Profile mutation guard" cell becomes "An acquired profile guard: the
  supported Cargo lock set, released after the group attempt; not a build-tree
  lease." (114 characters, inside the column), keeping "supported" and
  "released after the group attempt"; `L-NO-WEAKEN` names the §11.4 row and the
  §11.9 dimensions explicitly. A new risk entry records the relabel hazard. The
  documentation estimate rises from about 436 to about 440 lines, inside the
  unchanged 500-line limit. Remaining work is unchanged in order: approval, then
  `EP-M0` to `EP-M6`.
- 2026-12-16 (round 5): Owner approved the plan, including D3 and D5, with the
  round-4 blocking point B1 to be fixed by hand and reviewed once more. B1 (a):
  D5, `EP-M4` (§11.6 and §11.8), ADR item 10, and `INV-ELEMENTS` state that
  every group taken from a unit's unit-batched sequence uses one group-count
  slot whatever its outcome, so the cap is fixed by the plan; roadmap 1.1.2
  fixes only the number. B1 (b): the artefact-stage veto is worded as "a
  reclaim unit that contains any planned whole-target operation in this
  filesystem plan", fixed at planning time instead of by a run-time attempt
  (`Reclaimer._delete_candidate` calls `try_exclusive` first, and recovery may
  instead suppress the artefact stage; neither path attempts the groups). The
  case is added to the §11.8 preview sentence and ADR item 10, its throughput
  consequence to D5, §11.6, and ADR item 14, and both rules to `L-NO-WEAKEN`
  and two new BDD scenarios. The documentation estimate rises from about 440 to
  about 454 lines, inside the unchanged 500-line limit. Remaining work: one
  final review round, then `EP-M0` to `EP-M6`. The ADR status line uses the
  approval date, `Accepted (2026-12-16).`, everywhere it is checked, and the
  gate wrapper, probe, and log paths move from a deleted session scratchpad to
  the operator's gate wrapper and a scratch directory outside the repository.
- 2026-12-16 (final review): B1: the ADR, §11.2, and `INV-ELEMENTS` no longer
  cite a 2026-12-13 atime probe that had not run; they cite the date `EP-M0`
  runs `R1`–`R4`. The ADR Date matches its acceptance date, and the design
  header takes the date of its edit. B2: the preview acceptance line names
  1.1.2 for the preview representation, matching the text `EP-M4` prescribes.
  Advisories: one `terms.py` path, "build-tree lease acquisition" in the §11.8
  sentence, an impossible multi-target example removed from D5, and the
  checklist line count dropped. Remaining work: `EP-M0` to `EP-M6`.
- 2026-12-16 (review of the pull request): four minor findings. (1) Roadmap
  1.2.2 gains a success criterion: a certification decision for each filesystem
  type and atime class with its evidence in design §11.7, or an explicit
  statement that the step certifies none, with partial candidates preserved
  until a type is certified; this restates the ADR and design §11.7 and widens
  nothing. (2) Design §11.2 now says that only a profile built with the
  per-unit layout alone lacks `.fingerprint` and `deps`; a mixed profile can
  hold both. The ADR already said only that the per-unit layout keeps each unit
  in `build/<package>/<hash>/`, and the `Surprises & discoveries` line
  describes a plain build, so neither changed. (3) D8's first-person phrasing
  is now impersonal; no other first- or second-person pronoun remains in the
  branch's prose. (4) The anchor script skipped links whose target file was
  missing and read only `docs/*.md`, so `0 broken` could be wrong. It now
  covers subdirectories, resolves each target relative to its source, and
  reports a missing file or fragment as broken; seeded with one missing file
  and one missing fragment it printed `2 broken`, and it prints `0 broken` on
  the branch and on base `7879c7d`, so the earlier `0 broken` results stand and
  no link was broken before or by this branch. `INV-ANCHORS` and its
  non-vacuity step were updated to match.
- 2026-12-16 (owner decision D13, `EP-M7`): the owner changed ADR 001 so that
  scan roots decide where partial cleanup runs. Removed: per-filesystem-type
  certification (the "no type is certified" rule, the `relatime` certification
  decision, the `st_dev` key, the btrfs limitation, and the roadmap 1.2.2
  certification criterion added on 2026-12-16). Added: D13, the mount-ID lookup
  with its evidence, the `relatime` consequence with remedies, a replacement
  roadmap 1.2.2 criterion, the risk and axiom changes, and a scenario. Marked
  as superseded: D7 in part, the D12 §11.7 sentences, and the `EP-M2` and
  `EP-M5` prescriptions. The earlier review round's statement that roadmap
  1.2.2 gains a certification criterion no longer holds. The anchor result is
  unchanged. Documentation churn is 496 of 500.
- 2026-12-16 (owner decisions D14 and D15, `EP-M8`): the owner chose Cyclopts
  and the XDG config directory (D14) and made the artefact age whole days with a
  `2d` default, independent of the mode (D15). Removed: the inherited artefact
  TTL, the `d` unit as an override of an inherited TTL, the sub-day warning,
  and the 22-hours-a-day consequence with its "longer `stale_after`" remedy.
  Added: D14, D15, the `EP-M8` section, a replacement risk and BDD scenario,
  and the lead's changes to the limits (documentation churn 600 lines and 6
  files, the proposed TOML as the sixth file). Marked as superseded: the D13
  sentences on the inherited-TTL default, the remedy, and the warning; D10 in
  part; the D7, `EP-M2`, and ADR item 1 and 8 wording. The contract cases file
  is unchanged and roadmap 1.1.2 names the cases. Documentation churn is 600 of
  600.
- 2026-12-17 (merge of `main`): `main` gained ADR 003 and ADR 004. ADR 004's
  fallback opens fingerprint records, which design §11.7 forbids for an age
  calculation because an ordinary read renews the access time. Design §11.7 now
  requires that reader to use `O_NOATIME`, or to mark the target's access-time
  evidence as unavailable, and roadmap 2.1.2 gains the matching success
  criterion. A trial on XFS mounted with `relatime` confirmed both halves: a
  read with the flag left the access time alone, and a read without it did not.
- 2026-12-17 (review of the pull request): two findings. (1) Design §11.3 still
  said that the duration defaults are shared, and roadmap 5.1.1 asked for "the
  same effective TTL"; both contradicted D15 and now state separate limits. (2)
  `INV-NO-CODE` and the roadmap acceptance check predated `EP-M7` and `EP-M8`,
  so neither could pass. The first now excludes only the approved proposal
  file, and the second names the approved roadmap changes.
- 2026-12-17 (completeness assessment of the pull request): two findings. (1)
  Documentation churn was 624 lines against a limit of 600, and the
  retrospective said that no tolerance was reached. The merge of `main` added
  the access-time rule of design §11.7, and the review corrections added the
  rest. The lead raised the limit to 660, and the retrospective records the
  breach. (2) Design §11.9 presented every contract case as fixing the rules.
  It now names the cases that are stale and says that §11.3 governs until
  roadmap 1.1.2 rewrites them.
