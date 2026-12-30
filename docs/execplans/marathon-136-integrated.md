# Carry current lease startup into the combined command

Roadmap 4.2.1, PR136. Supplement the [existing plan](marathon-4-2-1-custody.md)
under standing authorization. Preserve e25fbf8c62f39ca615c3a954e5b9405b9e36eae7
on its original ref. It contains PR103 add5c19d and PR125 39fce73d. Its PR114
base e66fd391 lacks eight commits through
44adc54347f4fce8c8371053eacd842fc3385a96. The latter passed hosted tests and
has no open review thread. Its outstanding change request prevents claiming
approval. Preserve PR135 as the immediate base. Use the existing handoff,
inspection and start ports under ADR 001 as amended, design sections 9.1 and 11
and the neutral agreement in Buildlimits 138.

## Invariants and review

For every admitted unit, either responsibility remains with the launcher or the
accepted custodian holds it until the last writer stops. A missing reply cannot
establish the latter. Neither successful startup nor a completed observer
establishes release. Keep legacy and strict paths distinct and retain refusal
if custody is uncertain. Both whole and group work require the same live
identity and writer checks. A fenced unit cannot earn a mutation, a usage
observation for removal or a completed group. Preserve earlier process and
guard checks, including the live registry name after acquisition, and the
original interruption on secondary failure.

- [x] EP-C1. Challenge the seven trial conflicts in the two guides, launcher,
  handoff, events and two custody suites. Reconcile PR114 by forward merge,
  retaining PR125 repeated-right handling and PR103 startup guarantees. Inspect
  the automatically merged planning, reclamation and registry calls. Check
  compatibility, preflight, cancellation, unknown outcomes, rollback, marker
  collisions and real held descriptors. Run the gates below. This is a producer
  integration checkpoint until the combined predecessor lands.
- [ ] EP-C2. Adopt qualified PR135 once. Derive the fenced matrix afresh with
  the normal observation rule. Compare the bounded product and independent
  exclusions. Reject missing witnesses, early reads, pre-entry reads, false
  completion and stale receipt pins. Use fresh MATRIX_SOURCE and MATRIX_OUTPUT
  under the scratch lease for make verify-matrix-controls and make
  verify-matrix. Verify exact collection and exits as in the original plan.
  Repeat make verify-contracts, then the gates and hosted review.
- [ ] EP-C3. Repeat the installed compatibility and applicable Cargo lanes
  on pinned sources and fresh owned stages. Bind both revisions and the exact
  wheel. Use only an isolated Podman fixture for account or service scenarios.
  Keep native concurrent acceptance open until matched Buildlimits admission,
  the agreed peer lifecycle, positive reclamation, recoverable rebuild and
  independent teardown are witnessed. The earlier consumer at 41cce933 cannot
  qualify 75d4ee7e. Coordinate with Buildlimits 167 and 168. Do not introduce
  another handoff, change the default or deploy.

Use make fmt, inspect staged CodeScene, then make check-fmt, typecheck, lint,
test with two workers under the shared lock, audit, markdownlint and nixie.
Preserve both parents and logs on failure. Stop the affected lane on ownership
loss, ambiguous participation or a changed pin. Retire only positively owned
fixtures after all workers stop and identity checks pass. Never start the
companion against the host user manager. Carry exact results in the leased
ledger. Do not infer native qualification from synthetic locks or coverage.

## Review 8209044257

Retain PR103 stream preparation before parsing, byte-preserving unit output,
marker collision checks, dead diagnostic streams and leased and unleased
process controls. The incoming descriptor selector fails both repeated-number
strict cases in the private replay. Retain the PR125 transaction, including
both initial flag states and attempted restoration on a later failure. Test the
original registry name even on a busy flock. Check actual pending links with
the new explicit kernel and reporting arguments in the matrix fixture. An
injected enum cannot establish physical protection. Keep the combined companion
barrier and identity checks. Defer execution of that opt-in service fixture to
Podman.

## Review 8209372661

The first integration retained the original writer and scope barriers but
omitted PR114's second sweep after both owners and the writer exit. Before
manually recovering a known fixture link, require the same pending identities,
no lock holder, one remaining target, zero removals, the exact pending reason
and unchanged output inode and bytes. The standalone test uses real locks,
links and a second receipt directory. It failed without the second sweep and
passed with it. Its detector and Cargo probe are deterministic. The installed
writer, empty scope and actual Podman companion still require separate proof.

The producer checkpoint bfc7b28f passed all seven local gates with 3893 tests,
810 skips and ten snapshots. Its 239 deprecation warnings concern fork in
multithreaded test processes. The two companion scenarios were skipped. Do not
infer transport safety from this source test.

## Integrated matrix rehearsal

Review 8209738216 accepted the additional post-writer protection check at
b9705c55. On the joined tree the former matrix pins failed before collection
could earn credit. Deriving the new plan independently gave 330 reduced
reachable pairs, 101 rows, 656 setup pairs and 1054 reachable pairs out of
1311. An incorrect property count failed separately even when every row was
present. The inventory enumerates 110 generated functions. Check the actual
receipt and all terminal phases again on the committed candidate.

The join exposed a 401-line batch suite and a second copy of the custody status
mapping. Keep the successful bound-unit check before delegating all refusals to
the existing lease protection reason. The shared mapping gives unknown for an
acquired status with a missing or wrong holder. Retain the dedicated fenced,
busy, unknown and both invalid acquisition tests. A named expected order keeps
the full ordering assertion within the module limit.

## Joined candidate

The [joined receipt](../design/combined-custody-2026-12-30.md) records the
local EP-C2 controls and the serial portion of EP-C3 at 6c7bb26d. The first
lint run rejected the oversized test module. The next seven gates passed. Keep
hosted review and managed acceptance separate. No service or account fixture
ran in this lane.

### Carry the installed verifier into the custody candidate

Join PR135 at bcc12579. Verify ancestry of the PR134 launcher and runtime
repair at 46b13a2e and compare the verifier and admission fixtures byte for
byte with 4a70011f. The custody runtime must remain identical to e27909c4.
Repeat the seven gates and CodeScene. Retain the pressure reread controls from
EP-X4. The earlier serial receipt remains historical. PR144 must pass the
independent runtime to both callers and repeat qualification. No claim about a
managed writer follows from these source tests.
