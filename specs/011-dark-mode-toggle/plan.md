# Implementation Plan: Dark mode with a theme switch

**Branch**: `claude/project-thread-6er0ri` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

The UI already has a dark palette, switched on by `@media (prefers-color-scheme: dark)` only. Switch it on with a
`dark` class on `<html>` instead, set by (a) a tiny external `public/theme.js` loaded blocking in `<head>` so the
saved choice applies before first paint without an inline script (CSP stays `script-src 'self'`), and (b) a
`useTheme` hook plus a one-button `ThemeToggle` (light → dark → system) in the top bar and on the sign-in and
rating pages. The choice lives in `localStorage["theme"]`. `color-scheme` follows the class so native controls
(audio player, scrollbars) match. The password field's hard-coded neutral/blue colours become theme tokens.
Frontend only: no API, Python or infrastructure change.

## Technical Context

**Language/Version**: TypeScript + React 19 (browser); Python 3.13 unchanged
**Primary Dependencies**: existing only (Tailwind v4, shadcn/ui Button, lucide-react icons). No new dependency.
**Storage**: browser `localStorage` key `theme` (`light` | `dark` | `system`); nothing server-side
**Testing**: Vitest + Testing Library (toggle, hook, pre-paint script); `make check`
**Target Platform**: evergreen desktop and mobile browsers, served by the existing Lambda via CloudFront
**Project Type**: web app (existing static frontend in `web/`)
**Performance Goals**: no flash of the wrong theme on load (SC-002); one extra ~300-byte same-origin request
**Constraints**: CSP unchanged (no inline scripts); works with storage blocked
**Scale/Scope**: one user, five screens (sign-in, digest, topics, chat, rating link)

## Constitution Check

- **I. Spec-driven**: spec, plan, tasks committed with the code. PASS
- **II. Smallest complete change**: no new dependency, no theme context/provider library (one hook, the class on
  `<html>` is the shared state), one cycling button instead of a dropdown menu. The pre-paint script duplicates
  ~4 lines of the hook's logic; accepted because it must run before the bundle loads (see research R1). PASS
- **III. Serverless-first**: no infra change. PASS
- **IV. OpenTofu**: no resource change. PASS
- **V. Safety and tests**: CSP not loosened (R1); storage read/write wrapped so a blocked store never breaks the
  page; unknown stored values fall back to system; tests cover the hook, toggle and pre-paint script. PASS
- **VI. Observable**: browser-only preference, no new outcome worth a metric. N/A

Post-design re-check: PASS (no change).

## Project Structure

### Documentation (this feature)

```text
specs/011-dark-mode-toggle/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/theme.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code

```text
web/
├── index.html                       # <script src="/theme.js"> in <head>
├── public/theme.js                  # NEW: pre-paint theme apply (classic script, same origin)
└── src/
    ├── index.css                    # dark variant + palette keyed on .dark; color-scheme per theme
    ├── lib/theme.ts                 # NEW: useTheme hook (read/save choice, apply class, follow system)
    ├── lib/theme.test.ts            # NEW
    ├── components/theme-toggle.tsx  # NEW: cycling button
    ├── components/theme-toggle.test.tsx  # NEW (incl. pre-paint script test)
    ├── components/ui/password-input.tsx  # theme tokens instead of neutral/blue
    ├── test-setup.ts                # matchMedia stub (jsdom has none)
    ├── App.tsx                      # toggle in the top bar
    └── pages/Login.tsx, Rate.tsx    # toggle in the corner (no top bar there)
```

**Structure Decision**: existing `web/` layout; the hook sits in `src/lib`, the toggle next to the other
non-shadcn component code in `src/components`.

## Complexity Tracking

None.
