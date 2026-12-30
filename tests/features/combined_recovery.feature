Feature: Measured recovery across whole targets and retained groups

  Scenario Outline: Stop only on a measured recovery or a lost reading
    Given eligible groups and the pressure history <history>
    When the operator previews and runs combined cleanup
    Then the command exits with <status> and records the stage as <stage>
    And the observed removals and protections match <result>

    Examples:
      | history                   | status | stage      | result |
      | whole-deletion-recovers   | 0      | skipped    | RR     |
      | lost-after-whole          | 3      | failed     | UU     |
      | artefact-batch-recovers   | 0      | completed  | CCRR   |
      | critical-equality         | 0      | completed  | CCRR   |
      | equality-does-not-recover | 3      | completed  | C      |
      | partial-failure-reread    | 0      | failed     | FRR    |
      | reread-fails              | 3      | incomplete | CUU    |
      | lost-after-partial        | 3      | failed     | FUU    |
