# Bug Assessment: QA history y-axis labels clipped for large values

- **Slug**: qa-history-axis-labels-clipped
- **Created**: 2026-11-30
- **Source**: found while taking the after screenshots of specs/021-history-chart-clarity on quickread-qa.kfilep.me
- **Verdict**: valid
- **Severity**: low

## Symptom

"eval tokens in (info)" (values up to 579387) shows y-axis ticks as "000000": the six-digit labels ("200000", "400000",
"600000") are wider than the 34-unit left gutter of the chart, so their first digits are cut off.

## Reproduction

1. Open History, 30d, on the live dashboard (30 Nov 2026 data).
2. Look at "eval tokens in (info)" or "eval tokens out (info)".

## Root cause

`fmt` in `web/qa/src/Trend.tsx` prints values of 10 and more as plain integers. The fitted axis (specs/021) now puts
ticks at round values such as 200000, which need six characters; the gutter fits about five.

## Remediation

Format values of 10000 and more in compact notation ("200K", "1.5M") with the platform `Intl.NumberFormat`. Covers
ticks, the bar label and the zoomed text, which all use `fmt`.
