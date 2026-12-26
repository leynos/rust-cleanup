# Verification inventory

This document records what the generated (Hypothesis) properties under `tests/`
assert and what their generators leave out. Symbolic search is described in the
[developer guide](developers-guide.md#symbolic-contracts),
and the plan for both in
[design section 9.1](design-doc.md#91-planned-validation-of-existing-code).

## Property inventory

At `f68e5e9` there are 48 `@given` functions and no `RuleBasedStateMachine`.
They exercise repository tooling and test helpers as well as the cleaner.
"Uncovered" means outside what the property generates; named tests may cover
some of it. A test fails when a property is added, renamed or removed without
its row.

Table: Existing properties, their assertions, and uncovered domains. Test files
are under `tests/` and are named without the `test_` prefix and `.py` suffix.

| File and property                                                                                     | Asserts                                                                    | Uncovered                                                                |
| ----------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `config_and_pressure`: `transition_mode_always_produces_a_valid_mode`                                 | Every result is a mode with a positive cutoff, over usage sequences        | Which mode; custom thresholds; usage outside 0 to 100                    |
| `scan_roots`: `selection_is_ordered_deduplicated_and_containment_free`                                | No duplicate or nested roots; exactly the outermost set                    | Three fixed shapes; order unasserted; links; explicit roots; lazy `home` |
| `state`: `state_round_trip_preserves_every_generated_identity`                                        | Each saved identity keeps its mode; an unsaved one has none                | Malformed or partly invalid documents; odd path characters; empty map    |
| `pressure_cleanup`: `oldest_first_order_is_monotonic_for_many_synthetic_targets`                      | Deletion order follows activity time                                       | Ties; unknown activity; input order; several filesystems; other modes    |
| `unresolved_pressure_state`: `a_sweep_saves_its_mode_unless_a_reread_fails`                           | Deletions, unresolved flag, and saved mode follow the rereads              | Non-critical starts; custom thresholds; more than four targets; dry run  |
| `fallback_rule`: `acceptance_matches_the_documented_predicate`                                        | Accepts exactly on the predicate; reason is a known token                  | Families only as prefixes; reason order when several vetoes hold         |
| `provenance_properties`: `revalidation_reports_the_first_differing_fact`                              | Reason and match flag follow scripted facts                                | One record; scripted resolve and identity; several mismatches at once    |
| `mount_table`: `every_escaped_mount_point_is_read_back`                                               | Parsed set equals the generated mount points                               | More than six lines; fields other than the mount point                   |
| `mount_table`: `containment_is_by_whole_path_components`                                              | Containment equals component-prefix test                                   | Root `/`; several points at once; the empty set                          |
| `mount_table`: `a_cut_off_table_never_passes_as_whole`                                                | A cut inside a line returns `None`                                         | Cuts at line ends assert nothing                                         |
| `mount_table`: `arbitrary_bytes_never_raise`                                                          | Result is `None` or absolute points                                        | Over 200 bytes; near-valid lines are unlikely                            |
| `lease_inspection_properties`: `where_the_bytes_are_split_never_changes_what_is_parsed`               | Parsed inodes do not depend on chunking                                    | Malformed lines; over 40 entries                                         |
| `lease_inspection_properties`: `the_answer_is_exactly_what_the_passes_delivered`                      | Union of inodes over all passes                                            | Failing passes                                                           |
| `lease_inspection_properties`: `the_answer_is_none_exactly_when_a_pass_fails`                         | `None` exactly when some pass fails                                        | The content of a successful answer                                       |
| `lease_inspection_properties`: `a_table_that_shrinks_after_its_first_read_still_yields_what_was_seen` | A shrinking table loses and invents nothing                                | Growth; change within one read                                           |
| `lease_identity`: `lease_units_cover_every_ancestor_for_generated_paths`                              | Targets and ancestors, once each, byte order, input-order free             | Links; odd names; paths that exist                                       |
| `lease_identity`: `reclaim_unit_is_the_outermost_generated_marker`                                    | Result is the outermost shaped ancestor                                    | Ancestors above the temporary root; links; unreadable directories        |
| `lease_registry_properties`: `generated_acquisitions_match_the_holder_model`                          | Lock table agrees with a holder model                                      | One unit; no other processes; over 12 operations                         |
| `lease_unleased_properties`: `a_start_holds_shared_locks_or_nothing`                                  | Busy keeps nothing; acquired holds every tree shared                       | Waiting on an exclusive holder; races; descriptor limits                 |
| `cargo_command`: `the_parser_agrees_with_the_reference`                                               | Subcommand and `-C` readings match a reference, or both refuse             | Long options; over four words; `--`                                      |
| `cargo_config_option_properties`: `the_highest_source_wins_and_nothing_is_dropped`                    | Target directory precedence; `--config` never narrows the lease            | Build directory separately; several configuration files; relative forms  |
| `cli_arguments`: `a_percentage_is_accepted_exactly_when_int_accepts_it`                               | The option accepts what `int` accepts                                      | Range and cross-option checks; other options                             |
| `path_matching`: `ownership_matches_the_replaced_rule`                                                | Detector answers as the earlier rule did                                   | An oracle of equivalence, not of correctness; fixed tree                 |
| `proc_exit`: `one_thread_that_may_still_run_keeps_it_uncertain`                                       | Uncertain unless every other thread has ended                              | Leader variation; unreadable records; over five threads                  |
| `proc_exit_races`: `a_departure_never_hides_a_thread_the_listing_missed`                              | Verdict follows what was seen ending                                       | Arrivals; reused IDs; departures at other instants                       |
| `proc_exit_retry_properties`: `without_memory_only_the_threads_decide`                                | `ENDED` exactly when every thread has, whatever `cwd` reads                | Unreadable records; races; memory present; over six threads              |
| `proc_exit_retry_properties`: `retries_only_drop_processes_and_stop_within_the_pauses`                | Fixed pauses, subset and order kept, report counts, no early give-up       | A raising look; over six processes; real time                            |
| `combined_properties`: `lock_shortfall_over_generated_profiles`                                       | Missing outranks unlisted; conditional locks change nothing                | Lock sets other than those the strategy draws                            |
| `combined_properties`: `eligibility_boundary_and_monotonicity`                                        | Age at the limit is eligible; a newer use never helps                      | Several evidence pairs; non-finite times; future times                   |
| `combined_properties`: `last_use_is_the_latest_of_all_the_evidence`                                   | `last_used` is the maximum                                                 | No evidence; non-integer times                                           |
| `combined_properties`: `plan_never_holds_a_group_under_a_whole_target`                                | Construction fails exactly on nesting                                      | Several filesystems; names beyond `a`, `ab`, `b`                         |
| `combined_properties`: `counts_are_derived_from_dispositions`                                         | Counts equal a direct tally                                                | Duplicate identities; over eight records                                 |
| `harness_removal_properties`: `removal_keeps_its_invariants`                                          | Changed files survive; outputs first; shared fingerprints refused          | Two intruders; change inside a group's window                            |
| `removal_properties`: `only_a_complete_marker_under_the_prefix_is_ours`                               | Holding exactly on prefix and marker bytes                                 | Links; unreadable markers                                                |
| `removal_properties`: `a_removal_stopped_anywhere_can_be_finished`                                    | Entries whole or absent; syncs precede deletion; rerun finishes            | Two stops; real power loss                                               |
| `removal_properties`: `making_room_leaves_any_generated_output_whole`                                 | `OUT_DIR` unchanged, fingerprint removed                                   | Links; files other than the generated ones                               |
| `removal_properties`: `the_leftover_sweep_takes_only_what_is_recognized`                              | Unmarked kept; mounts keep all; recognized leftovers finished              | Concurrent change; several scan roots                                    |
| `statsd_endpoint`: `any_valid_port_and_colon_free_host_constructs`                                    | Values are stored unchanged                                                | Hosts with colons; control characters                                    |
| `statsd_endpoint`: `any_port_outside_the_range_is_rejected`                                           | Raises `ValueError`                                                        | Non-integer ports                                                        |
| `statsd_endpoint`: `a_bare_host_round_trips_through_the_parser`                                       | `collector:<port>` parses back                                             | Other hosts; bracketed addresses; malformed text                         |
| `statsd_lines`: `render_never_emits_a_negative_or_oversized_counter`                                  | A counter is written exactly when in range                                 | The `deleted` field only                                                 |
| `statsd_lines`: `render_never_emits_a_non_finite_timer`                                               | A timer is written exactly when finite and in range                        | Non-float values                                                         |
| `statsd_lines`: `an_out_of_vocabulary_label_is_always_replaced_by_unset`                              | Unknown `outcome` and `mode` become the sentinel                           | `dry_run`; empty or non-string labels                                    |
| `mutation_workflow`: `detours_and_depth_never_hide_a_named_path`                                      | Returning detours, extra slashes and module depth do not hide a named path | Links; absolute paths; other directory names                             |
| `upstream_corpus_properties`: `a_unit_is_selected_by_its_newest_time`                                 | The test-local selection matches the age rule computed from the ages       | Over three units; fractional times; missing files; no production code    |
| `upstream_corpus_properties`: `a_newer_file_never_adds_a_unit`                                        | Making one file time newer never selects more                              | Several changes at once; directory times                                 |
| `upstream_corpus_properties`: `a_fresh_own_directory_keeps_the_unit`                                  | Any one recently changed own directory keeps its unit                      | Shared directories; several fresh ones                                   |
| `verify_contracts`: `success_needs_every_required_claim_confirmed`                                    | The status is success only when every required claim is confirmed          | Controls and optional claims; over two claims                            |

No property in this table asserts the hysteresis table over custom thresholds,
or reaches `exit_watermark`, `is_eligible` with `None` or `-inf`, or
`is_recovered` directly. Roadmap tasks 1.3.2 and 1.3.3 work on those gaps; the
contracts under `tests/contracts/` already search parts of them.

## What mutation testing says about the inventory

A sample of 223 mutants of `roots.py` and `statsd_lines.py` (mutmut 3.10.0,
whole test suite, 2026-12-25, at `ee59753`, the head of pull request 98, which
landed as `07d81e9`) left 25 survivors. A survivor is a changed program that no
selected test rejected. Each was classified by reading the change; the cases
marked as trialled were also run.

Table: Surviving mutants by cause. Numbers are mutmut's mutant numbers.

| Survivors                                               | Count | Class                 | Reason                                                                     |
| ------------------------------------------------------- | ----- | --------------------- | -------------------------------------------------------------------------- |
| `_resolve` 1                                            | 1     | Equivalent            | `strict=None` behaves as `strict=False`                                    |
| `_format_number` 8, 9, 13, 18, 19                       | 5     | Equivalent            | `repr` of a float has no `E` or `X` and always has a point or exponent     |
| `_label_value` 11, 13                                   | 2     | Equivalent            | The default vocabulary is unreachable: only `outcome` and `mode` get there |
| `_classify` 15 to 21                                    | 7     | Unreachable on 3.14   | All in the `RuntimeError` branch (trialled: no such exception)             |
| `_candidate_roots` 3, 6, 16; `select_scan_roots` 15, 18 | 5     | Equivalent to callers | They change `builtin` on nested skips; only absent roots consult it        |
| `_field_line` 1 (`or` to `and`)                         | 1     | Gap                   | No test sends a numeric field outside the vocabulary                       |
| `_bounded_number` 9 (`<=` to `<`)                       | 1     | Gap                   | No test sends exactly `10**12`                                             |
| `_format_number` 3, 10                                  | 2     | Gap                   | No test checks the written text of a float with over six decimals          |
| `_candidate_roots` 9                                    | 1     | Gap                   | No test selects default roots with `home` as a function, as the CLI does   |

So 5 survivors are gaps, 13 are equivalent (5 of them only as far as current
callers go: `SkippedRoot.builtin` is a documented attribute that a direct
assertion would pin), and 7 are in code that cannot run.

What the survivors say about the properties:

- `render_never_emits_a_negative_or_oversized_counter` draws `st.integers()`,
  which is unlikely to hit the bound. Add `@example(10**12)` and
  `@example(10**12 + 1)`.
- `render_never_emits_a_non_finite_timer` asserts that a line is written, not
  what it says. Assert that the written number reads back as the input.
- No property varies the field name, so nothing states that an unknown numeric
  field is dropped. This is the most serious gap: that rule stops a forged
  record widening the series. It belongs to 1.3.4.
- The `home` gap is in no property's domain; an example test is enough.
