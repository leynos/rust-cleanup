# Verification inventory

This document records what the generated (Hypothesis) properties under `tests/`
assert and what their generators leave out. Symbolic search is described in the
[developer guide](developers-guide.md#symbolic-contracts),
and the plan for both in
[design section 9.1](design-doc.md#91-planned-validation-of-existing-code).

## Property inventory

There are 85 `@given` functions and one `RuleBasedStateMachine`. They exercise
repository tooling and test helpers as well as the cleaner. "Uncovered" means
outside what the property generates; named tests may cover some of it. A test
fails when a property is added, renamed or removed without its row.

Table: Existing properties, their assertions, and uncovered domains. Test files
are under `tests/` and are named without the `test_` prefix and `.py` suffix.

| File and property                                                                                     | Asserts                                                                                                             | Uncovered                                                                           |
| ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `scan_roots`: `selection_is_ordered_deduplicated_and_containment_free`                                | No duplicate or nested roots; exactly the outermost set                                                             | Three fixed shapes; order unasserted; links; explicit roots; lazy `home`            |
| `state`: `state_round_trip_preserves_every_generated_identity`                                        | Each saved identity keeps its mode; an unsaved one has none                                                         | Malformed or partly invalid documents; odd path characters; empty map               |
| `pressure_cleanup`: `oldest_first_order_is_monotonic_for_many_synthetic_targets`                      | Deletion order follows activity time                                                                                | Ties; unknown activity; several filesystems; other modes                            |
| `unresolved_pressure_state`: `a_sweep_saves_its_mode_unless_a_reread_fails`                           | Deletions, unresolved flag, and saved mode follow the rereads                                                       | Non-critical starts; custom thresholds; more than four targets; dry run             |
| `fallback_rule`: `acceptance_matches_the_documented_predicate`                                        | Accepts exactly on the predicate; reason is a known token                                                           | Families only as prefixes; reason order when several vetoes hold                    |
| `fallback_noatime`: `only_eperm_is_retried_without_the_flag`                                          | `EPERM` retries once, plainly, with one notice; any other errno is raised unchanged after one call                  | Errors without an `errno`; a failing retry; a flag accepted and ignored             |
| `unread_evidence_properties`: `each_target_is_warned_of_once_for_what_went_unread`                    | One warning per target, counting each unread file once; an absent cache file never; one that failed then went still | One session per target; only `EIO`; a directory that cannot be searched             |
| `unread_evidence_properties`: `a_refusal_changes_no_decision_and_is_noted_when_it_happens`            | Whichever reads are refused, the target is admitted, and noted exactly if a refused file was read                   | One layout with and without rustc metadata; a declined target; real kernel refusals |
| `provenance_properties`: `revalidation_reports_the_first_differing_fact`                              | Reason and match flag follow scripted facts                                                                         | One record; scripted resolve and identity; two identity fields differing            |
| `mount_table`: `every_escaped_mount_point_is_read_back`                                               | Parsed set equals the generated mount points                                                                        | More than six lines; fields besides mount point and optional tags                   |
| `mount_table`: `containment_is_by_whole_path_components`                                              | Containment equals component-prefix test                                                                            | Root `/`; several points at once; the empty set                                     |
| `mount_table`: `a_cut_off_table_never_passes_as_whole`                                                | A cut inside a line returns `None`                                                                                  | Cuts at line ends assert nothing                                                    |
| `mount_table`: `arbitrary_bytes_never_raise`                                                          | Result is `None` or absolute points                                                                                 | Over 200 bytes; near-valid lines are unlikely                                       |
| `lease_inspection_properties`: `where_the_bytes_are_split_never_changes_what_is_parsed`               | Parsed inodes do not depend on chunking                                                                             | Malformed lines; over 40 entries                                                    |
| `lease_inspection_properties`: `the_answer_is_exactly_what_the_passes_delivered`                      | Union of inodes over all passes                                                                                     | Failing passes                                                                      |
| `lease_inspection_properties`: `the_answer_is_none_exactly_when_a_pass_fails`                         | `None` exactly when some pass fails                                                                                 | The content of a successful answer                                                  |
| `lease_inspection_properties`: `a_table_that_shrinks_after_its_first_read_still_yields_what_was_seen` | Every delivered inode is returned; none is invented                                                                 | Growth within the first pass; change within one read                                |
| `lease_identity`: `lease_units_cover_every_ancestor_for_generated_paths`                              | Targets and ancestors, once each, byte order, input-order free                                                      | Links; odd names; paths that exist                                                  |
| `lease_identity`: `reclaim_unit_is_the_outermost_generated_marker`                                    | Result is the outermost shaped ancestor                                                                             | Ancestors above the temporary root; links; unreadable directories                   |
| `lease_registry_properties`: `generated_acquisitions_match_the_holder_model`                          | Lock table agrees with a holder model                                                                               | One unit; no other processes; over 12 operations                                    |
| `lease_unleased_properties`: `a_start_holds_shared_locks_or_nothing`                                  | Busy keeps nothing; acquired holds every tree shared                                                                | Waiting on an exclusive holder; races; descriptor limits                            |
| `cargo_command`: `the_parser_agrees_with_the_reference`                                               | Subcommand and `-C` readings match a reference, or both refuse                                                      | Long options; over four words; `--`                                                 |
| `cargo_config_option_properties`: `the_highest_source_wins_and_nothing_is_dropped`                    | Target directory precedence; `--config` never narrows the lease                                                     | Build directory separately; several configuration files; absolute paths             |
| `cli_arguments`: `a_percentage_is_accepted_exactly_when_int_accepts_it`                               | The option accepts what `int` accepts                                                                               | Range and cross-option checks; other options                                        |
| `path_matching`: `ownership_matches_the_replaced_rule`                                                | Detector answers as the earlier rule did                                                                            | An oracle of equivalence, not of correctness; fixed tree                            |
| `proc_exit`: `one_thread_that_may_still_run_keeps_it_uncertain`                                       | Uncertain unless every other thread has ended                                                                       | Leader variation; unreadable records; over five non-leader threads                  |
| `proc_exit_races`: `a_departure_never_hides_a_thread_the_listing_missed`                              | Verdict follows what was seen ending                                                                                | Arrivals; reused IDs; departures at other instants                                  |
| `proc_exit_retry_properties`: `without_memory_only_the_threads_decide`                                | `ENDED` exactly when every thread has, with `cwd` absent or live                                                    | Unreadable records; races; memory present; over six threads                         |
| `proc_exit_retry_properties`: `retries_only_drop_processes_and_stop_within_the_pauses`                | Fixed pauses, subset and order kept, report counts, no early give-up                                                | A raising look; over six processes; real time                                       |
| `combined_properties`: `lock_shortfall_over_generated_profiles`                                       | Missing outranks unlisted; conditional locks change nothing                                                         | Lock sets other than those the strategy draws                                       |
| `combined_properties`: `eligibility_boundary_and_monotonicity`                                        | Age at the limit is eligible; a newer use never helps                                                               | Several evidence pairs; non-finite times                                            |
| `combined_properties`: `last_use_is_the_latest_of_all_the_evidence`                                   | `last_used` is the maximum                                                                                          | No evidence; non-integer times                                                      |
| `combined_properties`: `plan_never_holds_a_group_under_a_whole_target`                                | Construction fails exactly on nesting                                                                               | Several filesystems; names beyond `a`, `ab`, `b`                                    |
| `combined_properties`: `counts_are_derived_from_dispositions`                                         | Counts equal a direct tally                                                                                         | Duplicate identities; over eight records                                            |
| `harness_removal_properties`: `removal_keeps_its_invariants`                                          | Files changed before their group's check survive; outputs first; shared fingerprints refused                        | Two intruders; survival after a change inside a group's window                      |
| `removal_properties`: `only_a_complete_marker_under_the_prefix_is_ours`                               | Holding exactly on prefix and marker bytes                                                                          | Links; unreadable markers                                                           |
| `removal_properties`: `a_removal_stopped_anywhere_can_be_finished`                                    | Entries whole or absent; syncs precede deletion; rerun finishes                                                     | Two stops; real power loss                                                          |
| `removal_properties`: `making_room_leaves_any_generated_output_whole`                                 | `OUT_DIR` unchanged, fingerprint removed                                                                            | Links; files other than the generated ones                                          |
| `removal_properties`: `the_leftover_sweep_takes_only_what_is_recognized`                              | Unmarked kept; mounts keep all; recognized leftovers finished                                                       | Concurrent change; several scan roots                                               |
| `statsd_endpoint`: `any_valid_port_and_colon_free_host_constructs`                                    | Values are stored unchanged                                                                                         | Hosts with colons, brackets, spaces, tabs or newlines; over 40 characters           |
| `statsd_endpoint`: `any_port_outside_the_range_is_rejected`                                           | Raises `ValueError`                                                                                                 | Non-integer ports                                                                   |
| `statsd_endpoint`: `a_bare_host_round_trips_through_the_parser`                                       | `collector:<port>` parses back                                                                                      | Other hosts; bracketed addresses; malformed text                                    |
| `statsd_lines`: `render_never_emits_a_negative_or_oversized_counter`                                  | A counter is written exactly when in range                                                                          | Counters other than `deleted`; non-integer values                                   |
| `statsd_lines`: `render_never_emits_a_non_finite_timer`                                               | A timer is written exactly when finite and in range                                                                 | Non-float values                                                                    |
| `statsd_lines`: `an_out_of_vocabulary_label_is_always_replaced_by_unset`                              | Unknown `outcome` and `mode` become the sentinel                                                                    | `dry_run`; empty or non-string labels                                               |
| `mutation_workflow`: `detours_and_depth_never_hide_a_named_path`                                      | Returning detours, extra slashes and module depth do not hide a named path                                          | Links; absolute paths; other directory names                                        |
| `upstream_corpus_properties`: `a_unit_is_selected_by_its_newest_time`                                 | Test-local grouping with the production age rule selects what the ages require                                      | Over three units; fractional ages; missing files; production discovery              |
| `upstream_corpus_properties`: `a_newer_file_never_adds_a_unit`                                        | Making one file time newer never selects more                                                                       | Several changes at once; directory times                                            |
| `upstream_corpus_properties`: `a_fresh_own_directory_keeps_the_unit`                                  | Any one recently changed own directory keeps its unit                                                               | Shared directories; several fresh ones                                              |
| `verify_contracts`: `success_needs_every_required_claim_confirmed`                                    | The status is success only when every required claim is confirmed                                                   | Controls and optional claims; over two claims                                       |
| `pressure_properties`: `each_reading_selects_the_latched_mode`                                        | Mode, cutoff and watermark follow the whole history of readings, over generated thresholds                          | Over 20 readings; saved state; unmeasurable readings; usage outside 0 to 100        |
| `pressure_properties`: `sweeps_stop_only_below_the_watermark_and_keep_the_selected_mode`              | Deletion stops strictly below the watermark; the selected mode is saved                                             | Failed readings or deletions; dry runs; changes after planning; order               |
| `planning_properties`: `a_plan_holds_exactly_the_stale_targets_in_a_total_order`                      | Exactly the stale targets, oldest first then by path; unknown activity counted                                      | Locks, leases, builds; measuring activity; fractional timestamps                    |
| `planning_properties`: `the_order_targets_arrive_in_does_not_change_the_plan`                         | Any permutation gives the same plan and reasons                                                                     | Order of filesystems or of discovery across roots                                   |
| `sweep_isolation_properties`: `a_filesystem_is_decided_as_if_it_were_swept_alone`                     | Mode, deletions and saved mode equal those of a solo sweep                                                          | Real mounts; unidentified or unmeasurable filesystems; concurrent sweeps            |
| `scan_root_properties`: `selection_accounts_for_every_declaration_in_first_declared_order`            | First-declared order, idempotence, every declaration a root or one skip                                             | Missing or unreadable roots; link loops; default roots                              |
| `scan_root_properties`: `repeats_and_descendants_declared_later_change_no_root`                       | Later repeats and descendants change no root                                                                        | Additions outside the declared trees; changes during selection                      |
| `config_properties`: `every_unit_has_its_own_scale`                                                   | Seconds are literal; `m`, `h`, and `d` scale by 60, 3,600, and 86,400                                               | Rejected spellings; non-ASCII digits; very long amounts                             |
| `config_properties`: `the_command_line_outranks_the_file_and_the_file_the_defaults`                   | Each setting, the artefact ones included, comes from the highest source                                             | Invalid merged policies; invalid shadowed values; `[scan]`; argument parsing        |
| `artefact_config`: `only_positive_whole_days_are_an_artefact_age`                                     | Every other spelling is refused from the file and the command line                                                  | Non-string TOML values; non-ASCII digits; very long amounts                         |
| `artefact_config`: `the_default_age_does_not_follow_the_mode_cutoffs`                                 | Whatever the mode cutoffs, the age stays two days and the strategy on                                               | Watermarks; an `[cleanup.artefacts]` table; argument parsing                        |
| `state_properties`: `one_invalid_entry_rejects_the_whole_document`                                    | One bad value rejects the document and clears earlier modes                                                         | Bad envelope; non-string or duplicate keys; key syntax                              |
| `telemetry_properties`: `a_record_holds_exactly_the_fields_within_the_vocabulary`                     | Kept fields survive, refused ones are absent, output is strict JSON                                                 | Unknown operation or lifecycle; scalar subclasses; the sink                         |
| `statsd_properties`: `a_refused_field_changes_no_line`                                                | Accepted numbers and labels are written; refused additions alter no line                                            | Records that are not exportable; field order; the socket                            |
| `statsd_properties`: `a_written_value_reads_back_as_the_record_value`                                 | Counter and timer text reads back to the value, without sign or exponent                                            | Integers; values outside 0 to `10**12`                                              |
| `render_properties`: `any_text_becomes_one_writable_line`                                             | The result is printable and the stream accepts it                                                                   | Encodings other than the three drawn; streams with other error handlers             |
| `render_properties`: `only_what_cannot_be_written_is_changed`                                         | Writable characters stay; each other becomes its own escape                                                         | Encodings other than the three drawn; that escapes read back unambiguously          |
| `hypothesis_profile`: `check`                                                                         | Under the profile given, a first call over 200 ms passes; under `default` it fails                                  | One sleeping example; it tests the suite's settings, not the cleaner                |
| `sweep_interruptions`: `each_sweep_satisfies_both_judges`                                             | Removals are allowed at their instant; the outcome matches the design; each target ends in exactly one account      | Changes between two checks of one target; real races, locks, leases and mounts      |
| `inventory_equivalence`: `the_walk_agrees_with_the_frozen_walk`                                       | Activity, unknown included, equals the frozen walk's; a complete set holds each entry once                          | Over six entries; deeper trees; concurrent change; superuser refusals               |
| `planning_decisions`: `a_dry_run_decides_as_the_frozen_walk_would`                                    | Dry-run decisions equal the frozen walk's and follow the drawn ages                                                 | Real runs; over four targets or two filesystems; locks, leases, builds              |
| `planning_listings`: `the_preview_pass_plans_the_same_whole_targets`                                  | With and without artefacts the outcome and the warnings are equal                                                   | Real runs; real locks and leases; more targets than drawn                           |
| `atime_mount_properties`: `no_mount_path_changes_the_class`                                           | Escaped paths, odd bytes and all, leave the class                                                                   | Two entries; other fields fixed                                                     |
| `atime_mount_properties`: `arbitrary_tables_never_raise`                                              | Nothing raises; named lines reach each class                                                                        | Over 200 bytes; one changed field                                                   |
| `atime_mount_properties`: `the_class_is_the_one_the_table_of_cases_gives`                             | Both sources give one row's class, or none                                                                          | `strictatime` with `ro`; unbindable                                                 |
| `atime_mount_properties`: `a_mount_id_has_at_most_twenty_digits`                                      | Up to 20 digits parse; 21 and more do not                                                                           | Over 60 digits; parent ID                                                           |
| `atime_mount_properties`: `a_nul_anywhere_makes_a_table_unusable`                                     | A NUL at any offset gives `unavailable`                                                                             | One entry; one NUL                                                                  |
| `artefact_selection_properties`: `a_unit_keeps_its_oldest_groups_and_counts_the_rest`                 | The oldest four by the planning order, whatever the order of targets; each group planned or counted once            | Other limits; the run's budget; the sweep that settles units                        |
| `artefact_preview_units`: `a_unit_is_settled_on_the_state_of_all_its_targets`                         | A unit with any state but free plans nothing, under the strongest; a free one its oldest groups; in any order       | The real walk and grouping; lock probe; run budget                                  |
| `artefact_properties`: `the_groups_are_those_built`                                                   | Groups hold exactly the members they were built from, under ruined units and barred containers                      | Over six units; three profiles; two ways at once on one container                   |
| `artefact_properties`: `one_recent_time_keeps_a_group`                                                | Each source of last use, made recent alone, keeps its group                                                         | One group; ages under two days; several recent sources                              |
| `artefact_manifest`: `every_stat_value_has_a_digest_of_its_own`                                       | Any device, inode, size, and time a `stat` can hold gives a digest, and a nanosecond changes it                     | Values a file system could not report; listings of several members                  |
| `artefact_properties`: `a_walked_group_lists_every_member`                                            | A walked group lists every written member and all below its roots                                                   | Over three units; two profiles; links and other devices                             |
| `artefact_budget_properties`: `the_budget_keeps_the_oldest_that_fit`                                  | After each offer the oldest run that fits both limits is kept, and losses counted                                   | Four targets of four; equal last use ties by hash only                              |
| `artefact_budget_properties`: `a_budget_short_of_what_is_retained_drops_something`                    | A byte budget one below the traced retention of an offer drops a candidate                                          | Over four profiles and 40 link groups apart from two examples; other interpreters   |

`test_sweep_histories.py` holds the one `RuleBasedStateMachine`, which applies
the same two judges as `each_sweep_satisfies_both_judges` to every sweep of a
history, including the saved mode carried between sweeps. It leaves uncovered
what that row does, and the loading and saving of the state file.

No property in this table calls `is_eligible` or `is_recovered` directly, or
gives `is_eligible` a cutoff of `-inf`; the planner and sweep properties reach
them through their callers. Roadmap task 1.3.2 works on those gaps, and the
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

Roadmap task 1.3.4 has since closed these four gaps, though the sample has not
been run again: `a_refused_field_changes_no_line` varies unknown field names
and holds both sides of `10**12` as an example,
`a_written_value_reads_back_as_the_record_value` reads each written number
back, and `test_scan_root_lazy_home.py` selects default roots with `home` as a
function.
