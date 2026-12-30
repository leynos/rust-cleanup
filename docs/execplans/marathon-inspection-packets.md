# Review the bounded inspection packet independently (3.2.3 and 4.2.1)

## Decision and scope

Review 8216957387 found that PR151 at 922762ac added 1,596 net lines of Python
against PR150 at ab748fc4. Count additions minus deletions, including comments
and blank lines. This exceeds its 1,500-line review limit. Preserve the 520
lines of packet comparison and direct tests in a prerequisite on PR150. Include
the 16-byte release width from the worker, the generated inventory row and
developer guidance. Do not duplicate or rewrite the series. Join this precursor
by merge into PR151 and change its base there. This costs another review and
test cycle. Shrinking process assertions instead would remove independent
evidence. Do not increase the review ceiling.

The parent inspection plan follows ADR001 and design section 11. Preserve its
comparison of a single bounded reply to independently known observations. The
reply depends on the full identity, predecessor and release identifier. An
absent or altered field cannot silently select a different attempt. A bit flip
in the encoded report must not pass. The returned digest describes a comparison
only. It cannot confirm retirement, authorize engine work, create accounts or
reach a service. Live worker release, the creation result, phase publication
and interruption controls remain in PR151.

## Work and verification

- [x] EP-P1. Compare tests/managed_podman_inspection.py and
  tests/test_managed_podman_inspection.py byte for byte to 922762ac. Reuse the
  worker packet size and peer checks. Verify the inventory against the
  collected properties. Exercise the direct cases with pytest. In a private
  copy omit the payload equality check and require the changed packet test to
  fail for acceptance of altered data between passes.
- [ ] EP-P2. Check the actual base, packet identities, code count and
  CodeScene. Run make check-fmt, typecheck, lint, test with two workers under
  the shared lock, audit, markdownlint and nixie. Require hosted checks and an
  independent review. If the worker requires additional behaviour here, stop
  and reconcile its dependencies before adoption. Preserve the old branch and
  leave PR151 on PR150 until the prerequisite is available. No physical or
  installed qualification follows from this packet test.

## EP-P1 and review 8217190296

At extraction both packet files matched 922762ac. All 63 direct and inventory
tests passed. The inventory lists 129 generated functions, since the earlier
heading missed one entry. Omitting only payload equality after recvmsg left the
packet consumed and made the changed-bit test fail by accepting the altered
data. Restoration returned the case to green.

Keep the comparison module identical. Extend its direct suite with an
independent creation packet spelling out all seven binding elements. Alter each
one, the previous digest and the release in separate cases. All ten passed.
Omitting the invocation from Ticket.message broke the valid packet alone.
Restoration passed all ten. Existing empty and conflicting reply cases remain
here. Retained-peer deadlines and the live series including ancillary-data
rejection remain in PR151. No native authority follows.

### EP-P3. Check the expected identity and returned digest

EP-P1 passed at ede09cd7466696f68c4ae7624cc94bf8ee5529fc. The seven local gates
passed with 4,685 tests, 781 skips and 16 snapshots. CI 52730741840, Act
52730741691 and installed recovery 52730741655 passed. Independent assessment
8217943626 found two remaining checks. Keep EP-P2 open pending their resolution
and the separate architecture review.

- [x] Supply a self-consistent packet and expected ticket with an incomplete
  source, attempt, intent, invocation or foreign phase. Establish acceptance
  before repair. Reuse Query's three identity checks and intent check in one
  module-local function for both comparisons. Keep the phase sets distinct. No
  live authority or fallback is added.
- [x] With two accepted releases, independently hash the exact bytes sent.
  Compare each digest and require them to differ. Hashing just the JSON in a
  private copy must fail between passes. Repeat direct and inventory checks,
  CodeScene, seven gates and hosted review before adoption into PR151. Retain
  the earlier candidate if valid worker tickets cease to match.

### EP-P4. Challenge each independent inspection input

At 96608e8a all five incomplete but matching tickets were accepted before
repair. After the repair 78 focused cases and all seven gates passed with 4,690
tests, 781 skips and 16 snapshots. The digest omission failed the valid control
between passes. All three hosted jobs passed. Review 8218784639 confirmed both
corrections. PR151 retained both packet files unchanged in its rehearsal. Keep
EP-P2 open for the final scope and review check.

The saved testing checks request coverage of Query itself. A phase comparison
can pass its controls while a Query constructor silently omits the shared
check. An invalid expected value must be rejected before any channel read. Keep
the existing packet tests and the known short container example.

- [x] Generate a wrong width and a non-hexadecimal character independently
  for each ticket identity and pin. Keep other fields valid. Include a foreign
  phase. Check the specific refusal. Update the inventory. Limit the change to
  37 test lines in the existing module.
- [x] Remove only the Query ticket check, then omit one pin and the phase
  check separately in private copies. Each must fail its own control between
  passes. Repeat packet tests, inventory, CodeScene, seven gates and review.
  Restore the previous tests on a protocol change. No new runtime or pilot.

### EP-P5. Discriminate each refusal from a packet mismatch

Review 8220298087 confirmed the scope at b51016f6. The 104 focused checks
passed, as did all seven local gates with 4,700 passes, 781 skips and 16
snapshots. Omitting Query's ticket, engine or phase check independently failed
the corresponding test between passes. Keep EP-P2 open until the remaining
Testing findings in 8217889388 and hosted checks are reconciled.

- [ ] Test each Inputs and Outputs pin with a short, long, upper-case and
  non-hexadecimal value. Exercise an unknown phase, malformed attempt and
  malformed previous receipt. Use a valid creation phase. Check both sides of
  the release width. Compare identical canonical bytes at the packet limit and
  one byte over. Require the exact refusal rather than a generic mismatch.
  Rename the earlier mismatch case. Retain the real socket fixture in the
  original test module and import it in a sibling test file. Budget 100 test
  lines. No runtime or command change.
- [ ] Omit each of these seven checks and repeat both Query omissions in
  private copies. Require nine distinct failures between passes. Repeat focused
  tests, inventory, CodeScene, seven gates and review. Discard a control if it
  relies on a different malformed field or changed transport. No native Podman
  or service qualification follows.

### EP-P6. Independent peer comparison

At c93a5f33 the 162 focused tests and all seven gates passed with 4,758 passes,
781 skips and 16 snapshots. Nine omissions failed individually. Assessment
8221585281 found no packet defect. The updated Testing check in 8217889388
identified an independent missing input. Both comparisons must verify the
connected endpoint even when all packet fields agree.

- [ ] In the packet limits module use the existing private socket fixture.
  Exercise Query and Phase with the actual peer, zero and an adjacent
  identifier. Construct each packet for the supplied identifier. Require exact
  peer refusal before payload comparison for both unequal values.
- [ ] Remove the shared peer comparison in a private export. Require all
  four mismatches to be detected by the new tests, with both positive cases
  passing before, during and after the change. Keep the test addition under 45
  lines. Repeat packet tests, CodeScene, seven gates and review. Keep the
  existing comparison if the fixture cannot isolate the field. No engine,
  service or live workload is involved.
