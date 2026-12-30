# Qualify planning traversal observations (4.2.2 M1a)

## Purpose and accepted scope

This ExecPlan governs PR #138, the first bounded observation slice of roadmap
4.2.2. The complete delivery programme is retained in
[the concurrency programme](../design/concurrent-cargo-qualification-programme.md).
Later mutation timing, managed admission, native Cargo, resource comparison
and many-agent acceptance are separate stack deliverables. This PR cannot
complete the numbered roadmap task or enable combined operation by default.

The ordinary planning walk must provide one reusable inventory per accepted
target. Attribute calls at both production import sites and independently
observe actual directory listings. Preserve the existing baseline comparator,
which reads no activity, and prove the observer detects a real repeated walk
confined to one target.

## Progress

- [x] Reconcile the existing listing probe, planning property and both callers.
- [x] Commit planning checkpoint `9a5a164a` before implementation.
- [x] M1a. Implement and qualify the per-target planning observer, `27f62306`.
- [x] 28 December 2026: repair counter qualification at `8d773db6`; all seven
  local gates pass with 3,851 tests, 810 explicit skips and eleven snapshots.
- [x] On 30 December the joined source 1c64a2c3 and receipt 0ae61ff4
  passed the seven checks after formatting. See the
  [integrated evidence](marathon-138-integrated.md#joined-gate-results).
- [ ] Reconcile the final documentation head and formal review.

The initial source is #137 `e7ff40db`, runtime
`c3e80c3deea72f5a286e995a85b523b28b5657ba`. Its verifier and receipt carry
reached `240f46dc` before the implementation gates. The later
documentation-only receipt checkpoint `9104affb` is carried into this branch
without changing that runtime. Installed source/wheel custody evidence belongs
to its exact recorded candidate and does not establish native Cargo concurrency.

## Design and review basis

Reuse the existing child-only tests/listing_probe.py. The prior independent
observer review explicitly required watching both inventory imports, keeping
the historical audit denominator, distinguishing the constant comparator and
seeding a duplicate confined to one target. This slice implements those
recommendations. Its wrappers call the original production inventory and retain
the original collector and result. They grant no removal permission.

The user requested avoiding the unsupported Daybreak warning. Further agent
launches and bundled connectors remain suspended. Do not claim a new
independent review; obtain candidate-bound PR assessment and review through the
authorized Git/SSH workflow. No live pilot is part of this plan.

## Proof sketch and acceptance

A fixture has two independently named, accepted targets. Their complete names
relative to the private scan root are the expected inventory keys. With the
production reader, preview and disabled modes must each call one inventory per
target. The constant-reader comparator must call none. The original listing
series must agree between preview and disabled operation.

The extra-walk control repeats the first accepted target's real inventory once,
without feeding its collector twice. The one-per-target assertion must reject
its counts. Independently, subtract the normal audit series from the defective
one: the result must be exactly one additional listing of each directory in
that target, with no missing listing to hide it and none added in the other
target. Run both certified-layout fixture grammars. This checks traversal, not
Cargo compatibility or group eligibility.

The audit hook runs only in a child because Python cannot remove one. Each
subprocess has a fixed argv and a 25-second timeout. All targets and state are
private test fixtures. The command is a dry run and both physical targets must
survive. Existing generated planning-selection tests remain required. No source
counter or property establishes universal filesystem race freedom.

## Implementation and verification

Keep the original probe entry point and listing output. Add the full-target
inventory counter using restoring wrappers around activity.inventory_target and
artefact_preview.inventory_target. Reuse the existing command helper and
filesystem-directory oracle; document this test-only reuse in the developer
guide and repository layout. Add no production helper, telemetry or dependency.

The first new fixture failed before the planning boundary because its state
directory was absent. Create its owned state directories; keep the boundary
assertion. The focused repeat passed four cases, including both duplicate-walk
controls and the existing generated planning property. The implementation then
passed all seven local gates: 3,851 tests, 810 skips and eleven snapshots. The
two required hosted checks passed at `27f62306`. Native skips are blocked
qualification and are not counted as passes.

After the plan clarification and receipt carry, formatting preceded the seven
local gates on the joined subject. The generated selection property, absolute
admission controls and both duplicate-walk checks passed. CI and Act passed on
0ae61ff4. The implementation and bounded proof assessments were 8212953532 and
8212995854. Recheck any subsequent documentation head and keep this PR targeted
at #137 until it merges.

## Recovery and remaining obligations

Restore wrappers through their owning context. Every child must exit or hit its
bounded subprocess deadline. Keep failed logs in leased scratch and retire only
owned session fixtures after inspection. Preserve original branches and other
agents' work. No Cargo build, user-manager action, host pool change,
publication or deployment belongs to this slice.

The follow-on confirmed-effect observer has its own ExecPlan. The programme
retains the unanswered host-admission, native workload, process-freshness,
interruption and slow-leading-group obligations. Leave roadmap 4.2.2 unchecked
until all of its required deliverables and acceptance evidence exist.

## Counter qualification repair

CodeRabbit assessment `8150769025` identified a real gap at `0e2653d6`: the
duplicate path incremented the counter manually rather than traversing the
ordinary counting wrapper. A counter stuck at one could pass the control. Route
the duplicate through the same wrapper after setting its repeat guard, and
share the one-per-target assertion between normal and negative cases. This is
scope revision 3; it changes only the observer and its qualification.

A source mutation forced the ordinary counter to one. The old manual-increment
control incorrectly passed both layouts. The corrected wrapper control failed
both, exposing the broken counter. Restoring the reviewed source passed all
four focused cases, including the generated selection property. Record the
control distinction explicitly; the earlier spurious green is not evidence of
correct counting. At `8d773db6`, all seven local gates passed after formatting:
check-fmt, typecheck, lint, tests, audit, Markdown/spelling and Nixie. Both
hosted CI and Act checks passed. Native skips remain unqualified. The two
candidate-bound assessments cleared this repaired observation at scope revision
3; formal review remains outstanding.
