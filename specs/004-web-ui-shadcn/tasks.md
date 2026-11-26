---
description: "Tasks for the web view rebuild with shadcn/ui and ui-layouts"
---

# Tasks: A nicer web view built from shadcn/ui and ui-layouts

**Input**: Design documents from `specs/004-web-ui-shadcn/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/web-api.md

**Tests**: Required (spec FR-007; constitution V).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 Scaffold the Vite + React + TypeScript app with Tailwind v4, `@/` alias, Vitest + Testing Library + jsdom in `web/package.json`, `web/vite.config.ts`, `web/tsconfig*.json`, `web/index.html`, `web/src/main.tsx`, `web/src/test-setup.ts`
- [x] T002 shadcn config with the `@ui-layouts` registry, `cn` helper and new-york neutral theme tokens (light + system dark via media query) in `web/components.json`, `web/src/lib/utils.ts`, `web/src/index.css`
- [x] T003 Install shadcn/ui components (button, card, badge, textarea, native-select, separator, skeleton, spinner, alert, label, input, empty, message, bubble) into `web/src/components/ui/`
- [x] T004 Install ui-layouts `tabs` and `showhide-pass` into `web/src/components/ui/`; make tabs controlled with real buttons, and turn the password demo into a reusable `PasswordInput` (`web/src/components/ui/tab.tsx`, `web/src/components/ui/password-input.tsx`)

## Phase 2: Foundational

- [x] T005 JSON API per contracts/web-api.md (login, logout, digests, digest by day, topics, chat; 401/404/415/400 cases; Decimal to number) and static serving (fixed file list, SPA fallback, asset caching, CSP) in `quickread/web.py`
- [x] T006 [P] Tests for T005: every `/api/` route needs a session, wrong password, tampered/expired cookie, logout, JSON-only POSTs, chat validation and stable agent session, runtime failure reply, digest 404, static asset vs SPA fallback, no path traversal, headers, in `tests/test_web.py`
- [x] T007 Typed fetch wrapper (JSON, 401 to sign-in) and `usePath` router hook in `web/src/api.ts`, `web/src/App.tsx`
- [x] T008 App shell: header with brand, ui-layouts animated tabs (Digest, Topics, Chat) synced with the URL, sign-out; responsive container in `web/src/App.tsx`

## Phase 3: User Story 4 - Stay private (P1)

- [x] T009 [US4] Sign-in screen (card, `PasswordInput`, error message) in `web/src/pages/Login.tsx`
- [x] T010 [P] [US4] Tests: unauthenticated load shows sign-in, wrong password error, successful sign-in shows digest, sign-out returns to sign-in, in `web/src/App.test.tsx`

## Phase 4: User Story 1 - Read today's digest (P1)

- [x] T011 [US1] Digest screen: intro, item cards (title link only for http(s), source, topic badge, summary, reason), day picker over the last 30 days with `/digest/YYYY-MM-DD` URLs, empty state, not-found state, loading skeleton, in `web/src/pages/Digest.tsx`
- [x] T012 [P] [US1] Tests: latest digest shown, switching day changes URL and content, deep link loads that day, empty state, unknown day, markup in stored text shown as text, `javascript:` URL not linked, in `web/src/pages/Digest.test.tsx`

## Phase 5: User Story 2 - Talk to the topics assistant (P1)

- [x] T013 [US2] Chat screen: message bubbles, thinking state, textarea with 1-2000 char limit, Enter to send, error reply keeps the draft, in `web/src/pages/Chat.tsx`
- [x] T014 [P] [US2] Tests: send shows user and reply bubbles, failure shows error and keeps the draft, empty message not sent, in `web/src/pages/Chat.test.tsx`

## Phase 6: User Story 3 - See topics and recent changes (P2)

- [x] T015 [US3] Topics screen: a card per category, interest weight / not-interested badges, keywords, recent changes list with undone marked; refetches when opened (so chat changes show), in `web/src/pages/Topics.tsx`
- [x] T016 [P] [US3] Tests: grouping, badges, history, escaping, in `web/src/pages/Topics.test.tsx`

## Phase 7: Polish

- [x] T017 Build the UI into the zip as `quickread/static` in `scripts/build.sh`; run UI tests and the type-checked build in `scripts/check.sh`; add Node to `.github/workflows/check.yml`
- [x] T018 [P] Update `README.md` (web view, commands) and mark 001's `contracts/web.md` as superseded by `specs/004-web-ui-shadcn/contracts/web-api.md`
- [x] T019 Run `make check`, take phone and desktop screenshots of each screen against a mocked API, run `/ponytail-review`

## Dependencies

Setup (T001-T004) → Foundational (T005-T008) → US4, US1, US2, US3 (independent of each other) → Polish.
T006 can be written alongside T005; each UI test task alongside its screen.

## Parallel example

After T008: T009/T010, T011/T012, T013/T014 and T015/T016 touch different files and can run in parallel.

## Implementation strategy

MVP = Setup + Foundational + US4 + US1 (sign in and read the digest). Then chat (US2), then topics (US3), then polish.
All stories ship in one PR because the old HTML view is replaced, not kept alongside.

## Phase 8: Convergence

- [x] T020 Remove the unused shadcn `input` component (`web/src/components/ui/input.tsx`); sign-in uses `PasswordInput` per Constitution II (unrequested)
