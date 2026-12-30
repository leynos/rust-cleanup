# Qualify installed retained-target cleanup and Cargo recovery (3.2.3)

Reviewed 28 December 2026 against the integrated 3.2.2 source at
`ff42ec2cc422fff38b5530a4cc354ea803aa75bc` on `marathon-3-2-2`. The original
qualification used that predecessor. Keep the base, head, PR and receipts in
the execution ledger. Reconcile later changes before qualifying the stack.
Planning controls and prototypes in leased scratch do not establish candidate
acceptance.

## Integration decision on 28 December 2026

Roadmap 4.2.1 requires both this evidence and 4.1.2. The two branches shared
3.2.2 at `5c0c58f9`. Carry #133 at `6771959c0bc35c8204c552c623cb04e70b936d8f`
into this branch and target that immediate predecessor. Preserve the harness
changes from `2f26793e`. Check the merged runtime tree against #133 and
reconcile the four new generated properties. This moves the normal-mode
qualification onto the runtime that will enter 4.2.1. It avoids qualifying an
older dispatcher and presenting its wheel as evidence for a changed command.
Recheck all 17 installed rows and every comparator on the same clean candidate.
Keep the earlier receipts as historical evidence only.

The installed command needs the exact final reporting layer. Changes to
runtime, metadata or consumer code invalidate that part of the receipt. Use the
real-only aggregate operations in 3.2.2. The inventory counts eligible and
preserved groups separately. Confirmed partial progress appears in deletion
counts, including on a failed finish.

## Purpose and conformance basis

Roadmap 3.2.3 requires 3.2.2 and 1.2.2. With the installed command an operator
should be able to prune old, attributable Cargo output in a retained target,
then build, check, test and perform a genuinely fresh repeat build. Observe
real file removal and recovery alongside group and target reports. No
publication, repin, default change, service launch, pressure-policy change or
new toolchain certification. Concurrent admission qualification is 4.2.2.

Read design §§11.2–11.9, ADR 001 as amended, ADR 002, the guard, attempt,
batch, CLI and reporting contracts and issue #80. R3–R6 and R9 constrain
selection, exclusion and preview in M2 and M3. R8 covers reporting in M1–M3.
Rebuild acceptance in §11.9 requires both M2 and M3. M4 checks the earlier
witnesses and traceability. No additional terms-of-reference revision was
supplied. Keep existing conservative differences and the run-unit veto.

Surveyed #130 at `a04964311bcde11eb7338942360f41fde8f0bd5b`, including #129's
recovery tests, and the 3.2.2 plan at
`02cf233f5c58799921169d24a8736ca786420be3`. A slow-group policy question in
3.2.1 remains separate. Do not infer resolution from this qualification.

## Prior evidence and its limits

The 3.2.1 smoke receipt on ibara used clean source
`5111372fc66433b8fc66326fb822c308cee25771`, runtime tree
`51e905e0ad7c41bbeb6fbec737c081ff286a0456` also found at the surveyed #130
head, and wheel SHA-256
`1aac6603b104184b59c1e5ca45bbe2f04c4899428dd911f9c192381d2940e6c0`. See
`docs/execplans/marathon-3-2-1.md`, M3. The leased supplementary files are
`321-smoke/run.42Tg6SRd/receipt.log`, its sibling `teardown` and
`321-smoke/smoke.py` with SHA-256
`2d490bc37813ad6f24edac1d6b6ecb83367b4300af59ff336c5e23e2c3cf0895`. No
installed harness exists in that checkout. Adapt the verified behaviour into
repository tests with the existing ports. Neither continued scratch
availability nor the discarded virtual environment is a dependency.

CPython 3.14.10, Cyclopts 5.10.0, Cargo 1.100.1 and rustc 1.100.1 on XFS
relatime mount 978 qualified one per-unit host executable in a smoke crate with
a library and binary. Preview planned the executable group and rollback
retained it. Real cleanup removed seven regular files and owned directories,
retained 106 regular files and deleted no whole target. The first build rebuilt
the binary. Check and test passed. Two compiler artefacts were fresh on the
last build and the program printed 42. Both fresh pairs rewrote only
`debug/smoke.d` with the same contents. The fixture and stage were removed. The
smoke ran in 3.471 seconds, peak child RSS 120,856 KiB, with 24,702,976 bytes
summed by file name at one snapshot. This can double-count hard links. Neither
number measures peak disk allocation or freed bytes. The larger matrix below
uses the existing `probe` workspace, expects output 1 and must rerun every row.

## Verification plan and proof sketch

1. **Scope and identity.** The command must resolve into the wheel's private
   environment and every scan, Cargo build, clean and teardown must resolve
   into its one newly owned case. Before each operation verify ownership,
   retained device and inode, directory kinds, canonical ancestry and mount
   boundary. A replaced component or unexpected build path aborts before any
   destructive argument is sent. Check the launch port with CmdMox, then the
   actual CLI with a disposable outside sentinel. This assumes a private
   uncontested tree and gives no proof against arbitrary concurrent swaps.
2. **Selection and effects.** Distinguish pristine upstream selection, native
   age grouping and safe installed mutation. A declared difference has a known
   direction. The installed preview must name the independently derived group
   identities. For each run compare the physical removed path set with the
   union of its expected member closures, including empty owned directories.
   The complement, final outputs and shared containers remain. Protect against
   vacuity with a real positive sibling and a planted omission or over-deletion
   in each comparator. Counters alone cannot establish a match.
