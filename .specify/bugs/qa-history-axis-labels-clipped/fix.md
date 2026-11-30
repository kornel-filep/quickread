# Bug Fix: QA history y-axis labels clipped for large values

- **Slug**: qa-history-axis-labels-clipped
- **Fixed**: 2026-11-30
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

`fmt` in `web/qa/src/Trend.tsx` formats values of 10000 and more with `Intl.NumberFormat("en", { notation: "compact",
maximumFractionDigits: 1 })`, so 579387 on a 0–600000 axis reads "0, 200K, 400K, 600K". Smaller values are unchanged.

## Files

- `web/qa/src/Trend.tsx`: compact formatting in `fmt`.
- `web/qa/src/App.test.tsx`: a chart with values 0 and 579387 shows "200K", "400K", "600K" ticks.
