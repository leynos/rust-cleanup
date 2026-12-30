# Reconcile mixed histories with normal group measurement

Roadmap 4.1.2, PR133. Supplement [the original plan](marathon-4-1-2.md) under
standing owner authorization. Adopt e8a61414d3ff147c5a056e00472e6e7ffe8be2b7
over 44129e2462eb481dd09f15d4dc34a214f8e6adf6. Target PR132 and integrate once
it includes the qualified PR131 reporting partition and PR130 measurement
callback. Keep design sections 5, 6 and 11, ADR001 as amended and ADR002. No
new threshold, state format, production helper or release change.

## Proof and review

The mode for a volume depends only on its prior accepted initial observations
and current initial observation under fixed thresholds. A preview, unavailable
baseline or missing follow-up cannot append a committed value. A successful
save after recovery appends the initial reading. The final measurement does not
retrospectively select a different mode. Keep other volumes independent.
Changing a whole-target lifetime leaves group age unchanged given fixed unit
eligibility and budget.

Normal whole removal consumes no reread. Each normal group remover entry
requires exactly one, without a recovery threshold. Consequently two readings
can mean an attempted normal group or a stopped pressure prefix. Never infer
group execution or unresolved pressure solely from stream length or the last
number. Include a normal group ending at 75 or 90 and a lost normal reread.
Check the previous key separately from unresolved status and actual deletion.
Keep the pressure and critical equality cases. Use the existing Lab, Volume,
Step and History fixtures. Keep changes within 80 additional test lines and 400
per module. Review any expansion.

## Milestones

- [ ] EP-H1. Compare the original plan to the live merge base, challenge
  the model and preserve the original branches. Confirm the earlier normal
  oracle fails with the new measurements before changing it.
- [ ] EP-H2. Integrate PR132 once. Check true consent, rollback and preview,
  TTL independence, exact getter and lease histories, saved keys, warning,
  status and sibling effects. Repeat the original four seeded faults and omit a
  normal group observation in private copies with passing controls. Use fresh
  temporary fixtures and scripted usage only. On failure preserve the seed and
  retire only owned fixtures after workers stop.
- [ ] EP-H3. Run make fmt, inspect staged CodeScene and run make check-fmt,
  typecheck, lint, test with two workers under the shared lock, audit,
  markdownlint and nixie. Repeat make verify-contracts within the original
  limits. Record bounded results, hosted checks and review against the exact
  candidate. Test the installed matrix separately in PR134. Keep the slow group
  decision and managed writer acceptance open.

## Review 8208408226

Retain all original age, consent, state, preview and isolation fault families
as well as the four directed review repairs. Whole cutoffs are strict. Group
age includes the exact day boundary. Derive entry and commit eligibility from
the independent turn inputs. Check actual getters, leases and outcomes against
them. A normal group ending in an unreadable measurement leaves its previous
key alone, including when absent, prevents a later eligible operation, warns
once and allows an independent sibling to proceed. Expect status zero absent
another failure. Add a pre-entry refusal and keep the guard timing controls in
PR130. Clarify the unknown-usage paragraph in design section 11.5. Only a
measured pressure or critical plan can leave recovery unresolved.

## Review 8209445290

At 24a399dc the seven gates passed with 3559 passes, 777 skips and nine
snapshots. All seventeen private faults failed between green controls. The
first CrossHair pass left critical entry unconfirmed. The repeat confirmed all
33 required conditions under the same limits with both expected controls in
184.05 seconds and 87404 KiB peak resident memory.

Align the failure table in design section 8 with section 11.5. A lost normal
reread does not imply unresolved pressure. In the directed history require the
actual previous and selected modes, the exit flag, lease order and ordered
outcomes on both sides of the independent sibling. Include a missing key,
normal, pressure and critical seeds. No production or symbolic change.

## Forward integration of measured recovery

Join PR132 at dc20d606493b78f44e5e9dfca162f789311cf5d8. The resolved inventory
contains 98 properties. Retain both sets of import exceptions. All tracked
source, tests, scripts, documentation and project configuration matched the
rehearsal apart from the predecessor's subsequent plan receipt. The joined
mixed cases and inventory passed 96 checks. Sixteen private faults failed
between green controls. The old normal-loss selector then no longer matched a
collected test. That lookup failure supplies no evidence. Repeating the final
omission against the first volume and a critical prior key detected it between
passes, completing the seventeen controls.

The bounded search confirmed all 33 required conditions. The expected narrow
counterexample and impossible precondition both triggered. Elapsed time was
110.98 seconds and peak resident memory was 88,700 KiB. This establishes no
filesystem exclusion or native contention result. Repeat ordered gates and
review on the integrated head before promotion.

### EP-H4. Separate mixed-history assertions

The staged merge comparison includes an unchanged PR132 interruption module.
Against dc20d606 the remaining CodeScene findings concern the original
mixed-history test. Step.check scores 10, _turn scores nine and the module mean
is 4.25. Keep the merge separate from the test refactor.

- [ ] After the join, separate the group effect checks from volume commitment
  and separate the sweep assertions from construction. Retain the same drawn
  examples, thresholds, failure order, state stamps, reason and count checks.
  Use only local test functions. Keep changes within 70 Python lines.
- [ ] Recheck the property and the mixed suite. Omit a committed initial
  reading and relax the preview boundary separately in private copies. Require
  the generated history to detect both between passes. Check complexity against
  the actual PR132 parent, repeat seven gates and request review. Revert the
  test changes if either control stops detecting the fault. No product change.