3. **Atime and recovery.** The newest fingerprint child atime or mtime and
   own-directory mtime governs eligibility. Only a moving native mount control,
   unchanged evidence through preview and rollback, discriminating recent
   controls and actual removal witness this interaction. A recovered build
   requires restored output, a non-fresh compile of the selected unit,
   successful real tests and a subsequent fresh repeat matching a pre-clean
   control. Finite matrix checks cannot prove arbitrary Cargo release,
   filesystem or process behaviour. Existing Hypothesis checks and qualified
   predicates address pure contracts. No duplicate proof implementation.

## Host survey and admission

On 2026-12-28, rustup resolved the following binaries without installing any.
The five pinned rows are from docs/design/cargo-lock-matrix.json. Re-read the
matrix through `tests/cargo_witness_support.py`. `ROWS` calls `rows()` at
import and can include an environmental extra. Reject
`RUST_CLEANUP_CARGO_WITNESS_EXTRA` in this lane and require exactly the five
distinct certified rows and layouts before dispatch. Use `require` in required
mode. Missing tools block the row. The system stable binary was 1.101.0
(6b5fa4792), outside the certified rows. It must not stand in for any listed
row.

| Cargo   | Local revision | Layout   | Installed cases |
| ------- | -------------- | -------- | --------------: |
| 1.96.0  | 30a34c682      | legacy   | 3               |
| 1.97.1  | c980f4866      | legacy   | 3               |
| 1.98.1  | 797e8a9bc      | legacy   | 3               |
| 1.99.1  | 5f94df478      | legacy   | 3               |
| 1.100.1 | 3acc79c0c      | per-unit | 3               |

The smoke receipt observed 48,970,182,656 bytes available at 97.608% used. The
normal host policy would enter critical here. Check the actual ratio before and
after each case. Only in a private explicit test config use
`[cleanup.pressure]` with `enter_percent = 99` and `[cleanup.critical]` with
`enter_percent = 100`, leaving the defaults for exit and age. Use fresh private
state for each case and require observed normal mode, successful usage reads
and status zero. Recheck the thresholds against the final config validation.
Check immediately before each CLI call as well as at case boundaries. Stop if
availability falls below 12 GiB, measured usage reaches 99%, or normal mode
cannot be established. Never simulate pressure by filling the host or alter
user settings. A 3 is unresolved pressure, not success. A noatime mount or
nonmoving plain-read control cannot certify deletion.

The initial survey is historical. No build-limits-rustc, build-limits-status or
guildmaster was on PATH. The user manager reported
buildlimits-supervisor.service not-found/inactive. No user Cargo config or
wrapper variables were present. Buildlimits checkout
357acc3fbda65d43b62e1e18c56cc9a7c6803b0e describes the build-limits-rustc and
build-limits-rustdoc adapters. Its checkout is not installed admission. On
every host recheck the active policy, wrapper environment and supervisor before
running. Do not start or alter host services. Serial local witnesses on an
unmanaged host are functional qualification only. Where admission is managed,
the existing Crate.start explicitly clears CARGO_BUILD_RUSTC_WRAPPER, uses
direct RUSTDOC and filters the inherited environment. It also starts a new
session. Do not run that helper unchanged under managed admission. Adapt the
existing launch boundary to preserve the sanctioned wrappers, the existing
handoff and the minimal required environment, test the propagation with CmdMox,
and prove actual admission. If that cannot be established, record a blocker for
that host. A per-command job limit cannot substitute for managed admission.

Resolve each concrete toolchain with `rustup which --toolchain VERSION cargo`
and `RUSTUP_AUTO_INSTALL=0` only. Do not install or update toolchains. Verify
the resolved executable paths and adjacent rustc and rustdoc, expected Cargo
revision prefix, exact releases and matching host triples with verbose version
output. Record full commits and binary digests. `installed` alone extracts a
rustc host, which is insufficient. Require a usable matching host standard
library. Reject rustup proxy fallback, ambiguous tools and changed revisions.
Reject unreviewed wrapper, target, runner, build-directory and compiler
overrides. Inspect ancestor and home Cargo config before launching anything,
including the upstream metadata command. Under unmanaged admission use only the
verified toolchain bin and vetted system tools on PATH, private HOME,
CARGO_HOME, TMPDIR and XDG roots, offline networking, one build job and no user
configuration. Explicitly set both target and build directories to the single
owned project target. Use a separate clean CLI environment with no inherited
Cargo, Rust or Python overrides. Managed hosts require their actual approved
admission environment. If unclear, fail closed and continue safe non-building
work.

## M1. Build and identify the installed candidate

Use the smoke procedure above and
`.github/actions/pure-python-wheel/action.yml` as references. The following
illustrates a fresh, unique, worktree-owned build directory on a clean
candidate. Run tooling via the project's uv gate where applicable. Keep only
logs and receipts in the leased scratch sidecar. Use the wheel itself, without
an editable checkout or test dependencies.

```sh
set -eu
umask 077
test "$PWD" = "$(git rev-parse --show-toplevel)"
test -z "$(git status --porcelain)"
git rev-parse HEAD HEAD:rust_cleanup
test ! -L build
mkdir -p build
case_root=$(mktemp -d "$PWD/build/installed-acceptance.XXXXXXXX")
source_id=$(git rev-parse HEAD)
runtime_id=$(git rev-parse "$source_id:rust_cleanup")
export_dir="$case_root/export"
mkdir "$export_dir"
git archive --format=tar -o "$case_root/source.tar" "$source_id"
tar -xf "$case_root/source.tar" -C "$export_dir"
git --work-tree="$export_dir" diff --exit-code --no-ext-diff "$source_id" --
test -z "$(git --work-tree="$export_dir" ls-files --others)"
uv build --wheel --out-dir "$case_root/wheels" "$export_dir"
set -- "$case_root"/wheels/*.whl
test "$#" -eq 1 && test -f "$1" || exit 1
sha256sum "$1"
uv venv --python 3.14 "$case_root/.venv"
uv pip install --python "$case_root/.venv/bin/python" "$1"
uv pip check --python "$case_root/.venv/bin/python"
uv pip freeze --python "$case_root/.venv/bin/python"
```

