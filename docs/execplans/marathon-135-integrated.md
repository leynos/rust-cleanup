# Reconcile reached pairs with mode-independent group observations

Roadmap 4.2.1, PR135. Adopt [the original programme](marathon-4-2-1.md) and
fa08bc888dce3a71aea4e3cd2f7f366a0950e775 over PR134
698f2b45bbe52bbf3b99b1233c5e1adaafd1fd6d. Integrate once the immediate
predecessor contains both the mixed-state and installed qualifications. Retain
the original receipt on its source. The owner authorizes the execution of this
plan within design sections 5, 6 and 11, ADR001 as amended and ADR002.

## Proof and limits

The physical trace starts with the initial observation. In a real run each
entered group operation consumes one more observation, even on refusal inside
removal. Whole operations consume another only under a recovery watermark.
Hence a normal reread loss is reachable only through a group. An absent
baseline, dry run or pre-entry group veto cannot establish this pair. With
unchanged axes the normal and reread-loss pair should move from excluded to
reachable, raising witnessed pairs from 991 to 992 of 1214. Check this
prediction by independent enumeration before updating any receipt pin.

Keep the first-stage setup universe, the observed trace and the independent
exclusion derivation separate. Observe physical reads in order. A false count
alone cannot demonstrate execution. A failed normal reread must suppress a mode
write without status 3. Keep the later custody axes separate until PR136. No
new runtime policy, pressure simulation against real volumes, deployment or
unbounded process runs.

## Milestones

- [ ] EP-X1. Challenge this supplement and verify the old projection excludes
  the new legal pair. Reuse the matrix subject, timeline, independent pair
  rules and bounded receipt. Keep constants unchanged until the reduced
  product, observed universe and deterministic assignment agree.
- [ ] EP-X2. Integrate the qualified predecessor and check the actual normal
  loss trace with a real group. Generate and verify the new membership and
  witness digests. Re-run directed cases, generated forests and all process
  controls. Drop a sole witness, move a read before removal and suppress the
  normal observation in private copies. Require specific failures between
  passing controls. Reject skipped, duplicated or incomplete terminals.
- [ ] EP-X3. Use a fresh serial receipt directory in leased evidence. Keep
  project gates distinct from serial receipt collection. Run make fmt, staged
  CodeScene, check-fmt, typecheck, lint, test with two workers under the shared
  lock, audit, markdownlint and nixie. Check hosted results, exact parents and
  review. Keep historical fixtures and record bounded failure and teardown
  evidence. No additional runtime change. Review more than 120 new test lines
  or a new abstraction before expanding.
