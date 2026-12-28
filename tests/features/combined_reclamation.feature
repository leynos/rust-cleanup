Feature: Opt in to pruning old groups in retained targets
  Background:
    Given a recent target with an old group and a fresh group

  Scenario: One normal sweep reclaims a whole target and an old group
    Given a separate cold target
    When the operator runs cleanup with artefacts enabled
    Then the cold target is removed and counted once
    And only the old group disappears from the recent target

  Scenario: A managed build protects its output until the lease ends
    When the operator runs cleanup while a builder holds a shared lease
    Then the lease protects both groups
    When the operator runs cleanup with artefacts enabled
    Then only the old group disappears from the recent target

  Scenario: Invalidating a whole deletion leaves the unit veto in force
    Given two more targets sharing a reclaim unit with one planned whole
    When the cold target gains new activity after planning
    Then neither target in the shared unit loses a group
    And only the old group disappears from the recent target

  Scenario: A required lock disappears after preview
    When the required Cargo lock is missing at cleanup
    Then the group is preserved without removing any member

  Scenario: Output removal succeeds but fingerprint removal fails
    When cleanup cannot unlink the fingerprint files
    Then the failed group records only the removed output

  Scenario: A writer starts between inspection and exclusive acquisition
    When a builder acquires a shared lease after planning
    Then the group is preserved without removing any member
