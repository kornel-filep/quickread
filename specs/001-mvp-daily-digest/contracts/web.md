# Contract: web view (Lambda Function URL)

> Superseded by [`specs/004-web-ui-shadcn/contracts/web-api.md`](../../004-web-ui-shadcn/contracts/web-api.md) (2026-11-26).

All routes except `/login` need a valid `session` cookie; otherwise `303` to `/login`.

| Method | Path | Result |
|---|---|---|
| GET | `/login` | sign-in form |
| POST | `/login` | form `password`; on match sets `session` cookie, `303` to `/`; else `401` form with error |
| POST | `/logout` | clears cookie, `303` to `/login` |
| GET | `/` | latest digest, links to the last 30 digests, chat form |
| GET | `/digest/YYYY-MM-DD` | that digest, `404` if none |
| GET | `/topics` | catalogue grouped by category, last 20 changes |
| POST | `/chat` | form `message` (1 to 2000 chars); calls the topics agent; page with the reply |

Responses are HTML with every stored or model-produced string escaped, `Cache-Control: no-store`,
`Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; form-action 'self'`.
