# Shared qualification packet bookkeeping

The unmanaged and compiler-free protocols share allocation and finalization
through `installed_lane_evidence.begin_packet` and `finish_packet`. This atomic
refactor retains the unmanaged catalogue, acceptance predicates, publication
fields and23-member closed packet. Existing native bundle tests and new
namespace-refusal controls exercise the actual filesystem boundary.

Allocation validates the private task and accepts only `publish` or
`capability-publish`, then creates a fresh destination with the original
context. Finalization writes the caller's bounded publication and the existing
manifest. Each caller retains its own fixed members and semantic acceptance.
Failed evidence cannot become successful through finalization.

These helpers are specific to the two qualification packets. They are not
production ports, extension registries, cleaner plug-ins or an alternative
resource handoff. Sharing the existing record/manifest boundary avoids
duplicating filesystem bookkeeping while keeping independent acceptance
contracts visible.

## Exit-only qualification commands

The existing checked_run helper now also provides run_without_output. Its scope
is explicitly output-independent commands, such as the capability fixture's
exclusive account creation and fixed stop operations. No existing helper
offered actual Cuprum capture=False and echo=False together. It reuses the
original deadline/cancellation machinery, preserving existing captured and
checked APIs. No shell, production dependency or alternate command catalogue is
added. Captured inspection commands still use installed_capture and its bounded
streams and observer refusal.

Capability result version2 records an explicit output policy and null streams
for discard; inspection commands retain bounded actual strings. Independent
validation rejects fabricated empty capture and discarded inspection output.
The envelope and fixed command-vector versions stay1. Historical version1
failures remain retained as failures. Command completion proves only direct
exit: fresh account binding and original process/scope retirement remain
separate requirements. Neither local pipe controls nor a later hosted success
identifies the cause of the first hosted timeout.

The third command boundary exposed the same observer-admission guard in
streamed, captured and exit-only paths. installed_capture now owns the shared
require_bounded_observers guard, called before any of those qualification
children starts. Its scope is this existing resource-boundary rule, not general
command execution. The earlier two-location duplication exception is removed
because the guard now has three actual callers. This extraction is committed
separately before the functional command repair.