Keep the verified export and archive under the same ownership and teardown
checks as the stage. Require the expected runtime tree as a separate full
forty-digit lower-case hexadecimal input. A failure after case retirement does
not imply that the case still exists.

Verify wheel metadata, RECORD and both console scripts. Record interpreter
version, distribution version, Cyclopts and resolved dependencies, and
`rust_cleanup.__file__` under that venv using its Python with -I from a private
working directory outside the source package. Clear PYTHONPATH, user site and
project-specific Python overrides for the installed command. In the private
environment invoke the absolute `.venv/bin/rust-cleanup` executable. Set HOME,
XDG_CONFIG_HOME, XDG_STATE_HOME and a mode-0700 XDG_RUNTIME_DIR to private
directories outside the scan root. Give each invocation exactly one explicit
owned project root and config path. Reject paths outside the owned fixture
directory, missing ownership guards, links or unexpected HOME roots before any
mutation. Test those refusals using CmdMox and explicit fake paths. Do not mark
a missing or skipped candidate green. Preserve the existing lock and runtime
dependency boundary.

Before building, inspect existing build parents and reject a foreign owner,
unexpected mount or redirected location. Validate the single wheel, both
console entry points and every installed runtime source against the archive. Run
`.venv/bin/python -I` from a private directory under the stage. Keep the test
runner in the checkout's own environment, independent of the installed
interpreter. A source-tree import, editable install, zero matching wheels,
package mismatch or missing script fails the lane. Preserve a source-tree
negative control and a test that substitutes the wrong executable.

For each CLI invocation parse stderr records prefixed `rust-cleanup-event`
followed by a space. Require exactly one filesystem decision start and finish
with the same nonempty invocation correlation and mode `normal`. Check
`dry_run` on the **start** record, true for preview and false for rollback and
cleanup. The 3.2.1 finish does not carry it. Check finish outcome `completed`,
scanned one, deleted zero and failed zero, together with the human target
summary. Confirm that the initial usage reading actually succeeded and the
recent sentinel caused retention. A missing initial reading can otherwise look
normal. Inspect the pinned 3.2.2 operation set. Require no new group operations
for preview or disabled cleanup. Real enabled cleanup has one inventory pair
and the documented deletion span only for reached stages. Check correlation,
planned and terminal counts, planning and execution preservation, member paths
and affected targets against the physical oracle. Do not reuse 3.2.1's short
human summary as a parser for 3.2.2. Mutate start-only dry state, correlation,
mode, duplicates and missing finishes to prove rejection.

## M2. Separate reference selection from allowed mutation

The pinned cargo-sweep 0.8.0 source checksum is
`cec716511a84b252eddd058bdbed93c54780ec63a430c1c7461877d558bf51ab`, from
upstream commit `82f42d3593923db6fe715b299036512d91ddb35e`. A previous
roadmap-1-2-2 worktree contained a binary with SHA-256
`a532403099aaa30cd9dc8c8a6f81d8a98e8c9b8f8b8166d91179dcea7d9e6e8d` and matching
source stamp. Leave that worktree untouched. The existing
upstream_corpus_support.installed verifies the source stamp only. Record the
actual binary digest and provenance separately. Use the project installer in
the candidate's build tree when needed, under admission, or an independently
verified staged copy with the matching stamp. No network or upstream binary
belongs in production. Where the pin is missing, real comparison is blocked.

```sh
# Only if independently admitted and the pin is absent
make cargo-sweep-pinned
RUSTUP_AUTO_INSTALL=0 RUST_CLEANUP_SWEEP_WITNESS=required make sweep-witness
```

The installer is separate from offline trials and may fetch dependencies. It
uses fixed build subdirectories. Never let it remove another task's build.
Prefer an already verified copy with its digest. Pin the metadata Cargo by
PATH, record its identity and verify both the comparator and its stamp before
the first run. Do not confuse the native and upstream case denominators.

Run all 12 pristine trees of docs/design/upstream-corpus.json through
test_upstream_corpus.py. Reuse upstream_corpus_support.build_tree, select,
selected_from and upstream_select. Its boundary requires a project beneath
build/, CARGO_TARGET_DIR fixed inside the project, offline metadata, a dry run
and the positive examined-target log. For an upstream error or missing log,
fail even on exit zero. Compare actual upstream_selected and ours_selected sets
independently and verify every symmetric difference has the correct direction
and one of the five recorded labels. The native-only per-unit case must
actually select a group. Lack of upstream recognition is not equivalence.
Retain the recent mtime, orphan, empty fingerprint and nested-root refusals.
Use a separate freshly constructed tree per consumer so a reference read cannot
affect a later atime. Keep exact equality and ±60-second controls on the
fixed-clock path. Recreate instead of comparing a wall-clock test after its
one-minute margin expires.

For 12 further installed corpus cases, build a private copy of each tree.
Ensure a recognized target root, a recent unrelated build output keeping the
target whole and the two certified regular required locks per intended profile.
Do not modify hashes, fingerprint contents, ownership, outputs or the
age-bearing directory mtimes to force agreement. Record any additions and
verify the original selection projection has not changed. Annotate fixture
expectations explicitly in a separate acceptance table. The production mutation
set is narrower than the corpus selection set because select uses the grouping
and age rule only. In particular, applying unit_reason still preserves
no-output fingerprints. Use the following independent expectations, checked
against the final candidate before freezing. A disagreement requires
inspection, not regeneration from the implementation.

