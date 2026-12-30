Feature: Retain the selected mode across mixed cleanup invocations

  Scenario Outline: A recovery reading does not replace the selected mode
    Given a fresh command state with an unrelated filesystem
    When an initial reading of <start> selects <first> before recovery
    Then the next reading of <next> selects <second> for new candidates

    Examples:
      | start | first    | next | second   |
      | 97    | critical | 92   | critical |
      | 95    | critical | 90   | critical |
      | 97    | critical | 89   | pressure |
      | 80    | pressure | 76   | pressure |
      | 82    | pressure | 75   | pressure |
      | 82    | pressure | 74   | normal   |
      | 76    | normal   | 76   | normal   |
