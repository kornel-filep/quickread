# Research: Judge agreement

- **R1 Which judge question.** The faithfulness judge (specs/007-live-quality-evals) and the owner's 👍/👎 measure
  different things. Decision: ask the judge the owner's question (would the owner find this useful, given their topics
  and non-interests). Rejected: correlating faithfulness with ratings (construct mismatch; also only 5 random stories a
  day are faithfulness-judged, so overlap with rated stories is tiny).
- **R2 Statistic.** Cohen's kappa = (pₒ − pₑ) / (1 − pₑ), pₑ from both raters' marginal 👍 rates. 95% interval from the
  large-sample standard error √(pₒ(1 − pₒ) / (n(1 − pₑ)²)), clamped to [−1, 1]. It is approximate for small n, which
  is why the summary also carries n and the "too few ratings" note under 30 (a common rule of thumb). Kappa is
  undefined when pₑ = 1 (both raters always gave the same single label). Check: the Wikipedia worked example
  (20 / 5 / 10 / 15 of 50) gives pₒ 0.7, pₑ 0.5, κ 0.4.
- **R3 Raw agreement too.** Kappa punishes skewed data (the owner may rate mostly 👍); raw agreement and both 👍 rates
  make that visible (the "kappa paradox").
- **R4 Window.** Cumulative over all ratings, re-judged daily, capped at the 200 most recent. Weekly kappa with a few
  ratings a week is noise.
- **R5 Inputs.** Title, digest summary, topic label, and the owner's topics (name, kind, keywords). Not the agent's
  "reason" line (it argues for the story). Not the article (cost; usefulness is about the subject, not faithfulness).
- **R6 Where it runs.** In the judge Lambda's daily run (09:00 Budapest), so no new function, schedule or alarm; the
  existing judge-failed alarm covers a failed call.