| Fixture                    | Expected deleted roots on safely prepared copy               |
| -------------------------- | ------------------------------------------------------------ |
| legacy-names               | Four listed old roots                                        |
| age-limit                  | None, all fingerprints lack recognized outputs               |
| one-hash-two-fingerprints  | None                                                         |
| orphans                    | None                                                         |
| empty-fingerprint          | None                                                         |
| rewritten-unread           | None                                                         |
| custom-and-triple-profiles | None, fingerprint-only                                       |
| nested-target-root         | None                                                         |
| per-unit-names             | One old unit root, unknown member and newer sibling stay     |
| one-hash-two-profiles      | Two old debug roots, release stays                           |
| legacy-containers          | Three old roots, examples, incremental and final output stay |
| mixed-profile              | Old per-unit root only, legacy fingerprint has no output     |

Expected total is 11 top-level roots across five positive fixtures. Paths must
be taken literally from the committed corpus. Compare before and after relative
names and descendants, allowing only expected root closures. Confirm the logs,
counts and physical effects agree. Preserve unexpected new paths as evidence.
Include a dry-run and rollback control before mutation. Do not collapse
no-output differences into upstream parity. Add a named counterexample for
stripping either required lock and a deliberately stale unsupported fingerprint
with real outputs as a separate control.

Count five positive groups, eleven top-level roots and the independently
enumerated number of removed directory entries as three different quantities.
Test an unsupported profile beside a valid positive profile. Withhold each
required lock in turn, add an unlisted lock, and hold an existing required lock
non-blockingly in separate trials. Require an explicit explanation in the
applicable preview or runtime report, zero removals under the affected profile,
genuine removal in the independent control and no creation of a missing lock.
Keep missing and busy lock semantics distinct. Add an old out-only unit with no
fingerprint directory, an unknown extra member, and a legacy/per-unit
equal-hash collision with different ages. Check no cross-layout join. Mutate
the reference to return empty success without examining the target, remove a
retained child and leave an expected old output behind. Every corruption must
fail for its own reason.

## M3. Installed Cargo recovery

Use pytest and the existing `cargo_witness` marker with an explicit opt-in
installed-wheel selector. The default suite must not run Cargo. The checkout
harness may use test helpers, but every cleanup operation must cross the
absolute installed entry point. Follow `docs/scripting-standards.md` for
catalogue-bound cuprum and CmdMox boundaries. First search for existing
adapters. Limit new helpers to installed qualification, document their reuse in
the developers' guide, and keep each module within 400 lines.

Reuse the existing `tests/cargo_witness_support.py` crate model and
`tests/cargo_removal_support.py` workspace builder. Each case requires an
exclusive, private, worktree-local directory beneath `build/`. Keep the Cargo
project in its own child, separate from its home, config, logs and candidate.
`probe_crate` removes the case on a normal context exit. Check its retained
identity before that exit and fail closed on substitutions. If the existing
context cannot provide that guarantee, use its `Crate.create` inside the
identity-checked smoke lifecycle. Never delete a failed tree before review.
Keep failure paths and ownership receipts in leased scratch.

The existing `Crate.start` strips wrappers and joins streams. `Crate.cargo`
throws away output. Neither provides the required evidence unchanged. Reuse the
verified command vectors, timeout, explicit build and target directories,
offline mode, profile-lock wait detection and unintended cross-target check.
Keep bounded stderr separate from JSON stdout. Stop and reap only the test's
owned subprocesses on timeout, through the approved supervisor on a managed
host. Require zero exit and a successful terminal Cargo build record on every
JSON command. A test's textual output may follow that record. Reject missing,
malformed or contradictory artefact records. Validate each reported path
beneath the owned target before touching it. Never execute a path from an
unchecked log.

Use `write_workspace` to add a real build-script-generated `OUT_DIR/gen.rs`,
proc macro, binary, library, integration test, example, bench, cdylib and
staticlib. Cross the five certified versions with these three argument vectors
for 15 mandatory installed cases. Use the same vector for every build, check
and test in the case. Include `--offline -j1 --message-format=json`. Keep the
explicit host triple separate from the default host configuration.

| Case   | Arguments               | Directory passed to layout_of and units |
| ------ | ----------------------- | --------------------------------------- |
| Host   | none                    | crate.profile()                         |
| Custom | --profile acceptance    | crate.profile("acceptance")             |
| Triple | --target TOOLCHAIN_HOST | crate.profile(triple=True)              |

Append `[profile.acceptance]` with `inherits = "dev"` before the custom build.
Use `cargo_witness_profile.layout_of` and `lock_names`, and independently
inspect directory shapes because the helper returns legacy first on a mixed
profile. Check the measured layout against the certified row. List host-side
dependencies and target-specific outputs separately in triple builds. Identify
each group by canonical target, relative profile, layout and hash. The source
prefix test's debug-and-hash lookup cannot do this job. Use
`cargo_removal_support.units`, `Unit.kind`, `own_directories` and the actual
compiler artefact filenames to identify the non-test probe library with
compiled output. Distinguish a check-only library, a proc macro, a test harness
and an executable by package identity, target kind, profile, test flag and
outputs. Do not choose the first hash or assume a unique `lib-probe`
fingerprint. Verify the target actually contains a single matching compiled
library group. A helper's broad hash glob cannot authorize deletion.

### Paired fresh builds

Use the following five-command sequence twice, once before any ageing and once
immediately after the installed mutation. Each line inherits the same case
vector and offline, job and JSON options above.

```plaintext
cargo build --all-targets
cargo check --all-targets
cargo test
cargo build --all-targets
cargo build --all-targets
```

