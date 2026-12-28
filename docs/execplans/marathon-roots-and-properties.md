# Qualify root coverage and generated properties for 4.2.2

This living ExecPlan binds the independent work on 1.2.3 and issue #122 to the
supervised 4.2.1 stack before qualifying many-agent workloads in 4.2.2. The
owner authorized execution and takeover of the stopped stack. Keep both
incoming histories. No deployment, plugin or extension is part of this join.

## Purpose and context

A busy home can have projects under any of five declared roots. An apparently
successful cleanup that saw only two roots can hide unresolved pressure.
Conversely, expanding discovery must confer no deletion authority. Preserve the
physical reclaim-unit veto and the choice of explicitly empty roots. Follow
design §§9.1 and 11, ADR 001 A1–A3, ADR 002, the repository layout, and the
existing inventory, root and custody plans and guides.

## Progress

- [x] Rehearse each merge independently on the earlier pressure candidate.
- [ ] Recheck remote heads and review the actual integrated candidate.
- [x] M1. Merge the generated baseline properties and qualify their controls.
- [ ] M2. Merge root selection, qualify both strategies and update receipts.

## Prerequisites and decisions

Base marathon-roots-and-properties on marathon-4-2-1-custody after M3. Join the
independent properties and roots before building the final wheel. Custody M4
and live 4.2.2 qualification remain open on the joined runtime. Start with a
clean git donkey worktree. Use a renewable git scratch lease for logs and
temporary receipts. Keep disposable build output within its own checkout.
Preserve #117 at `90d71d2b59b214fffc4d3a828ae4e998098da7b7` and #124 at
`2590a02790e06ebc8bbb2b21a50e7b928ebc30c3`. Verify their bases and review state
again before each merge. If either moves, compare the changed scope and
requalify. Use git merge --no-ff --no-commit and inspect each conflict. Commit
and push the planning checkpoint first. Push each subsequent commit. Target the
immediate predecessor in a draft PR. No history rewriting.

## Proof sketch and reuse

Root selection has three mutually exclusive sources in decreasing priority.
Nonempty positional roots win. Otherwise a configured list wins, even when
empty. Otherwise choose exactly the ordered default tuple. Deduplicate only as
specified in #124. Scanning an absent default can add diagnostics but no
candidate. A discovery failure must stop before mutation. A second path to a
candidate must never create a second operation. Neither a new root nor higher
pressure can turn uncertain evidence into permission. For a frozen plan, remove
a whole target or select eligible groups in its retained unit, never both.
Check a nonempty independent deletion so universal refusal cannot pass. Use
existing CLI, discovery, registry, group and matrix helpers. Document any
missing abstraction and its reuse boundary after searching the repository.
Python properties and direct filesystem witnesses exercise these contracts. A
second implementation for Verus would leave the integration untested.

## M1. Restore the generated baseline

Merge origin/baseline-helper-properties. Preserve the verification inventory
and inherited property tests from every branch. Use dataclasses.replace on the
injected run to keep usage and detector ports while applying the CLI mode. Bind
both required locks through the existing profile helper. Check the failure with
a missing required lock before relying on a positive removal. Run the generated
baseline, removal, combined recovery and CLI suites, the inventory test and
make verify-contracts. Inspect counterexamples. Retain a named regression for
each distinct defect. Do not relax ctime comparisons.

## M2. Bind the five roots to supervised cleanup

Merge origin/issue-122-root-coverage. Carry the M2 repair at `e946f30`,
including the selected-name context and late scope checks. Keep root selection
and origin before the invocation lock. Keep one run, one inventory and the
shared telemetry finish path. Check every combined result field and legacy
unpacking. Preserve solver dependencies. Check for duplicate TOML tables or
repeated lock entries and run uv lock --check --offline before invoking the
gates.

Use private HOME and XDG paths. Compare the literal sequence ~/.lody/repos,
~/Projects, ~/scratch, ~/worktrees and ~/work to the declaration. Under each
root use a real pending fence with no kernel holder and verify preservation of
the whole unit and partial descendants. Require independent reclamation,
exclusive reacquisition after release and a fresh successful replay. Check
absent roots, aliases, empty configuration, replacement by positional paths,
permission failure and bounded counters without widening to home. Exercise dry
preview, disabled artefacts, enabled mutation, status 3, command snapshots and
structured records. Reject a dropped fifth root, ignored empty list,
double-counted alias, lost reason and a skipped scan error independently.
Replay make verify-matrix-controls and make verify-matrix with a fresh receipt.
Rebuild the installed wheel before transferring any command evidence. Compare
df12-ansible and dev-env-rocky #576 pins without changing a managed host.

## Validation, recovery and handoff

At both milestones run make fmt, make check-fmt, make typecheck, make lint,
make test with two workers, make audit, make markdownlint and make nixie in
order. Run CodeScene delta on the staged result. Track skipped lanes and
separate native and installed acceptance. A failed gate blocks the milestone.
Stop on capacity or admission loss. Keep the failure receipt and owned fixture
until safe teardown is demonstrated. Abort only the current uncommitted merge
after recording recovery evidence. For pushed work repair forward. A rollback
to explicit previous roots must retain pending-link protection and drain
participants before any older cleaner runs.

