Feature: Installed cleanup permits ordinary Cargo recovery
  Scenario Outline: Workspace recovers
    Given an admitted wheel and Cargo <version> for the <vector> profile
    When the installed command prunes a mixed-age workspace and Cargo rebuilds it
    Then the recovered library matches its fresh repeat and the case is gone

    Examples:
      | vector | version |
      | host   | 1.96.0  |
      | host   | 1.97.1  |
      | host   | 1.98.1  |
      | host   | 1.99.1  |
      | host   | 1.100.1 |
      | custom | 1.96.0  |
      | custom | 1.97.1  |
      | custom | 1.98.1  |
      | custom | 1.99.1  |
      | custom | 1.100.1 |
      | triple | 1.96.0  |
      | triple | 1.97.1  |
      | triple | 1.98.1  |
      | triple | 1.99.1  |
      | triple | 1.100.1 |

  Scenario Outline: Check only recovers before conditional lock creation
    Given an admitted wheel and Cargo <version> for the check profile
    When the installed command prunes a checked library before its first build
    Then check restores the library and build adds the conditional lock

    Examples:
      | version |
      | 1.99.1  |
      | 1.100.1 |