Require the probe's unit test `passes` and integration test `integrates` to run
and pass. Run the workspace binary and require output 1 on both sides. Do not
accept an unrelated passing dependency or exit zero with no tests. Before
cleanup identify and record the generated source and build-script run unit.
Require all expected final outputs, including the binary, library, static
library and shared library, in the actual profile. Record relative paths,
digests, device/inode, sizes, modification times and link counts.

For each pair of last builds record the complete regular-file set and relative
path to device, inode, size and nanosecond mtime immediately before and after
the repeat. Require nonempty compiler artefacts for the same expected local
identities, including probe library and binary, all fresh on the repeat.
Require an unchanged file set. Derive a narrow allowlist of top-level Cargo
dep-info paths for the actual built outputs in this specific profile. Include a
sidecar under `examples/` only for the non-test example whose name, reported
executable and reported output all agree. The observed metadata delta before
cleanup must be a subset of that allowlist, possibly empty. Compare the two
fresh deltas separately. Require identical rewrite sets except for mtime
changes to verified `examples/demo.d`, `libprobe.d` and `probe.d` in the actual
profile. These three sidecars must have a registered output and matching bytes.
Compare the device, inode and size of every regular file and the bytes of all
reported compiler outputs within each repeat. Require matching dep-info digests
throughout. Never whitelist all `.d` files, infer the allowlist from the
observed differences, or hard-code `debug/smoke.d` in unrelated cases. Do not
compare directory atimes or require old and rebuilt linked binaries to share an
inode. Negative controls must reject a fresh log with no probe, a non-fresh
repeat, altered dep-info bytes, a changed unrelated file, an extra unauthorized
rewrite on only one side, or identical unauthorized rewrites in both controls.

### Age, preview and actual deletion

1. Confirm a supported native mount by device and mount ID. The smoke's
   `findmnt` output also listed autofs. Do not pick the first printed row.
   Require a moving plain-read control on the actual fixture mount, using the
   approach in `tests/test_cargo_witness_atime.py`. Record original file and
   directory metadata without following links. Reject links, foreign devices,
   mount substitutions and unexpected kinds in the owned Cargo tree before any
   timestamp manipulation. Do not apply the recursive `atime_support.backdate`
   helper unmodified. It follows links, retimes unrelated inputs and can change
   final hard-linked outputs. Age only fingerprint regular children and the A2
   own-directory evidence of the intended positive and control units by five
   days. Do not touch source files, generated output, unrelated unit timestamps
   or shared containers. Recheck identity and timestamps after setting them.
2. Require one genuinely old compiled probe library and one genuinely old
   run-build-script unit with its generated output. The latter must remain
   protected. Leave other real units fresh. For two distinct output-bearing
   control groups, age all their evidence then renew just one fingerprint child
   atime on one and just one child mtime on the other. Include an
   owned-directory-mtime-only control. If an individual case lacks a suitable
   independent group, require the corresponding explicit control on a fresh,
   separate fixture of that layout and record the substitution. Add a recent
   unrelated sentinel to keep the target whole and an old unknown entry that
   must survive. Never let a control warm the positive. Confirm the actual
   newest A2 times by lstat immediately before preview.
3. From the isolated working directory use the installed absolute command,
   explicit private config, verbose mode and exactly the owned project root.
   First run `--dry-run --artefacts`, then `--no-artefacts`. Require the
   preview's exact positive identity and protected explanations, no target or
   group mutation and unchanged judged evidence across both invocations.
   Compare names and identities, regular file sizes, atimes and mtimes and
   owned-directory mtimes by lstat. Directory enumeration can move directory
   atime. No ordinary content reads between final ageing and deletion.
4. Invoke `--artefacts` on the same tree. Require status zero, normal mode,
   zero whole deletions and precisely one successful group with the correct
   completed member paths and affected-target count. Check exact removed files
   and owned empty directories before the first rebuild. Preserve generated
   source, run unit, recent units, unknown entries, lock names and inodes,
   shared containers, manifests and final outputs. Validate final digests
   immediately. A retained final hard link can lose a link and change ctime,
   but must keep its bytes, identity and mtime. Record no estimated bytes as
   measured recovery.
5. The first post-clean build must show a non-fresh matching compiled
   library artefact and recreate its missing fingerprint and compiled output.
   Then finish the sequence and paired comparisons above. No touch, edit,
   manual recreation, intervening clean or workaround. On failure preserve the
   owned case and bounded command evidence. Only after success on the 1.99.1
   and 1.100.1 host rows, run `cargo clean --offline` against that exact owned
   target, check the known output actually went, then
   `cargo build --all-targets` and verify observable output again. The clean
   control cannot repair or replace ordinary recovery.

### Issue #80 controls

In separate new host cases for 1.99.1 and 1.100.1 use the small `Crate.create`
probe without the extra build script and proc macro, matching
`tests/test_cargo_witness.py`. Start with only `cargo check`. Require a real
output-bearing check library unit, two regular required locks and no
`.cargo-artifact-lock` in the selected profile. Do not delete the conditional
lock to manufacture this shape. Age the unit and require installed preview and
guarded reclamation without creating the conditional lock. Then repeat the
check, require recovery and build normally. Observe the conditional lock coming
into existence. Retain the independent source exclusion witness
`test_lock_created_late_cannot_let_a_writer_in`. A missing required lock always
preserves its profile. Confirm the measured row-by-command lock matrix,
preserved recent and unknown members, unsupported profile diagnostics and
successful per-unit rebuild. The users' guide must state explicitly that
cargo-sweep 0.8.0 does not reclaim the per-unit layout. Do not close #80 on a
successful upstream no-op.

## M4. Regression evidence and receipts

