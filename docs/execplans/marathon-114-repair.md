# Reconcile the current custody producer (#70/#114/#125)

## Purpose and accepted scope

Carry the current #114 producer into the existing repair PR #125 while
preserving both published histories. The owner authorized takeover of the
stopped work and open stack. Original #114 is not rewritten. This is an
integration and qualification checkpoint for the existing neutral v1 handoff,
not a new protocol, plugin or mandatory cleaner dependency.

The repair branch starts at `75a2165fc0a916d7ee47e3e3ab4ba3c4744be956`, whose
producer predecessor is historical `5591bd3a`. The current source to adopt is
`e66fd3910074bc60c924b91fbb99b1c890362c27`. A fresh fetch confirms that head
before planning. Its arm receipt, owned-descriptor cleanup, aggregate fence
cleanup and process diagnostic changes must be reconciled with the repair. The
later combined engine has separate integration and live-name guard checks;
carry this repair bottom-up there after its own gates pass.

## Progress

- [x] Compare the historical/current producers, repair and combined integration.
- [ ] Commit this planning checkpoint after documentation gates.
- [ ] M1. Forward-merge, retain the stronger scope witness and qualify source.
- [ ] M2. Carry bottom-up and repeat the matched installed acceptance.

M1 is this PR's independently reviewable implementation milestone. M2 is an
integration obligation on the combined successor, not an assertion that this
whole-target source contains the later combined cleaner. Keep its exact source
and wheel receipts distinct. Native Cargo and phase 4.2.2 remain separate gates.

## Design challenge and reconciliation

The earlier independent custody comparison reviewed current #114 at `0d2f7a81`
and identified concrete integration risks: descriptor identity deduplication,
rollback of inheritance flags, held-lock/live-name corroboration and weakening
of the original scope-events identity assertion. The later current head adds
process-port diagnostic routing and documentation. Recheck the delta, preserve
the stronger assertion and do not transfer older qualification blindly.

Use the existing custody, lease, refusal and command boundaries. Adopt the
current arm-receipt adapter in its documented scope rather than duplicate it.
Attempt cleanup of every owned received descriptor or fence even when an
individual close/unlink fails, then report the specified failure. Diagnostic
failure must not strand acquired resources or hide the established refusal.
Retain unknown scope evidence and fail closed before writer start.

The user requested avoiding the unsupported Daybreak warning. Further agent
launches and bundled connectors remain suspended. Keep any new independent
review pending; prior review applies only to the described integration risks.
Candidate assessment and formal review use the authorized Git/SSH workflow.

## Proof sketch and invariants

An intact accepted arm transfers one live, read-only original scope-events
handle. Rejection retains no received rights. Persistent links cover the exact
owned lease inodes before armed acknowledgement. Scope uncertainty cannot
remove those links. Normal completion requires actual scope emptiness; owner
loss does not establish writer exit. Retain the original held descriptor and
compare device/inode, rather than accepting a path suffix that could name a
different scope.

Strict inheritance selects one descriptor per lock identity and rolls back
prior flags on failure. Legacy inheritance retains its documented sequence.
Check duplicate identities, repeated descriptor numbers, different devices and
partial setup failure. A missing/uncertain live registry name never becomes a
positive lease or guard. The combined successor must retain its stronger held
inode/live-name check independently of this merge.

Keep current whole-target semantics, exception identity, telemetry and refusal
vocabulary. Generated tests inherited from the current producer are evaluated
in their actual domain. They cannot certify native filesystem races, the
installed wheel or the consumer's historical producer assertion. Do not change
that historical assertion to manufacture agreement.

## Implementation and acceptance

Use a no-commit forward merge of the frozen current #114 into this owned repair
worktree. Inspect every conflict and the complete runtime delta before
committing. Retain the current stronger scope-inode witness in the merged
companion test. Reconcile generated-property inventory rows with the actual
collected source, preserving distinct existing properties. Document any new
abstraction's reuse rationale at its existing architectural home.

Run focused arm, scope, fence, custody, inheritance, refusal, launcher and
receipt tests. Exercise malformed/truncated packets, descriptor-close failures,
partial flag rollback, duplicate identities, missing acknowledgement, fork and
logging failures, and owned-fence cleanup errors. Use actual descriptor and
flock controls where the tests promise them. Require a positive writer-start
control as well as refusals. Preserve shrunk counterexamples as named tests.

Before the M1 milestone commit run formatting, check-fmt, typecheck, lint,
pytest with two workers, audit, markdownlint/spelling and Nixie in order. Check
CodeScene on the staged diff. Required checks that do not execute remain
blocked. No native Cargo or user-manager lane runs implicitly in ordinary
pytest.

## Recovery and successor obligations

Use leased scratch for logs and recovery patches. Keep build/tool output in
this worktree. Restore test adapters in their owning context and close only
owned descriptors. Retain ambiguous fixture state for verified recovery. Do not
remove other worktrees or their scratch.

Push each checkpoint immediately with its required marker. The completed M1
commit runs CI. PR #125 continues targeting original #114; no competing PR or
history rewrite is needed. Recheck exact bases/heads, assessments and required
checks before readiness or merge. In the combined successor rerun the current
matrix, named sole-veto controls, packaged identity/corpus, real Cargo and the
matched source/wheel systemd pair. Preserve publication and deployment as
separate owner-controlled boundaries.
