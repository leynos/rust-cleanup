# Restore missing standard streams after imports (#152)

## Purpose and scope

Issue #152 blocks the #103 and #114 join for roadmap 4.2.1. Base 089e7954
already fills vacant standard slots before acquiring leases. CPython can occupy
a vacant slot while importing the package and leave the opened file
inheritable. In that case descriptor occupancy and inheritance alone cannot
identify a caller stream. Preserve the existing lease protocol, command
surface, stream diagnostics and both workload launch paths.

## Reasoning and constraints

Use the interpreter's original three standard stream objects as evidence at the
shared pre-exec boundary. An original absent stream needs the null device even
when an import opened an inheritable file in its slot. Keep an inherited caller
stream intact. Retain the existing close-on-exec repair. Keep vacant slots
reserved before acquiring leases and defer replacing an occupied slot until
workload handover. This reasoning covers the supported CPython console command.
It cannot infer arbitrary descriptor changes by embedding code.

Reuse lease_streams and the existing shell redirections, private workspace and
stub Cargo in test_lease_printing. Use a test-only Python wrapper to occupy
absent slots after interpreter startup and run the installed script. Record the
actual workload descriptors, status and independent busy observation. Do not
modify the installed command or run real Cargo. Keep the original installed
tests without the wrapper as separate witnesses.

## Progress and acceptance

- [x] EP-D1. Locate the shared workload boundary and the launcher regression
  matrix. Preserve caller descriptors and both lock paths. No published
  correction or assignee appeared during reconciliation.
- [x] EP-D2. Exercise all seven non-empty combinations in leased and fallback
  modes. Establish a failure against the existing inheritable check and require
  a positive control for supplied streams. Repeat the matrix without forced
  occupation and run the existing closed and broken diagnostic tests. A missing
  workload, wrong descriptor, lost lease or altered status fails.
- [x] EP-D3. Update the design and guides. Run make fmt, CodeScene,
  make check-fmt, typecheck, lint, test, audit, markdownlint and nixie. Record
  the tested interpreter and distinguish the reported 3.14.7 case from
  deterministic occupation. Stop if ownership is uncertain. Restore private
  controls and leave #114 separate until this fix is qualified.
- [x] EP-D4. Distinguish the original error stream from its current Python
  replacement. Revisions 386acf5d, 3a68b472 and f89bf000 cover the initial
  control, reviewed follow-up and missing-current-stream case.

## Review 8215049406 and boundary evidence

The CPython startup sequence[^startup] can initialize profiling before standard
streams. The JIT profiler[^profiler] can open a dump file then. A Python entry
point cannot distinguish that case from a caller supplying the same file. Do
not guess from a filename or replace a working caller stream. The
post-initialization fix covers #152's import case. The earlier profiling case
remains unqualified. Its native test would write a process dump outside the
owned fixture. No such host experiment was run. A pre-interpreter wrapper would
change the supported installation boundary and needs an owner decision.
Recommend retaining the existing console entry point and documenting explicit
redirection for profiling callers while that decision is open.

- On CPython 3.14.10 all fourteen forced cases failed on the
  original code. The other eighteen cases passed. The repaired 32 cases pass
  including a shell workload that records descriptor destinations before
  starting Python, receives distinct input and writes distinct output and error
  bytes. The wrapper checks the retained file and inheritance at startup and
  immediately before shared handover. The actual installed command also runs
  without the wrapper. The existing busy check remains. This is deterministic
  coverage of the import behaviour, separate from running the reported 3.14.7
  distribution.

## EP-D3 evidence and review 8215615054

At d6ab1c7c18b9180bba1351e01d8dac68e41b0247 the staged CodeScene check and all
seven local gates passed with 2087 passes, 513 skips and five snapshots. Hosted
Act 52715569186 exposed a shell difference. The 16 forced cases observed the
log itself as standard output under Dash. Bash passed all 16. Capturing each
destination before redirecting the log passed all 16 under both shells. Only
the forced cases use the shell and byte witness. All 32 cases run the Python
workload.

