# Validate integrated preview measurements (2.2.2)

## Scope and proof sketch

Supplement roadmap-2-2-2.md at 9b77cdb5 after the PR112 join. Keep design
sections 9.1 and 11, the CLI status contract and ADR001 unchanged. Reviews
5070038562 and 5070038567 identify an ambiguity in the benchmark. A successful
child process can contain a failed CLI status. A single count vector can only
describe timings from repeated runs with that same vector.

The preview record has no status field. Accept only successful sweeps. Refuse
unresolved pressure separately because a status of three is a real outcome but
does not describe the successful workload. Preserve the old record on every
rejection. Keep the original measurement and existing command, admission and
record helpers. No new workload, live fixture or cleaner policy follows.

## Execution

- [ ] Exercise invalid status, unresolved pressure and changes to each count
  in a later repeat. Prove the old implementation records deficient evidence,
  then require the old document unchanged and stable successful repetitions
  accepted. Keep distinct timings. Validate at aggregation before the existing
  record writer. Limit changes to 80 test and benchmark lines.
- [ ] Address reviews 5070038581, 5070038584 and 5071136403. Supply a
  deterministic enabled mount for the shared preview fixture. Preserve the
  explicit disabled override and independent native evidence. Require a
  preceding summary without accepting a negative list index. Document the sweep
  finish arguments. Keep these repairs within 35 additional lines.
- [ ] Run the focused preview, output and observability tests, including
  CmdMox and a private reversed-order fault. Inspect CodeScene and run make
  check-fmt, typecheck, lint, test under the shared lock, audit, markdownlint
  and nixie. Recheck the hosted head and all five review threads. Keep the
  prior receipt historical. Revert only these changes if any failure can append
  a record or if an explicit mount stops overriding the test default.
