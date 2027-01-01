# ADR 004: Conservative evidence for partially cleaned output

## Status

Accepted. Implemented by the fallback classifier, the provenance record store,
and the `--trust-output` command described here.

## Date

2026-12-16.

## Context and problem statement

Discovery accepted an unmarked Cargo output directory only when
`.rustc_info.json` sat at its root and a profile held one of `.cargo-lock`,
`.fingerprint`, `deps`, or `build`. A partial cleanup can remove that root
metadata while leaving gigabytes of dependency output, and the classifier then
declined the directory. During a manual cleanup on a build host two worktree
`target` directories of 2.0 GiB and 3.5 GiB were declined as
`unmarked-no-evidence` and `lookalike` and had to be removed by hand.

The tool exists to reclaim exactly that output. It also exists to never delete
a source tree, so the coverage gap cannot be closed by relaxing the rule until
some real trees slip through. The decision is how to widen recognition without
weakening any source-tree safeguard.[^1]

## Decision drivers

- Reclaim real Cargo output whose root metadata was removed.
- Never delete a checkout, a nested repository, or a linked tree.
- Keep every existing safeguard: inactivity, active-build protection, the
  incomplete-scan refusal, and the checks immediately before deletion.
- Keep the runtime dependency set empty and the tool usable without Cargo.
- Report a bounded reason for every directory that stays untouched.
- Do not promise zero false positives; prefer a testable, conservative increase
  in coverage over an uncertain one.

## Options considered

| Option                                                                                              | Consequence                                                                                                                      |
| --------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Accept any directory named `target` that Git ignores.                                               | Simple, but a fixture crate or a checkout can live under an ignored path; Git ignoring a name says nothing about its contents.   |
| Accept any directory holding a `debug` or `incremental` subdirectory.                               | Names are ordinary words; a hand-made `debug/deps` would qualify.                                                                |
| Parse Cargo's package metadata to prove ownership.                                                  | Requires Cargo or a full parser, adds a dependency, and still cannot prove the directory is *disposable* rather than a checkout. |
| Require several independent signals: Git ownership, content-validated artefacts, and source vetoes. | Conservative and testable, at the cost of declining some genuine output that also contains a manifest or a link.                 |

*Table 1: Recognition strategies and their consequences.*

## Decision

A candidate the base classifier declined as `unmarked-no-evidence` or
`lookalike` is admitted only when all of the following hold.

Git owns the enclosing repository, ignores the candidate, and tracks no file at
any depth beneath it. The working tree's own view is used, so a linked worktree
reports its own root, and a candidate outside any repository is declined rather
than guessed.

The tree contains no veto: no `Cargo.toml` or `Cargo.lock`, no repository
metadata such as `.git` or `.hg`, no symbolic link, no entry on another device,
and no directory that could not be listed. A veto is final, because the cost of
deleting a checkout is far higher than the cost of leaving output behind.

The tree carries at least two validated Cargo artefact families, proved by
content rather than by name:

- a Cargo fingerprint record, a JSON document carrying the keys Cargo writes;
- output rustc emitted, a `.rmeta` file beginning with rustc's metadata magic
  or a dep-info file whose target line names a Rust source;
- a rustc incremental cache, a `dep-graph.bin` or `query-cache.bin` beginning
  with rustc's cache magic.

Two distinct families are required, so a single torn or stale file cannot
authorize a deletion. A revalidated provenance record may replace one missing
family, so one live family plus a fresh record is also enough, but a record
alone is not.

A directory that was positively verified as Cargo output is recorded with its
canonical path, device, inode number, and inode generation. Before the record
is used it must still match all four, so a recreated directory is rejected even
when ext4 reuses the inode number. Enrolment is offered through
`--trust-output` and performed automatically for every target a sweep accepts.
The record supplements the classifier; it bypasses no safeguard.[^2]

## Consequences

Partially cleaned output is now reachable without weakening the source-tree
rule, and every refusal names the rule that declined it.

The conservative vetoes decline some genuine output. Real Cargo trees contain
manifests written by `cargo package` or trybuild fixtures, and real targets
contain symlinks, so those directories are still left untouched. A host without
Git declines every candidate the base rule did not accept. A filesystem that
cannot supply a generation-bearing identity cannot record provenance. These are
recorded as remaining omissions in the users' guide rather than special-cased
into the rule.

The identity adapter is deliberately narrow[^3]: it reads only ext4's
generation-bearing handle, never calls the privileged `open_by_handle_at`, and
refuses rather than downgrades when the platform cannot answer. That keeps the
record safe to rely on and keeps the runtime free of new dependencies.

The adapter reaches the kernel through `ctypes`, which the project's review
guidance otherwise avoids. This is a deliberate, recorded exception authorized
by the issue's coding plan, which asks for a "Linux identity adapter" using "no
privileged handle-open operation": the standard library offers no other route
to the inode generation, and an inode-only comparison is forbidden because it
cannot detect a replacement. The binding calls two fixed libc symbols with
fixed signatures, resolves them lazily, and fails closed on any platform that
lacks them, so the exposure is narrow. Withdrawing the provenance feature is
the only alternative to keeping it.

[^1]: Issue #58, "Recognize partially cleaned Cargo output with conservative
    fallback evidence".
[^2]: [Design §4](design-doc.md#4-configuration-roots-and-discovery) and
    [§9](design-doc.md#9-correctness-invariants-and-verification).
[^3]: [Users' guide](users-guide.md#recognize-disposable-output) and
    [developers' guide](developers-guide.md#ports-and-injectable-boundaries).

## Addendum: 2026-12-22

The first implementation applied the fallback's survey and vetoes to targets
the base classifier accepted as well. That kept ordinary Cargo targets holding
packaged manifests, links, or many files, which were deleted before this
decision (issue #72). The vetoes in this decision govern only what the fallback
admits:

- A target the base classifier accepts is exempt from the survey and the
  vetoes.
- The pre-deletion check and provenance enrolment apply the base rule alone to
  such a target.
- A candidate the fallback admitted keeps its vetoes until it is deleted, even
  if it gains a cache marker that would let it pass the base rule.

The sweep records which targets the base classifier accepted at discovery. A
path the record does not name is treated as fallback-admitted.

## Addendum: 2027-01-01

Cargo's per-unit build layout keeps each unit's fingerprint and output under
`build/<package>/<hash>`, so the fallback reads both layouts (issue #158). The
families, the minimum of two, and the vetoes are unchanged. Once a `build`
holds a unit, anything in it that neither layout writes declines the candidate
as `fallback-unrecognized-unit`.
