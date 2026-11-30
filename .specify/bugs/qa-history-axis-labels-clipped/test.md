# Bug Verification: QA history y-axis labels clipped for large values

- **Slug**: qa-history-axis-labels-clipped
- **Tested**: 2026-11-30
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

The new test fails without the fix (ticks "200000"…) and passes with it ("200K"…). The live chart is
checked again after the deploy.

## Checks Performed

- `npx vitest run qa`: 23 passed; with `Trend.tsx` reverted, the new test fails.
- `make check` lint and web steps (checkov cannot build on this Mac; CI runs it).
