# Research: Digest feedback loop

## R1. How an email rating link proves it came from the owner

- **Decision**: HMAC-SHA256 over `feedback|{day}|{item}|{rating}` with the web secret's existing `cookie_key`,
  hex, first 32 characters (128 bits). The link carries day, item, rating and the signature; the server recomputes
  and compares with `hmac.compare_digest`.
- **Rationale**: no new secret, no stored tokens, nothing to expire or clean up. The `feedback|` prefix keeps the
  signed strings disjoint from session cookies (`{expiry}.{hex}`), so a rating signature can never be replayed as a
  session and the other way round. 128 bits cannot be guessed.
- **Alternatives**: require sign-in (the session cookie is `SameSite=Strict`, so it is not sent when a mail app
  opens the link: every rating would hit the sign-in page); random tokens stored in DynamoDB (writes, storage and
  TTL for nothing the HMAC does not already give); a JWT library (a dependency for a fixed four-field message).

## R2. Keeping link scanners from rating

- **Decision**: the email link opens a page of the web UI (`/rate/{day}/{item}/{rating}/{sig}`, served as
  `index.html` like every UI route). The page's script POSTs the four values as JSON to `/api/rate`; only that POST
  saves. A plain `GET` of the link changes nothing.
- **Rationale**: mail security scanners fetch links but rarely run scripts, and the JSON POST is the same CSRF guard
  the rest of the API uses. One tap, one page load (SC-001).
- **Alternatives**: save on `GET` (any prefetch or scanner would rate); a confirm button on the page (a second tap for
  every rating, fewer ratings). A scanner that does run scripts can still rate; the owner can switch it in the web
  view (assumption in the spec).

## R3. Where the daily Lambda gets the web address for the links

- **Decision**: env `WEB_FUNCTION=quickread-web`; at send time the daily Lambda calls
  `lambda:GetFunctionUrlConfig` once and appends the path. Any failure (no permission, no URL, secret unreadable)
  is logged and the email goes out without rating links (FR-010).
- **Rationale**: the function URL is random, and passing `aws_lambda_function_url.web.function_url` into the daily
  function's environment is a dependency cycle in OpenTofu (both functions are instances of one `for_each`
  resource, and the URL depends on that resource). The function name is static, so no cycle.
- **Alternatives**: put the URL into the web secret (mixes config into a secret and rewrites the secret version);
  an SSM parameter (a new resource and a new call for the same thing); split the `for_each` (churns both Lambdas'
  state addresses).

## R4. Storage

- **Decision**: the existing table. `pk = "FEEDBACK"`, `sk = "{day}#{item:02d}"`, one item per rated story,
  overwritten on change. `PutItem` with `ReturnValues=ALL_OLD` gives the previous rating in the same call. A day's
  ratings are one `Query` (`begins_with(sk, "{day}#")`).
- **Rationale**: single-table pattern already used for topics, history, digests and seen URLs; no new resource, no
  deploy-role change.
- **Least privilege**: the web Lambda gets `dynamodb:PutItem` only with `dynamodb:LeadingKeys = ["FEEDBACK"]`, so it
  still cannot overwrite topics or digests.

## R5. The quality metric

- **Decision**: one EMF line per rating write with two metrics, `FeedbackUseful` and `FeedbackNotUseful`, each the
  change (−1, 0 or +1) against the previous rating; nothing is printed when the rating did not change. The dashboard
  plots both weekly sums and `IF(u+d > 0, 100*u/(u+d))` as "Approval %" on the right axis, all at one 7-day period:
  metric math needs its operands at one period, and a few ratings a day make daily approval too noisy to read.
- **Rationale**: deltas make the running totals equal the stored ratings (SC-003) without a counter in DynamoDB or a
  scheduled job; EMF is the project's metric primitive (constitution VI) and cannot fail the request.
- **Alternatives**: a plain +1 per click (re-rating double counts); a nightly job that counts the table (a schedule and
  code for one number). No dimensions (topic and channel are EMF properties, searchable in Logs Insights), so the
  metric costs two custom metrics.
- **No alarm**: a low approval rate is not something to act on at once; live-eval alarms are separate work.

## R6. From ratings to golden cases

- **Decision**: `evals/feedback.py` (run with `make feedback-drafts`, needs AWS read access) writes
  `build/feedback-drafts.jsonl`: one golden ranking case per rating, ids after the highest `rank-NNN`, URL
  `https://eval.example/feedback/{day}-{item}`, the stored title, the stored summary as excerpt, `label`
  `interested` for 👍 and `neutral` for 👎, `lang` `en`. The owner reviews and appends the ones he wants.
- **Rationale**: the golden set must stay synthetic and reviewed (constitution VI, `.claude/rules/evals.md`); a draft
  file in the ranking format makes that a copy-paste. `build/` is already gitignored.
- **Alternatives**: append straight to `evals/golden/ranking.jsonl` (unreviewed real data in the golden set); 👎 as
  `not_interested` (that label means "matches a non-interest and must never appear", which a 👎 does not say).