The consumer trial[^trial] combined this revision with PR114 at 596d268c. The
locally computed merge tree matches 5dd532c36cf91f9b3cecf72ff103195a8b7085c7.
The contributor reported 48 of 48 passes with a direct shebang and 46 of 48
with a generated shell wrapper. The two closed standard error cases failed
before the Python boundary. Keep wrapper qualification open. Do not discard
supplied read-only streams based on mode or path. Repeat local gates and hosted
Act for the witness correction before closing EP-D3.

### EP-D3 receipt and branch coverage

At 1c02f42bcf7c678f3aac61c628fbf985fb37e1e7 all seven gates passed with 2087
passes, 513 skips and five snapshots. Hosted CI 52719480975 and Act 52719481074
passed. CodeScene checked both eligible files against 089e7954 with no
findings. Review 8216300589 found no confirmed defect within the
post-initialization scope. The external shell-wrapper limit remains open.

For the coverage follow-up run an isolated launcher with a present stdout
marked close-on-exec. Redirect the Python stderr object without changing the
actual supplied error descriptor. Require the shell workload to see the null
device on stdout, preserve stderr traffic and retain its lease. Plant omission
of the close-on-exec check between passing runs. No new entry point or runtime
API is involved.

### EP-D4. Distinguish the current Python stream from its original

At 386acf5dbf3a9bb945533c357b79ef8aac6e6889 the focused stdout case passed,
failed with the non-inheritable repair omitted, then passed after restoration.
All seven local gates passed with 2,088 tests, 513 skips and five snapshots.
Hosted CI 52722704533 and Act 52722704541 passed. CodeScene found no issues in
the two eligible files against 089e7954.

Review 8216728996 identified the missing current stream case. Both a
replacement StringIO and a missing sys.stderr with the original still present
passed. A private copy consulting the current object failed only the missing
case. Restoration passed both cases, including workload error bytes, lease and
output destination.

At f89bf00068b51217ac4c0a6936efb34f1469ee97 all seven local gates passed with
2,089 passes, 513 skips and five snapshots. Hosted CI 52727801526 and Act
52727801404 passed. PR114 incorporates this source for its own tests. The
decision about streams occupied before interpreter initialization remains open.
These results cannot qualify that wrapper.

Review 8218231805 identified transposed job names in EP-D3. The run records
confirm CI 52719480975 and Act 52719481074 on 1c02f42b. Both passed. At
0ab21cf6 CI 52732782070 and Act 52732782100 passed. Issue 152 stays separate
from the custody change. PR114 now targets this branch and incorporates the
same executable and test changes. This correction changes no launcher input.

### Formal review 6559793642

At 9e94fc8a all seven local gates passed with 2,089 passes, 513 skips and five
snapshots. CI 52742268762 and Act 52742268987 passed. Review 8219781358
confirmed the post-initialization scope.

### Review repair receipt

At b4cf01590fcdee530077389962f4678e5fd63429 the handover check uses a scoped
`unittest.mock.patch.object`. The guide distinguishes close-on-exec from
inheritable streams and the citations wrap. All 47 printing cases passed before
and after the repair. The 16 forced cases passed under each of Dash and Bash.
Omitting the original stream check failed 14 cases and retained both
supplied-stream controls. Restoring it passed all 16.

All seven local gates passed with 2,089 passes, 513 skips and five snapshots.
Hosted CI 52749382207 and Act 52749382190 passed. Assessment 8220819448 found
no defect in the inspected post-initialization scope. Formal review of the
repair remains outstanding. The separate wrapper decision stays open in issue
152.

[^startup]: <https://github.com/python/cpython/blob/v3.14.7/Python/pylifecycle.c>

[^profiler]: <https://github.com/python/cpython/blob/v3.14.7/Python/perf_jit_trampoline.c>

[^trial]: <https://github.com/leynos/rust-cleanup/pull/153#issuecomment-8215601338>
