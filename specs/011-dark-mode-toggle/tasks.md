# Tasks: Dark mode with a theme switch

**Input**: design documents in `specs/011-dark-mode-toggle/` (plan, research, data-model, contracts/theme.md)

**Tests**: included (constitution V: new branching logic ships with a test).

## Phase 1: Setup

- [X] T001 Add a `matchMedia` stub (jsdom has none) that tests can switch between light and dark in web/src/test-setup.ts

## Phase 2: Foundational

- [X] T002 Key the dark palette and `dark:` variant on a `.dark` class instead of the media query, and set `color-scheme` per theme (research R2, R3) in web/src/index.css

## Phase 3: User Story 1 - Choose light, dark or system theme (P1)

**Goal**: a working three-way switch whose choice survives reloads and applies before first paint.
**Independent test**: switch to dark, reload: dark; switch to system, flip the device theme: page follows.

- [X] T003 [P] [US1] Pre-paint script applying data-model.md `Theme choice.theme` (unknown → system, storage errors ignored) in web/public/theme.js, loaded blocking from `<head>` in web/index.html
- [X] T004 [P] [US1] `useTheme` hook: read/save data-model.md `Theme choice.theme`, apply the class, cycle light → dark → system, follow device changes while system, tolerate blocked storage, in web/src/lib/theme.ts
- [X] T005 [US1] `ThemeToggle` button per contracts/theme.md (icon, accessible name naming current and next) in web/src/components/theme-toggle.tsx
- [X] T006 [US1] Put the toggle in the top bar beside sign-out in web/src/App.tsx
- [X] T007 [US1] Tests: hook cycle + persistence, unknown value, blocked storage, system follow; toggle label; pre-paint script run against stored values, in web/src/lib/theme.test.ts and web/src/components/theme-toggle.test.tsx

## Phase 4: User Story 2 - Every page reads well in both themes (P1)

**Goal**: all five pages and native controls use the chosen theme.
**Independent test**: light and dark screenshots of each page.

- [X] T008 [P] [US2] Toggle fixed top-right on the sign-in page in web/src/pages/Login.tsx and the rating page in web/src/pages/Rate.tsx
- [X] T009 [P] [US2] Replace hard-coded neutral/blue colours with theme tokens in web/src/components/ui/password-input.tsx
- [X] T010 [US2] Test that sign-in and rating pages show the toggle in web/src/components/theme-toggle.test.tsx

## Phase 5: Polish

- [X] T011 Run `make check`; fix findings
- [X] T012 Light and dark screenshots of sign-in, digest (with audio player), topics, chat, rating page, saved to the project files folder (not the repo). Fix found: the extra button overflowed the phone top bar; tab icons now hide below `sm` in web/src/App.tsx

## Dependencies

T001 → T007; T002 → T003/T004 (class must mean something); T004 → T005 → T006, T008, T010. US2 depends on the
toggle from US1.

## Parallel examples

T003 and T004 (different files); T008 and T009.

## Implementation strategy

US1 is the MVP (the switch on the main pages). US2 completes coverage. Ship both in one PR.
