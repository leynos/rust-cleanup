Feature: Recovery after refusing a late writer or an unreadable lock

  Scenario Outline: Only the younger unit can determine recovery
    Given an older protected <layout> group and a younger group in another unit
    When a critical cleanup encounters <fault> after selection and then <result>
    Then the first unit is preserved for <reason> without a reread
    And the younger unit reclaims its group before observing <result>
    And a new command reclaims the original protected group after release

    Examples:
      | layout   | fault             | reason             | result    |
      | legacy   | shared lease      | lease-held         | loss      |
      | legacy   | unavailable lease | lease-unknown      | loss      |
      | legacy   | occupied lock     | guard-busy         | loss      |
      | legacy   | missing lock      | guard-lock-missing | loss      |
      | legacy   | unreadable names  | guard-unknown      | loss      |
      | legacy   | shared lease      | lease-held         | recovery  |
      | legacy   | unavailable lease | lease-unknown      | recovery  |
      | legacy   | occupied lock     | guard-busy         | recovery  |
      | legacy   | missing lock      | guard-lock-missing | recovery  |
      | legacy   | unreadable names  | guard-unknown      | recovery  |
      | per-unit | shared lease      | lease-held         | loss      |
      | per-unit | unavailable lease | lease-unknown      | loss      |
      | per-unit | occupied lock     | guard-busy         | loss      |
      | per-unit | missing lock      | guard-lock-missing | loss      |
      | per-unit | unreadable names  | guard-unknown      | loss      |
      | per-unit | shared lease      | lease-held         | recovery  |
      | per-unit | unavailable lease | lease-unknown      | recovery  |
      | per-unit | occupied lock     | guard-busy         | recovery  |
      | per-unit | missing lock      | guard-lock-missing | recovery  |
      | per-unit | unreadable names  | guard-unknown      | recovery  |
