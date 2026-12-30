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

- [ ] EP-P1. Compare tests/managed_podman_inspection.py and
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
