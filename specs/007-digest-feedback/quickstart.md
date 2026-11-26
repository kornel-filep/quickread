# Quickstart: validate the digest feedback loop

## Offline (no AWS)

```sh
make check   # unit tests cover signing, tampering, validation, metric deltas, routes, email links, UI, export
```

## After deploy (owner)

1. Wait for the next digest email (or run the daily Lambda for a day without a digest). Each story shows
   "👍 Useful · 👎 Not for me".
2. Open a 👍 link in a private window: the page says "Saved: useful" and names the story.
3. Edit one character of the link's signature and open it: "This rating link is not valid."
4. Open the web view: that story's 👍 is pressed. Press 👎: it switches.
5. CloudWatch dashboard `quickread`, widget "Owner feedback": `FeedbackUseful` and `FeedbackNotUseful` net to 0 and 1
   for that story; "Approval %" reflects it.
6. `make feedback-drafts` (AWS credentials with `dynamodb:Query` on `quickread`): `build/feedback-drafts.jsonl` has one
   draft per rating. Review, rewrite as synthetic if needed, and append chosen lines to `evals/golden/ranking.jsonl`;
   `make check` validates them.