Reuse the integrated carry's `tests/test_cargo_witness_attempt.py`. Its 15
version-command combinations use cargo_removal_support.COMMANDS, build and
check with --all-targets plus doc. It uses save and restore with cp -a to
preserve links and times, planning.planned, attempt_support.Disturbed, failing
and attempt, and assert_recovered for every refusal prefix and full removal. It
proves the source attempt's recovered build, not command dispatch. Its
absent-after-build allowlist does not authorize omitting any final output
check. The deliberate run-unit refusal and actual non-cooperating clean
interleavings remain in test_cargo_witness_removal.py and
test_cargo_witness_clean.py. Keep test_cargo_witness_relisting.py,
test_cargo_witness_atime.py and test_cargo_witness_attempt_unlocked.py in the
corresponding regression gate. For instance, after review of admission and the
final file names, run the exact prefix module serially via

```sh
RUST_CLEANUP_CARGO_WITNESS=required make cargo-witness \
  CARGO_WITNESS_SELECT=test_an_attempt_stopped_at_any_step_is_recovered
```

Do not let `-k test_cargo_witness_attempt` silently select the unlocked module
as well. Count selected, passed, skipped and deselected cases separately. Turn
absent tools, skipped required rows, unsupported mount results, missing
expected old hashes, empty recovery assertions, nonzero statuses and timeouts
into blocked or failed receipts. Add controls dropping the old library
selection, changing only mtime, omitting each required lock and returning an
empty successful final build log. Each control must fail its intended claim.

Primary matrix count is 12 reference comparisons, 12 installed corpus cases and
15 installed real Cargo cases, 39 observations before additional controls.
Include two independent check-first cases, 41 required observations before
fault injections and source regressions. The 15 source recovery cases are
distinct regression evidence. Do not count a positive installed case twice
because a smoke test covered it earlier.

## Delivery and commands

The following are proposed interfaces for this test-only lane. First read the
final stack for an equivalent runner. Keep helper modules under `tests/` with
ordinary parser, ownership and fault tests in
`tests/test_installed_contracts.py`. Isolate the opt-in corpus and Cargo
witnesses in `tests/test_installed_corpus.py` and
`tests/test_installed_recovery.py`. Keep parser tests runnable without Cargo.
Use the existing runner in the checkout after `make build`. The installed
command is separate. Require the stage selected below, its matching wheel and a
verified admission decision before starting cases.

For each milestone first run a defective or predecessor implementation and
capture the expected behavioural failure. Use temporary strict expected failure
marks only while establishing red, then remove them. Refactor separately from
functionality. Retain the exact failed assertion and a passing control for each
mutation. Feed Hypothesis a small, independently generated set of file records
and paired builder histories. Deleting a protected path, changing a digest,
implying freshness from empty records, swapping a start and finish or reusing a
different case's rewrite allowance must be rejected. Use focused normalized
output snapshots beside semantic assertions if the lane introduces a
multivariant summary.

A pytest-bdd feature in `tests/features/installed_recovery.feature` can drive
the same M3 fixtures without repeating builds. Parameterize by certified row
and argument vector at the scenario boundary. Count concrete observations, not
decorator invocations.

```gherkin
Feature: Recover a pruned Cargo library through an installed command
  Scenario: Mixed-age outputs in a retained profile
    Given an isolated workspace with a fresh repeat build and one aged library
    When the installed preview, disabled command and enabled cleanup run
    Then only the library group disappears and the final outputs survive
    And Cargo restores the library and passes the paired fresh build check

  Scenario: A check-only profile
    Given a check-only library and both required locks
    When the installed cleaner reclaims the eligible library
    Then check restores it and build introduces the conditional lock
```

After M1 stage verification, use the following commands in the same shell. Run
a pilot as a separate selection if needed. It counts once in the final matrix.
Compare the actual collected test IDs against the expected product, reject
xdist and hidden inherited selection filters and record any missed row.

```sh
.venv/bin/python -m pytest -q tests/test_installed_contracts.py
export RUST_CLEANUP_INSTALLED_STAGE="$case_root"
export RUST_CLEANUP_INSTALLED_SOURCE="$source_id"
export RUST_CLEANUP_INSTALLED_RUNTIME="$runtime_id"
export RUST_CLEANUP_INSTALLED_SHA256="$(sha256sum "$1" | cut -d' ' -f1)"
export RUSTUP_AUTO_INSTALL=0
# Only after the unmanaged host checks above have passed
export RUST_CLEANUP_INSTALLED_ADMISSION=unmanaged-serial
verify_installed_subject() {
    test "$(git rev-parse HEAD)" = "$source_id" || return 1
    git --work-tree="$export_dir" diff --exit-code --no-ext-diff "$source_id" -- || return 1
    extra=$(git --work-tree="$export_dir" ls-files --others) || return 1
    test -z "$extra" || return 1
    .venv/bin/python -I - <<'PYTHON'
import sys
sys.path.insert(0, "tests")
import installed_support
candidate = installed_support.require_candidate()
candidate.check_stage()
print(candidate.location)
PYTHON
}
initial_subject=$(verify_installed_subject)
printf '%s\n' "$initial_subject"
.venv/bin/python -m pytest -vs tests/test_installed_contracts.py -k test_installed_wheel_identity
RUST_CLEANUP_SWEEP_WITNESS=required .venv/bin/python -m pytest -v tests/test_installed_corpus.py
RUST_CLEANUP_CARGO_WITNESS=required .venv/bin/python -m pytest -v tests/test_installed_recovery.py
final_subject=$(verify_installed_subject)
printf '%s\n' "$final_subject"
test "$initial_subject" = "$final_subject"
unset RUST_CLEANUP_INSTALLED_STAGE RUST_CLEANUP_INSTALLED_SOURCE RUST_CLEANUP_INSTALLED_RUNTIME
unset RUST_CLEANUP_INSTALLED_SHA256 RUST_CLEANUP_INSTALLED_ADMISSION
```

