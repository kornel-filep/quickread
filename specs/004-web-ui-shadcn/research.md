# Research: web view rebuild

## Hosting the built UI
- **Decision**: ship `web/dist` inside the existing Lambda zip as `quickread/static/` and serve it from `web.py`.
- **Rationale**: no new resources, same origin as the API (no CORS), cookie stays `SameSite=Strict`. Bundle is a
  few hundred KB, far under the 6 MB Function URL response limit. Hashed `/assets/*` are cached for a year, so
  repeat visits only fetch `index.html` and data.
- **Alternatives**: S3 + CloudFront (extra resources, OAC, cache invalidation on deploy; not needed for one user);
  API Gateway (cost and config for nothing the Function URL lacks).

## Installing shadcn/ui and ui-layouts
- **Decision**: `web/components.json` with style `new-york`, Tailwind v4, aliases `@/components`, `@/lib/utils`, and
  `registries: {"@ui-layouts": "https://www.ui-layouts.com/r/{name}.json"}`. Components are installed as source with
  `npx shadcn add <name>` and `npx shadcn add @ui-layouts/<name>`, then owned and edited locally (the shadcn model).
- **Finding**: ui-layouts publishes a shadcn registry (`registry.json` with `public/r/<name>.json` in its MIT repo
  github.com/ui-layouts/uilayouts); its website only shows copy-paste install. Its `showhide-pass` item is a fixed
  demo, so it is adapted into a reusable `PasswordInput`; `tabs` (`tab.tsx`) is used for navigation with two edits:
  controlled value (URL sync) and real `<button>`s for keyboard access.
- **Sandbox note**: the build sandbox could not reach ui.shadcn.com or ui-layouts.com, so the registry items were
  installed from the same items served locally (shadcn new-york-v4 source and the ui-layouts registry JSON, both
  from their GitHub repositories). The result is identical to running the CLI against the public registries.

## Dark mode without inline script
- **Decision**: Tailwind `@custom-variant dark (@media (prefers-color-scheme: dark))` and the shadcn dark tokens under
  the same media query; no theme toggle.
- **Rationale**: the CSP forbids inline scripts; following the system theme needs no JS.

## Routing
- **Decision**: a 15-line `usePath` hook over `location.pathname` + `history.pushState`/`popstate`. Routes: `/`,
  `/digest/YYYY-MM-DD`, `/topics`, `/chat`, `/login`. The Lambda returns `index.html` for any non-API, non-asset GET.
- **Alternatives**: react-router (a dependency for 5 routes).

## CSRF and auth for the JSON API
- **Decision**: keep the signed `session` cookie (`Secure; HttpOnly; SameSite=Strict`). POSTs must be
  `Content-Type: application/json` (a cross-site form cannot send that without a CORS preflight, which the Function
  URL does not allow). Unauthenticated `/api/*` returns `401` JSON; the UI then shows sign-in.

## UI tests
- **Decision**: Vitest + Testing Library + jsdom, mocking `fetch`. Covers sign-in, digest, day switching, topics,
  chat (success, failure, validation) and escaping. Runs in `make check`.
