# Quickstart: validate the new web view

Prerequisites: uv, Node 22+.

1. `make check` — Python tests (API, auth, static serving), UI tests (Vitest) and a type-checked UI build.
2. `cd web && npm run dev` — the UI on http://localhost:5173 (calls to `/api` need a backend; the tests mock them).
3. `make build` — `build/quickread.zip` now contains `quickread/static/index.html` and `assets/`.
4. After deploy (`infra/README.md`): open `tofu output web_url`, sign in with the password from Secrets Manager,
   check the latest digest, switch days, open Topics, send a chat message, sign out. Open `/topics` directly in a
   new tab: it loads after sign-in.
