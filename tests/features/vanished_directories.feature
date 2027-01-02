Feature: Directories removed during a scan
  Scenario: A directory goes between its listing and its visit
    Given a root holding a short-lived directory and a cold target
    When the short-lived directory is removed during the sweep
    Then the sweep succeeds and deletes the cold target

  Scenario: A scan root goes during its walk
    Given a root holding a short-lived directory and a cold target
    And a second root holding another cold target
    When the first root is removed during the sweep
    Then the sweep fails and deletes nothing