Run the ordinary milestone gates with host-only opt-ins unset. Review
formatting diffs and run CodeScene on changed tests. Include applicable Act,
package, mutation and native host lanes. No CI colour substitutes for the
required installed and upstream results.

```sh
make fmt
git diff --check
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=2
make audit
make markdownlint
make nixie
```

## Resource budget, recovery and evidence

Start with one worker and one Cargo process at a time, no xdist. Fifteen real
cases issue 150 build, check and test commands plus four for the clean pair.
Two check-first cases add six commands. Budget at least 160 Cargo invocations,
excluding version probes, comparator metadata, source regressions and
additional controls. Measure one full 1.100.1 pilot before extrapolating. The
previous prefix suite recorded 231+84+101, 192+151+64, 256+72+48, 172+106+45
and 314+154+82 seconds of worker time, about 35 minutes in total on the earlier
loaded host. That is a separate budget. #126's 35 unlocked cases took 65.17 s
locally. Use the existing 120-second Cargo deadline and 600-second per-case
ceiling, including teardown. A tool build may need more time and disk and must
be separately admitted and measured. Reserve initially 2 GiB per serial fixture
including saved copies and 2 GiB for dependencies and the candidate, with at
least 8 GiB spare beyond that reserve. These figures are conservative planning
assumptions, not measured peaks. Record actual peak RSS, elapsed time, fixture
high-water bytes, available space and teardown after the pilot. Revise the
estimate before continuing if the pilot exceeds it. Stop expanding after any
failed retained fixture until capacity is rechecked.

Write a versioned bounded qualification receipt under docs/design after the
gate, linking from the developers' guide, actual release notes and #80. Store
raw logs in leased scratch only. Record candidate and consumer SHAs, wheel,
source and comparator digests, Python and Cargo/rustc -vV, host triple,
wrapper/admission mode, layout, selected profile, mount type, ID and flags,
normal policy and thresholds, exact commands, planned versus deleted path sets,
preservation causes, recovery observations, skips, timings, resource
measurements, retained paths and teardown. Redact private roots and never dump
the full environment. The installed wheel, service, published version and
deployed pin are separate stages. Do not mark 3.2.3 or close #80 until the
actual acceptance evidence is reviewed and the corresponding gates pass. Record
the clean worktree SHA, applied test-only diff hash if any, wheel and harness
digests before and after the trials. Run the final installed matrix from a
clean candidate. After reviewing the receipt, revalidate stage and case
ownership against the recorded inode and device, remove only owned successful
case directories, and verify their absence. Do not glob for old test trees or
clean failed cases indiscriminately.

## Review and test support

Reuse the scoped process port and private case token. In M1 keep wheel identity
and isolated invocation checks together with their fault controls. In M2 share
the file snapshot and preservation oracle with M3 through
`tests/test_installed_files.py`. Keep Cargo command vectors in a separate test
port. Do not import these helpers from installed code. Static checks on draft
fixtures found 65 passing host-free cases. Those cases excluded the wheel
identity, installed corpus and actual workspaces. Recheck them after
integration. Use a clean committed source for the installed trials and keep the
candidate stage outside Markdown discovery during gates.

## Decision log

Use case-specific paired fresh builds and independently bounded dep-info
exceptions because the smoke reproduced identical rewriting without cleanup.
Check the actual starting dry-run flag and correlated terminal outcome. Track
the two additional check-only trials separately from the 15 complete workspace
rows. Preserve the existing global defaults, discharge recovery without clean
and record missing infrastructure per row.

## Surprises and discoveries

The smoke helper exists only in leased evidence. Its success identified two
false assumptions about freshness and event shape. The checkout helpers also
mix command streams and infer layout with a legacy-first shortcut. A check-only
unit can share a kind name with the compiled library. Only the actual artefact
identity distinguishes them reliably.

At `5c7123b0af88c7a18284fe901f1630e107fa7340` the reference and installed
corpus passed. The 1.100.1 pilot stopped **before cleanup** when an unchanged
build rewrote `examples/demo.d` as well as `probe.d` and `libprobe.d`. The
sidecar named the real executable in `examples/`, hard-linked into its per-unit
output. A separate test-only pilot saw the same three rewrites in both fresh
pairs with stable sidecar bytes. The checker now also compares every reported
executable's digest within each pair and checks the retained example's identity
and bytes across cleanup. Negative controls reject a sidecar with no matching
example and changed executable bytes with unchanged size and timestamps.
Example outputs remain protected. This changes the test oracle only. Rerun all
cases on a fresh checkpoint.

The reference runner needs a short private temporary directory outside `build/`
for pytest and CmdMox. A fixture beneath `build/` invalidates the outside-root
negative control. A long temporary path exceeds the Unix socket limit even with
a short pytest base. The generated upstream projects and Cargo outputs still
belong under the worktree's `build/` directory.

At `79b181ee28bc5cac3d4e3b2db68279126805770a`, the 1.96.0 custom-profile
workspace differed only in whether Cargo rewrote `probe.d` during the paired
fresh builds. In a separate clean workspace, thirteen successive fresh
comparisons without any cleanup produced eleven three-sidecar changes and two
without `libprobe.d`. The contents and inodes matched throughout. These
observations disprove exact rewrite-set equality as a general test of recovery.
Record each observed set separately and allow timestamp-only variation for the
three verified sidecars above. Keep the gate for unrelated names, changed
contents, replaced sidecars and missing executable evidence. The policy,
deletion set and eligible layouts are unchanged.

## Progress

