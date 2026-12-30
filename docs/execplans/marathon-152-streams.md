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
- [ ] EP-D2. Exercise all seven non-empty combinations in leased and fallback
  modes. Establish a failure against the existing inheritable check and require
  a positive control for supplied streams. Repeat the matrix without forced
  occupation and run the existing closed and broken diagnostic tests. A missing
  workload, wrong descriptor, lost lease or altered status fails.
- [ ] EP-D3. Update the design and guides. Run make fmt, CodeScene,
  make check-fmt, typecheck, lint, test, audit, markdownlint and nixie. Record
  the tested interpreter and distinguish the reported 3.14.7 case from
  deterministic occupation. Stop if ownership is uncertain. Restore private
  controls and leave #114 separate until this fix is qualified.

## Review 8215049406 and boundary evidence

The
[CPython startup sequence](https://github.com/python/cpython/blob/v3.14.7/Python/pylifecycle.c)
can initialize profiling before standard streams. The
[JIT profiler](https://github.com/python/cpython/blob/v3.14.7/Python/perf_jit_trampoline.c)
can open a dump file then. A Python entry point cannot distinguish that case
from a caller supplying the same file. Do not guess from a filename or replace
a working caller stream. The post-initialization fix covers #152's import case.
The earlier profiling case remains unqualified. Its native test would write a
process dump outside the owned fixture. No such host experiment was run. A
pre-interpreter wrapper would change the supported installation boundary and
needs an owner decision. Recommend retaining the existing console entry point
and documenting explicit redirection for profiling callers while that decision
is open.

- [x] EP-D2. On CPython 3.14.10 all fourteen forced cases failed on the
  original code. The other eighteen cases passed. The repaired 32 cases pass
  including a shell workload that records descriptor destinations before
  starting Python, receives distinct input and writes distinct output and error
  bytes. The wrapper checks the retained file and inheritance at startup and
  immediately before shared handover. The actual installed command also runs
  without the wrapper. The existing busy check remains. This is deterministic
  coverage of the import behaviour, separate from running the reported 3.14.7
  distribution.
