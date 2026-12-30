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
