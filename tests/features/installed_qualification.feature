Feature: Installed qualification command admission
  Scenario Outline: Unsupported placement refuses every external phase
    Given the actual installed qualification command and a private attempt identity
    When the phase "<phase>" runs without supported hosted placement
    Then host admission refuses before qualification evidence is created

    Examples:
      | phase   |
      | survey  |
      | run     |
      | publish |

  Scenario: Failed retirement cannot be published as qualified success
    Given a synthetic owned stage whose real directory removal was refused
    When the real publish command curates that failed attempt
    Then publication fails and preserves the failed stage without success evidence
