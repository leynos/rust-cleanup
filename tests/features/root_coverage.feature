Feature: Root coverage
  Scenario: Conventional output
    Given a home with output under all five defaults
    When the operator previews cleanup without roots
    Then five roots and five targets are scanned

  Scenario: Deliberately empty scope
    Given a home with output under all five defaults
    When the operator previews cleanup with an empty root list
    Then no root or target is scanned

  Scenario: Incomplete discovery
    Given two roots with two failures in one
    When the operator runs cleanup on both
    Then one root succeeds and neither loses output
