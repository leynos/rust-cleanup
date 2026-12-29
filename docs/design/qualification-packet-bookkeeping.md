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
