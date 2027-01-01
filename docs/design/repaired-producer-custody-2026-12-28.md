# Repaired producer companion acceptance

The reviewer-driven custody repair passed the two checkout and two installed
scenarios on a Linux host on 28 December 2026. The
[machine-readable receipt](repaired-producer-custody-2026-12-28.json) retains
exact subjects, fourteen detailed checkout observations and verified teardown.
The [earlier receipt](current-producer-custody-2026-12-28.md) remains
historical at its recorded source and runtime.

## Candidate and observations

- Source: `528e9fb28a06454f7b640ad4487c8d3480101899`.
- Runtime: `e81018ff703fa04884d14110536e587306897b3d`.
- Wheel: `a381a17c23bac34ec8cc7a87fe8bcb5b48fa286a008bcac5308abaea2963bb23`.
- Consumer: `41cce933ff2d6cf107541a4a6d93c86009a7f78a`.
- Original paired witness: blob `18c033e7b1bf84dd725fcee95c2c684bbf8d3520`.

Both subjects exercise normal completion and loss of both owners. The checkout
observations retain the original scope device and inode before and after
verified emptiness, fence identities and refusal, unchanged writer output,
actual cold-control deletion, pidfd exit and later target removal. The recorded
checkout `exclusive_calls` are successful preflight probes, released before the
sweep. They do not directly observe the separate sweep registry acquisition;
the production reclaimer requires its own held exclusive lease before deletion.
Installed cases execute verified console commands and retain their own removal
and recovery observations.

The [inspectable observation adapter][adapter] wraps unchanged witness
functions and restores them afterwards. Its separate validator rejects a copy
of the actual records with scope observations removed. Wrong-source and
wrong-wheel controls fail before any worker or case starts. The receipt records
helper and raw-log digests. The reference framework at `240f46dc` provides
metadata and case validation only; the subjects use this repaired producer. The
helper adaptation block names both predecessor and repaired subject identities
explicitly. The worker bytes changed to install observation wrappers; only the
qualification lifecycle helper is byte-identical. No wire, private-pool or
lifecycle convention changed.

## Retirement and limits

All four accepted case trees and external runtimes were removed. An independent
manager-environment query confirmed all twelve owned unit names absent. The
wheel stage was removed after preserving the exact wheel under the producer's
own `build/qualified-wheels/`. An initial collection command used the wrong
interpreter and failed before verification or teardown. The successful
collector used the producer's isolated Python 3.14 and completed every required
check.

The real private SDK supervisor admits contained uncached Python writers
through its one-token FIFO. This is no native Cargo or host compiler-pool
grant. After both owners disappear, the persistent fence protects the tree; it
is not a surviving kernel lock. Timing observations do not measure systemd
worker peak memory. Unit fault injection qualifies reporter and close failures
separately; these host cases do not induce a real syslog transport failure.

The consumer's historical producer assertion and old five-case receipt remain
unchanged. Shared cache and independently detached writers, the full mixed
version matrix, combined group mutation, many-agent scale, installed scheduled
cleanup and deployment remain separate obligations. No production service,
device or deployment pin changed.

## Repeat at the current runtime, 1 January 2027

The two checkout and two installed cases were run again and passed. This
section is the record of that run; the JSON above describes 28 December only.

- Source: `d7b067230fba1fd67980c474a5c17e628f6e9785`.
- Runtime tree: `3c6f52837113eefd766e656a293bddeb69210d10`.
- Wheel SHA256:
  `549d684eb92c141b5535fa7309428273d2601d3f2194a706d479b9a5711ef78d`. Builds
  are not byte-identical, so this digest names the file that was run.
- Consumer: `728bef8d0c2648a118c0a705868d3c13ac73139a`, in place of `41cce933`,
  as the plan's decision log records.
- Paired witness: blob `18c033e7b1bf84dd725fcee95c2c684bbf8d3520`, unchanged.
- Python 3.14.10 for the producer and installed commands, 3.15.2 for the
  consumer; Linux `6.6.87.2` under WSL2 on x86_64, not the December kernel.

The preserved helpers ran with only their paths and revision pins changed, in
clones under `<qualification>`. Wrong-source and wrong-wheel controls each
refused before any worker started.

- **Checkout, both cases:** 14 observations passed the separate validator. The
  original scope descriptor kept its device and inode (`23:975099` for normal
  completion, `23:975260` for loss of both owners) from populated to empty. The
  writer's pidfd reported exit. The fence refused, the cold control was removed
  beside the unchanged protected output, and the target was later recovered.
- **Installed wheel, both cases:** the installed launcher published 16 pending
  links. The installed cleaner scanned two targets, deleted the cold control
  and kept the other as custody-pending. After the writer exited and the scope
  emptied, an exclusive acquisition succeeded and a second sweep deleted the
  target. The loss case removed only its own links first.

All four case trees and external runtimes were removed, no pending link
remained, and each lane's six transient units were absent. The wheel stage is
retained. Raw log SHA256: checkout
`9ff6d5bb776dbf5edf0abd947bfde75425f65c30fd149d0360ea375cf40d7001`, installed
`7e0021e1c61d7520af25a795980809c6bc45101e59d93933520ac154262886af`.

An earlier attempt stopped at admission, before any worker: a long clone path
made `uv` write a shell wrapper, which the harness does not accept. The clones
were moved to a shorter path and the check was left as it was. Native Cargo,
wider mixed versions, shared cache and detached writers remain unqualified.

## Repeat on the combined runtime, 1 January 2027

The four cases were repeated because the main branch gained the vanished
directory repair (#163) after the run above, so the merged runtime was no
longer the qualified one. All four passed.

- Source: `08d14da9b7ed8756521f455fd40c4502fbd681d6`, this branch rebased onto
  main at `1100c337`. The source of the run above is `a6eba0e0` after that
  rebase, with an unchanged patch.
- Runtime tree: `d95dc2cf91f2d518d5c22d301c7b2747f44fdba4`.
- Wheel SHA256:
  `3a7fb34762d81deca3bc1ecfa3b0dfc09473a9bebc9562231c3ead5f82505fbc`.
- Consumer, paired witness, interpreters and kernel: as above.

Only the source pin and the evidence directory changed in the helpers and
driver. Wrong-source and wrong-wheel controls each refused before any worker
started. The 14 checkout observations passed the separate validator, with scope
inodes `23:981628` for normal completion and `23:981789` for loss of both
owners. The installed cases made the same decisions as above, with 16 pending
links each. All four case trees were removed and each lane's six transient
units were absent. The wheel stage is retained. Raw log SHA256: checkout
`5bbb32b4e0ad26d4bb34031da76e0ab5d1f70d004301d09e52cca54fd5ad323a`, installed
`bada7c8320b571866f48b49ca3f49a5a82a7f85a95e289ae005e2caf3f59dbed`.

[adapter]:
  https://github.com/leynos/rust-cleanup/pull/125#issuecomment-8156010730
