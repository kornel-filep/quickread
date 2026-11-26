# Implementation Plan: A nicer web view built from shadcn/ui and ui-layouts

**Branch**: `claude/project-thread-yz5fhn` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

Replace the server-rendered HTML in `quickread/web.py` with a static React single-page app (Vite, TypeScript,
Tailwind v4, shadcn/ui new-york-v4 components, ui-layouts animated tabs and show/hide password input) in `web/`.
The same Lambda and Function URL keep serving everything: the built files ship inside the existing zip, `web.py`
serves them, and the old HTML routes become a small JSON API under `/api/` behind the same password and signed
cookie. No infrastructure change.

## Technical Context

**Language/Version**: Python 3.13 (Lambda, unchanged); TypeScript 5 + React 19 (browser)
**Primary Dependencies**: Vite 7, Tailwind CSS 4, shadcn/ui (radix-ui, class-variance-authority, lucide-react,
clsx, tailwind-merge, tw-animate-css), ui-layouts (motion). Dev: Vitest, Testing Library, jsdom.
**Storage**: unchanged (DynamoDB via `quickread/digest.py`, `quickread/topics.py`)
**Testing**: pytest (API + static serving), Vitest + Testing Library (UI); both in `make check`
**Target Platform**: Lambda Function URL (eu-central-1), evergreen mobile and desktop browsers
**Project Type**: web app (existing Python backend + new static frontend)
**Performance Goals**: first paint of the digest in under 10 s on a phone (SC-001); bundle well under 6 MB Lambda limit
**Constraints**: CSP without third-party origins; no new always-on resources; single user
**Scale/Scope**: one user, 4 screens (sign-in, digest, topics, chat)

## Constitution Check

- **I. Spec-driven**: this spec, plan and tasks are committed with the code. PASS
- **II. Smallest complete change**: one Lambda keeps serving (no S3/CloudFront/API Gateway), no router library
  (pathname + `history.pushState`), no state library, no data-fetching library. New dependencies are the ones the
  owner asked for (shadcn/ui, ui-layouts) and what they require; justified below. PASS
- **III. Serverless-first**: same Lambda Function URL, no idle cost. PASS
- **IV. OpenTofu**: no resource changes; the zip just contains the built UI. PASS
- **V. Safety and tests**: session check on every `/api/` route; JSON-only POSTs plus `SameSite=Strict` against
  CSRF; React renders stored and model text as text; non-http(s) links are not linked; static files served only from
  a fixed list (no path traversal); strict CSP. Tests cover the API, static serving and each UI flow. PASS

Post-design re-check: PASS (no change).

## Project Structure

```text
quickread/web.py          # JSON API + static file serving (replaces HTML rendering)
tests/test_web.py         # API, auth and static serving tests
web/                      # new: Vite + React app
  components.json         # shadcn config, with the @ui-layouts registry
  index.html, vite.config.ts, tsconfig*.json, package.json, package-lock.json
  src/main.tsx, src/App.tsx, src/api.ts, src/index.css
  src/pages/{Login,Digest,Topics,Chat}.tsx
  src/components/ui/*     # shadcn/ui + ui-layouts components (installed source)
  src/lib/utils.ts
  src/*.test.tsx          # UI tests
scripts/build.sh          # builds web/ and copies dist into the zip as quickread/static
scripts/check.sh          # runs UI tests + type-checked build
.github/workflows/check.yml  # adds Node
```

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| Node toolchain + React SPA | shadcn/ui and ui-layouts are React component libraries; the owner asked for them | Server-rendered HTML cannot use them |
| JSON API instead of HTML routes | the SPA fetches data | Keeping both doubles the surface to secure and test |
| `motion` | ui-layouts animated tabs need it | — |
| Serving static files from the Lambda | already deployed, already authenticated origin, zero infra | S3 + CloudFront adds resources, a second origin and CORS for no user-visible gain at one user |