## Surprises and outcomes

The earlier #117 rehearsal exposed an ineligible positive fixture. The #124
rehearsal duplicated a TOML section and lock record. Both results require
rechecking on this parent. Record exact parents, tests, controls, resources,
receipt hashes, teardown and review outcomes here at each milestone. The joined
runtime becomes the comparison subject for 4.2.2. No historical installed
result qualifies a changed runtime.

### Root integration review

The new request dispatch in #124 predates partial removal. Preserve the
existing preview and report renderer. Set the effective run's prune_groups to
bool(args.overrides.artefacts) and not args.dry_run. Rebind the literal
expectation in tests/test_combined_cli_roots.py only at this merge. Separate
the stale whole and retained partial subjects into independently fenced units
under each root. Otherwise the whole-unit veto could mask partial eligibility.
Use a private alias to home or its parent as a rejection control distinct from
a valid duplicate. Retain the two-root unentered holding-directory regression.
Distinguish selected, fully scanned, withheld and failed counts, including an
inspection failure before locking and a failed walk after selection.

### Reviewed dispatch and fixture details

Keep loader_values(args.overrides), dataclasses.replace on the injected ports,
correlated events, render_groups and render_preview. File enabled alone cannot
authorize mutation in this phase. Verify --artefacts deletes eligible groups
and --no-artefacts preserves them. The incoming properties' remove_whole helper
intentionally bypasses selection. Do not treat it as an eligibility proof.
Build required locks with the existing profile helper.

The #124 repair passed 74 affected tests and all eight gates with 2,053 passes.
Its installed wheel passed fallback, configured replacement and empty
selection. Service acceptance is still blocked by the inactive user manager.
Carry roots_selected through the combined CLI so post-selection redirection
cannot be silently canonicalized again. Preserve direct library aliases.

M1 focused cases passed 33 tests. The first full run passed 3,788 cases and
found only the two missing property inventory rows. Add both named properties
with their actual scope and limitations. The generated unit helper qualifies
removal membership, with both required locks present. It does not qualify
production eligibility or concurrent writers.

M1 completed at c522a189 with all eight gates and 3,789 passing tests, 810
skips and ten snapshots. M2 merges e946f30 while retaining solver dependencies,
loader_values, all group fields and vocabulary, frozen root names, bounded
unread-evidence warnings and the shared sweep finish port. The lockfile passed
offline validation. Eighty focused cases passed. Ten further cases cover whole
and partial pending custody in both layouts under each default root. They
require independent removals, an untouched outside project, release
verification and fresh successful reclamation. Three new root-accounting
properties bring the inventory to 110.

The M2 source checkpoint passed all eight gates with 3,839 passes, 810 skips
and 11 snapshots. The
[serial receipt](../design/combined-root-matrix-2026-12-28.json) binds 158
cases and 29 controls on the joined runtime. Installed qualification remains
open. Push this source checkpoint before preparing its private remote
installation. No default switch or managed deployment is included.

### Carry and native source companion boundary

Forward-merge #136 `cb70631c`, including #134's quoted UV header verifier and
source-bound installed Cargo/compatibility receipts. These test-only changes
leave runtime tree `c3e80c3deea72f5a286e995a85b523b28b5657ba` unchanged. The
joined source at `e7ff40db` passed both real systemd companion cases on Rohga:
ordinary completion and loss of the custodian plus supervisor while the writer
remains alive. The original held scope-events inode was required. The
independent target was actually reclaimed and the protected target was
reclaimed only after verified scope exit and lease recovery. See
[the source companion receipt](../design/source-companion-custody-2026-12-28.json).
The short session tree was checked and retired; failed missing-plugin and long
Unix-socket-path attempts remain recorded. The manager was degraded.

This is an editable installed-launcher and source-sweep witness with Python
writers, on a private one-token Buildlimits harness. It does not qualify the
wheel or concurrent Cargo. Resource maxima exclude systemd-owned workers. Do
not transfer it to current #114 `e66fd391`, which remains outside this
candidate. Repeat the installed boundary after the forward carry, using the
actual candidate identity and retaining all refusal controls.

### Installed companion checkpoint

On `240f46dc`, the installed wheel passed identity, 46 pinned upstream cases,
18 installed corpus cases, 11 legacy/refusal pairs and both real source and
installed systemd rows. The exact pins, measured resources, negative controls,
failed observer attempts and row teardown are in
[the installed companion receipt](../design/installed-companion-custody-2026-12-28.md).
The accepted rows retired their private units, runtimes and case trees. Failed
fixtures and the outer wheel stage remain for verified recovery and further
qualification. The earlier native Cargo receipt has a different runtime;
current native rebuild and managed concurrency acceptance remain open.
