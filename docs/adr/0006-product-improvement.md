# Keep product improvement separate from personal learning

Readers can use feedback to adjust their own digests without sharing it for product improvement.
Ask for separate permission during taste calibration and leave it off by default.
Use synthetic cases for tests that check whether one reader can access another reader's data.

## Consequences

- Use only structured responses from taste calibration, ratings and blind comparisons. Exclude names, email addresses, chat and free text.
- When a reader withdraws permission, remove their identifiable contributions from active evaluation data.
- Keep operational measurements. Exclude prompts and responses from production logs because they can contain private information.
