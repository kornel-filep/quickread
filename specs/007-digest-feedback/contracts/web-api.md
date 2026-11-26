# Contract: web API additions (extends `specs/004-web-ui-shadcn/contracts/web-api.md`)

## Static

| Method | Path | Result |
|---|---|---|
| GET | `/rate/{day}/{item}/{rating}/{sig}` | `index.html` (like every UI route); the page POSTs `/api/rate`. A GET saves nothing. |

## JSON API

| Method | Path | Session | Request | Response |
|---|---|---|---|---|
| POST | `/api/rate` | **not needed** (the signature is the proof) | `{"day": "YYYY-MM-DD", "item": int, "rating": "up"\|"down", "sig": str}` | `200 {"day", "item", "rating", "title"}`; bad signature: `403 {"error": "This rating link is not valid."}`; malformed: `400 {"error"}`; no such digest/item: `404 {"error"}` |
| POST | `/api/feedback` | needed | `{"day", "item", "rating"}` | `200 {"day", "item", "rating", "title"}`; `400` / `404` as above |
| GET | `/api/digests` | needed | | `latest` gains `"feedback": {"<item>": "up"\|"down"}` |
| GET | `/api/digests/YYYY-MM-DD` | needed | | gains `"feedback": {"<item>": "up"\|"down"}` |

POSTs still need `Content-Type: application/json` (415 otherwise). `item` must be a non-boolean integer.
