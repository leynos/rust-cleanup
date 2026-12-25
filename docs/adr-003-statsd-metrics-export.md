# Architectural decision record (ADR) 003: Export sweep telemetry over StatsD

## Status

Accepted. Implemented by the StatsD event sink, the command-line wiring, and the
`statsd_exporter` mapping shipped with this change.

Amended on 2026-12-25; see [Amendments](#amendments).

## Date

2026-12-16.

## Context and problem statement

The sweep already emits bounded telemetry: one prefixed single-line JSON record
per start and finish boundary on the `rust_cleanup.events` logger, with a fixed
operation, lifecycle, outcome, and mode vocabulary plus bounded counters
(design §7.3). Nothing publishes those records to a metrics backend. An
operator can read one journal, but cannot graph reclaim rate, sweep duration,
or unresolved pressure over time, and cannot alert on any of them.

Publishing them requires a decision, not just a loop: a backend, a process that
collects the records, an endpoint configuration point, and a fixed mapping from
the record vocabulary to metric names and labels. The package has no runtime
dependency beyond the standard library, and that is a deliberate property of a
tool that runs unattended from a systemd timer on build hosts.

## Decision drivers

- Keep the runtime dependency set empty. A Python Prometheus client, an
  OpenTelemetry SDK, or an exporter framework would all add one.
- Do not change the record vocabulary, the emission points, the stderr
  transcript, or the `rust-cleanup-event` contract. The cleanup tests assert
  those, and an exporter is a consumer, not a second instrumentation path.
- Keep every exported label inside a fixed vocabulary. Paths, mount points,
  correlation tokens, and raw error text stay out, as they already do for the
  records themselves.
- Work with one-shot invocations from a systemd timer: each run must publish its
  own metrics without a resident process of its own.
- Make the export opt-in, so an unconfigured host behaves exactly as before.

## Requirements

### Functional requirements

- A sink implementing the existing `EventSink` port publishes accepted records
  to a metrics backend, with the endpoint configured outside the TOML schema.
- Series exist for sweep counts by outcome, span durations, reclaimed,
  protected, scanned, omitted, and unidentified targets, deletion failures, and
  unresolved pressure.
- The operator can answer "is reclamation keeping up with pressure?" from the
  exported series alone, and can distinguish a healthy recovery from a cleaner
  that has stopped running.
- Disabling the export, or failing to reach the endpoint, never changes cleanup
  behaviour, exit status, or the stderr transcript.

### Technical requirements

- No new runtime dependency; the wire protocol is implemented with `socket`.
- Metric names and label values are derived mechanically from the existing
  operation and field vocabularies; a second naming scheme is not introduced.
- An out-of-vocabulary label value or metric field is dropped rather than
  written, and a test proves it.
- A secrecy test proves that no path, mount point, or raw exception text can
  reach the exporter.
- The sink fails soft: a send error is reported once and the sweep continues.

## Options considered

### Option A: Prometheus textfile collector

Write a `.prom` file per run into `node_exporter`'s textfile directory. This
adds no dependency and no resident process, and Prometheus scrapes the files
directly.

It cannot express span durations as observations: a textfile is a snapshot, so
a timer would be published as a summary of one run or not at all, and
`node_exporter` must be configured with a writable directory. It also makes the
cleaner responsible for atomic file rotation and stale-series expiry, which is
a new failure mode in the safety-critical path.

### Option B: StatsD over UDP to a host-local `statsd_exporter`

Each run sends one datagram per metric to `127.0.0.1:9125`, where
`statsd_exporter` accumulates counters and histograms and exposes them for
Prometheus to scrape. The protocol is a single text line per metric, so it
needs only `socket`. `statsd_exporter` is a well-tested, single-purpose
collector that owns series state, TTL, and the Prometheus exposition.

The cost is one extra host process and a mapping file. Neither is in the
cleanup's failure domain: the sink sends and forgets, and an absent or broken
exporter costs metrics, not cleanups.

### Option C: OTLP to an OpenTelemetry collector

OTLP would carry real trace spans as well as metrics, but the Python SDK is a
large runtime dependency, and the tracer would become a second instrumentation
path beside the existing bounded records. It also requires a collector process
that is far heavier than the metric problem warrants.

### Option D: Direct Prometheus client library

The Prometheus Python client expects a long-lived process with an HTTP
endpoint. A one-shot run would have to start and stop a server for every sweep,
or write the textfile format that Option A already covers with less code.

| Topic                   | A: textfile    | B: StatsD exporter | C: OTLP        | D: client library |
| ----------------------- | -------------- | ------------------ | -------------- | ----------------- |
| Runtime dependency      | none           | none               | OTel SDK       | Prometheus client |
| Resident process        | node_exporter  | statsd_exporter    | OTel collector | in-process server |
| Duration observations   | snapshots only | histograms         | histograms     | histograms        |
| Writes into safety path | yes (files)    | no (UDP send)      | no             | no                |
| Real trace spans        | no             | no                 | yes            | no                |

_Table 1: Collector options against dependency, process, and failure surface._

## Decision outcome / proposed direction

Adopt Option B. A `StatsdEventSink` adapter implements `EventSink`, renders
each accepted record as DogStatsD-tagged StatsD lines, and sends them over UDP
to an endpoint taken from the `RUST_CLEANUP_STATSD_ENDPOINT` environment
variable. The command line composes it beside `LoggingEventSink` through a
`FanoutEventSink`, so the journal transcript is unchanged and is still written.
The systemd drop-in supplies the variable, so the TOML schema, the CLI surface,
and the library API are unchanged. An unset or empty variable disables the
export and leaves the default logging sink exactly as it was.

`statsd_exporter` runs as a user service beside the timer. It maps
`rust_cleanup_*` names to Prometheus series, converts the millisecond timers to
seconds, and holds the counter and histogram state that a one-shot process
cannot.

### Metric names and labels

Every exported name is derived mechanically from the record: the operation
becomes part of the name, and each bounded numeric field becomes a counter.

| Record                             | Series                                      | Type    |
| ---------------------------------- | ------------------------------------------- | ------- |
| Any `finish` boundary              | `rust_cleanup_<operation>_span_total`       | counter |
| `finish` with `duration_ms`        | `rust_cleanup_<operation>_duration_seconds` | timer   |
| `finish` with other numeric fields | `rust_cleanup_<operation>_<field>_total`    | counter |

_Table 2: The three series families and the record fields they come from._

Labels are restricted to the token fields of the emitting record: `outcome`,
`mode`, and `dry_run`. `lifecycle` is not exported because every exported
record is a finish boundary. `correlation` is never exported: it is per-run,
and a per-run label would make every sweep its own series.

`dry_run` is written as `unset` on a record that omits it. That matters for
`filesystem_decision`: the record's `deleted` counter carries planned deletions
in a dry run, and the finish record does not itself say which. A dashboard must
therefore treat a `dry_run="unset"` counter as ambiguous and prefer a series
the run distinguishes: `rust_cleanup_deletion_deleted_total` carries the
reclaimer's real deletions only, because the reclaimer emits it only on the
non-dry path. A `deleted` query for space actually freed uses that series, not
the filesystem-decision one. Closing the ambiguity by adding `dry_run` to the
filesystem-decision finish record would change the journal contract, which this
ADR keeps out of scope; it is recorded as a follow-up.

### Trace spans

Keep the current injected-clock spans and export their durations. Not every
boundary carries a duration: `invocation`, `sweep`, `active_build_inspection`,
`state_load`, `state_save`, `discovery`, `filesystem_decision`, and `deletion`
do, while `lock`, `recovery_watermark`, `unresolved_pressure`, and
`sidecar_publication` emit a finish record without `duration_ms`. All of those
records still contribute their `_span_total` count. The usage read has no span
of its own; it is measured inside planning and reported through
`filesystem_decision` and `recovery_watermark`, so its timing is not separately
observable.

A `rust_cleanup_<operation>_duration_seconds` histogram is the same information
in the backend's shape. Adding an OpenTelemetry tracer would duplicate that
vocabulary behind a dependency, and the sweep's useful timing questions are
answered by per-operation latency distributions rather than by cross-process
trace context.

## Goals and non-goals

- Goals:
  - Publish the existing bounded records to a Prometheus-scrapable backend.
  - Keep the export opt-in, dependency-free, and outside the cleanup's failure
    domain.
  - Fix the metric and label vocabulary so dashboards and alerts are stable.
- Non-goals:
  - Changing the record vocabulary, the emission points, or the stderr
    transcript.
  - Exporting per-target detail; receipts remain the local, path-bearing record.
  - Distributed tracing or trace-context propagation between processes.
  - A second cleaner or a resident sweeper.

## Known risks and limitations

- UDP is fire-and-forget: a dropped datagram loses one metric sample, and the
  cleaner never retries. This is acceptable for counters that a later sweep
  re-increments and for histograms that accumulate in the exporter.
- `statsd_exporter` state is in memory. Restarting it resets counters and
  histogram buckets, so `rate()` across a restart is wrong for one evaluation
  window. Counters in Prometheus handle the reset if the exporter is scraped
  before and after.
- Filesystem usage percent is not exported, and that is a deliberate
  resolution of two issue requirements that conflict. The issue asks for a
  filesystem-usage series, and it also puts a change to the record vocabulary
  out of scope. The bounded record fields carry no usage value: usage exists
  only in the human-readable diagnostics line, never in an event record, and the
  `filesystems` counter counts filesystems rather than reporting their
  capacity. A usage series therefore cannot be derived without adding a field
  to the vocabulary, which the issue rules out and the cleanup tests and the
  secrecy guarantees are asserted against. This ADR keeps the vocabulary fixed
  and records the usage series as follow-up work needing an explicit scope
  change on the issue. The scope resolution is also recorded on
  [issue #56](https://github.com/leynos/rust-cleanup/issues/56). Until then,
  pressure is observable through `rust_cleanup_unresolved_pressure_span_total`
  and the `rust_cleanup_recovery_watermark_span_total` outcomes, which report
  whether reclamation kept up even though they do not report capacity.
- One datagram is sent per line. A sweep emits tens of lines, far below any
  MTU, and batching is unnecessary.

## Architectural rationale

The sink is an outbound adapter over the existing `EventSink` port, wired at
the command-line composition root like the logging sink. The domain keeps
depending on `EventPort`, the vocabulary stays owned by
`rust_cleanup.observability`, and the adapter derives its names from that
vocabulary instead of restating it. Configuration through the environment keeps
the adapter's endpoint a deployment concern, which is where the systemd unit
already lives.

## Amendments

### A1: retried processes (2026-12-25)

This amendment adds to [Metric names and labels](#metric-names-and-labels)
above, which is left as accepted. The `active_build_inspection` finish record
carries `retried_processes`, `retry_rounds` and `unsettled_processes` when
processes caught exiting were set aside, and omits them otherwise. They export
as counters like any other numeric field.
