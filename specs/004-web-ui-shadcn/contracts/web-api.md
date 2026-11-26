# Contract: web view (Lambda Function URL) — replaces 001's `contracts/web.md`

Owner ratings (`/rate/...`, `POST /api/rate`, `POST /api/feedback`, `feedback` in digest responses) are added by
`specs/007-digest-feedback/contracts/web-api.md`.

## Static files (no session needed; they contain no data)

| Method | Path | Result |
|---|---|---|
| GET | `/assets/<hashed file>` | the built file, `Cache-Control: public, max-age=31536000, immutable` |
| GET | any other non-`/api/` path (`/`, `/login`, `/topics`, `/chat`, `/digest/YYYY-MM-DD`, ...) | `index.html`, `Cache-Control: no-store` |

## JSON API

All bodies are JSON. POSTs MUST send `Content-Type: application/json` (else `415`). Every route except
`POST /api/login` needs a valid `session` cookie, else `401 {"error": "sign in"}`. Data responses are `no-store`.

| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/api/login` | `{"password": str}` | `204` + `Set-Cookie: session=...; Max-Age=604800; Path=/; Secure; HttpOnly; SameSite=Strict`; wrong: `401 {"error"}` |
| POST | `/api/logout` | `{}` | `204`, cookie cleared |
| GET | `/api/digests` | | `200 {"days": [up to 30 days, newest first], "latest": {"day", "digest"} or null}` |
| GET | `/api/digests/YYYY-MM-DD` | | `200 {"day", "digest"}`; `404 {"error"}` if none |
| GET | `/api/topics` | | `200 {"topics": [{"id","name","category","kind","weight","keywords"}], "history": [{"at","action","topic_id","undone"}] (last 20)}` |
| POST | `/api/chat` | `{"message": str 1..2000}` | `200 {"reply": str}` (agent errors become a short reply); `400 {"error"}` if invalid |

`digest` = `{"intro", "fallback", "items": [{"title","url","source","summary","reason","topic"}]}` as stored.

Headers on every response: `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'
'unsafe-inline'; img-src 'self'; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self';
frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
(`style-src 'unsafe-inline'` is for the inline `style` attributes motion animates; no inline scripts.)