- [x] Surveyed predecessor fixtures, host, package workflow and pinned
      reference.
- [x] M1 verified package isolation and red controls.
- [x] M2 reproduced the reference and qualified the installed corpus.
- [x] M3 qualified all 15 real Cargo recovery combinations and both
      check-only controls.
- [ ] M4 reviewed regression, resource, teardown and release receipts.

The M1 checkpoint at `d947ec27755520168ea1815047529bf1a9ee4900` passed
formatting, types, lint, tests (3,238 passed and 773 skipped), audit, Markdown,
spelling and Nixie. The unconfigured installed check skipped in that run. A
separate clean installation passed the identity test using Python 3.14 and
Cyclopts 5.10.0. The wheel SHA-256 was
`569204054ecdf2077f60b113d812493206724d50c78b50cdc6e1dad7d4e7aded`. The private
stage was removed after checking ownership, device, inode and contents. The
source-import, marker, executable, archive and event controls are independent
of that smoke test. The second harness checkpoint requires a new clean
installation and matching receipt.

## Outcomes and retrospective

The first complete matrix on `c4c72249` passed 17 cases. On `a6fd9745` the
reference passed 46 checks and the installed corpus passed 18. Eight recovery
cases passed before the 1.99.1 custom preview preserved a candidate for
possible build activity. No mutation command followed that preview. The
original log cannot distinguish uncertain inspection from a lock or writer.
Check the snapshot before interpreting the plan and show the inspection and
decision finishes on failure. Retain the veto and requalify on fresh cases.

Three injected receipts passed the old M3 counter check incorrectly. Require
the same complete, correlated, successful, non-preview group spans in both
installed lanes. Keep the real Cargo filesystem oracle independent of corpus
counts. Re-run both lanes whenever the runtime or harness changes.

On `302026a687a01f533eab615edf5995c68c97ac5d`, the installed identity, 46
reference checks, 18 installed corpus trials and all 17 installed recovery
cases passed. The [record](../design/installed-cargo-2026-12-28.md) includes
teardown and the comparator limitations. M4 remains open until the separate
source regressions and final integrated checks are reconciled. No exception to
the build-script run-unit veto, admission, whole-target semantics or
matched-layout ownership is required. If a real command prunes an unaccounted
path, stop the destructive lane, retain only its owned failure tree and bounded
receipts, and repair the earliest applicable predecessor.

### M4 source series on 28 December 2026

The [source series](../design/source-cargo-2026-12-28.md) records the earlier
runtime separately. Of 695 collected cases, 693 passed. The two explicit triple
exclusions have passing host witnesses. Check the recorded capacity pause and
the wrapper's rejected summary before reusing this evidence. Eight altered
records were rejected, including a repeated resume identifier and a missing
host control. Repeat affected lanes after the guard changes reach this branch.
M4 remains open.

The
[installed repeat](../design/installed-cargo-2026-12-28.md#repeat-after-integrating-the-guard-fixes)
passed on `95252b23`. Keep the earlier receipt as a comparison. The matching
source replay uses a separate clean worktree and the same serial admission
rules. Treat any capacity pause as incomplete until the missing cases run.

M4 source replay is complete on `95252b23`. The
[source receipt](../design/source-cargo-2026-12-28.md#repeat-after-the-guard-changes)
binds 693 passes, two qualified exclusions and eight rejected corruptions. The
matching installed wheel receipt records all 17 workload cases and 15 rejected
corruptions. Every source lane has a verified teardown receipt. The interrupted
original tree remains retained separately. This qualifies 3.2.3 on the recorded
candidate. Later custody and root joins require their own installed acceptance
and preserve the existing concurrency limitations.

### M5. Qualify the quoted UV console header

Rohga uses UV 0.13.2 and CPython 3.14.7. Its long installation path produces a
shell trampoline with a single-quoted private interpreter. The verifier
accepted the unquoted form from UV 0.13.7 and rejected this valid wrapper
before running any cleanup. Preserve that failed stage.

- [x] Commit this planning checkpoint before changing the verifier.
- [x] Demonstrate refusal of both quoted positive controls on the old code.
- [x] Recognize only direct private-interpreter headers and the two exact
      shell forms for that same interpreter. Reject extra arguments,
      foreign interpreters, variable expansion and added commands.
- [x] Execute harmless positive scripts to verify the interpreter selected
      by the accepted header. Never run a rejected script.
- [x] Run all eight gates and carry this test-only repair through the stack.
- [x] Rebuild and qualify the installed command on the resulting joined head.

The repository search found this header check in installed_wheel._scripts. A
private pure predicate extracted there will serve only installed-wrapper
verification. Its input is already read from an owned regular script whose
imports and final entry point are checked separately. Use standard-library
shell quoting to construct expected headers. This adds no shell evaluator or
production abstraction. The postcondition is acceptance of the same private
Python path, with no extra command or interpreter argument. No Verus duplicate
is useful for this finite grammar.

The focused regression has nine cases. Direct and unquoted headers run a
harmless probe. Quoted headers, including a path with spaces, must do the same.
Five malformed forms must raise before execution. Record red and green counts,
actual interpreter versions and wrapper digests. Keep package runtime bytes
unchanged. A failed native trial retains its owned installation and receipt.
Revert or repair the verifier forward without relaxing the installed source,
RECORD or import checks.

The old verifier failed both quoted positives and passed the other seven cases.
The repaired verifier passed all focused checks and the generated
filename-fragment property. All eight source gates passed with 3,465 passes,
808 skips and ten snapshots. The next checkpoint carries the test-only change
through the stack before retrying the owned installation.

The [joined replay](../design/installed-cargo-2026-12-30.md) repeated both
launcher refusals and qualified the resulting installed command.
