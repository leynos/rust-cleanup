# Refreshed producer companion acceptance

On 28 December 2026, the current producer passed the two contained-writer
scenarios from its checkout and installed wheel on a Linux host. The
[machine-readable receipt](current-producer-custody-2026-12-28.json) records
the exact pins, observed decisions, controls and teardown. This qualifies the
contained uncached handoff boundary, not native Cargo or a scheduled cleaner.

The later repaired runtime has a separate
[qualification receipt](repaired-producer-custody-2026-12-28.md). These
observations remain bound to the source below.

## Candidate and witness

- Producer: `16ffbd08da8bf72f1031cb5cab9dd8b8a6e8080a`.
- Runtime: `2902974c8c78791fe15a81145c67066e04c8d0be`.
- Wheel: `e46dca56d7c6a6d2a30c1b22b03d174dd199459a452a878eef3df1fbb9f7e110`.
- Consumer: `41cce933ff2d6cf107541a4a6d93c86009a7f78a`.
- Original paired witness: blob `18c033e7b1bf84dd725fcee95c2c684bbf8d3520`.

The producer and wheel use Python 3.14.7. The private consumer uses its pinned
interpreter. The wheel uses the frozen runtime dependencies, including Cyclopts
5.9.0. The reference framework at `240f46dc` supplies metadata, mount and
owned-case validation only. Its candidate repository input explicitly selects
the refreshed producer. Source workers verify their imports against that
producer; installed subjects execute its verified console commands.

The previously qualified lifecycle helpers remain unchanged. Adaptation binds
the producer path and omits the unsupported `--no-artefacts` switch from this
whole-target-only command. It changes no retention or protection rule. Wrong
source and wheel pins both fail specifically before a worker or case starts.

## Observations and retirement

| Subject         | Cases                               | Required positive observations                                                                                   |
| --------------- | ----------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Checkout        | Normal completion; both owners lost | Original scope handle and writer identity; fence refusal; cold control removed; later recovery                   |
| Installed wheel | Normal completion; both owners lost | Actual installed commands; original writer output retained; exclusive recovery; two successful removals per case |

Each scenario uses a real private Buildlimits supervisor, kernel locks and
scope events. Its one-token FIFO admits Python writers only. It is not a grant
from the host compiler pool. A returned token does not establish lease
retirement: the witness retains the original scope descriptor and verifies
writer exit and scope emptiness before recovering only the owned links.

All four accepted case trees and external worker runtimes were removed. An
independent manager-environment query found all twelve owned unit names absent.
The temporary wheel stage was then removed after identity and candidate checks.
The exact wheel remains under the producer's `build/qualified-wheels/`, with
its digest in the receipt. Elapsed timings do not measure systemd worker peak
memory. No production service, device, deployment pin or live target changed.

## Remaining boundaries

The consumer's historical producer assertion and old five-case receipt remain
unchanged. This run does not qualify independently detached work, native
compiler admission, many-agent scale, combined group mutation or a scheduled
systemd cleanup. The combined successor must retain its held-lock/live-name
checks and repeat its own acceptance at its recorded source and runtime.
