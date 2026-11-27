# Research: Dark mode with a theme switch

## R1. Applying the saved theme before first paint under `script-src 'self'`

- **Decision**: a classic (non-module) script `web/public/theme.js`, referenced from `<head>` in `index.html`
  before the stylesheet and app bundle. Vite copies `public/` to the build root and leaves a non-module script
  tag untouched; `web.py` already serves any built file by exact name (`no-store`, like `index.html`).
- **Rationale**: a blocking same-origin script runs before the body is parsed, so `<html class="dark">` is set
  before anything is drawn. It satisfies the existing CSP, which forbids inline scripts (the reason the 004 UI
  had no toggle).
- **Alternatives**: inline script with a CSP hash (loosens and couples the CSP to the script bytes, rejected);
  apply in `main.tsx` (module scripts are deferred, so a dark-device user who picked light can see a flash,
  rejected); a cookie read by the server to render the class (server change for a per-browser preference,
  rejected).

## R2. How Tailwind's `dark:` variant follows the choice

- **Decision**: `@custom-variant dark (&:where(.dark, .dark *));` and move the dark palette from
  `@media (prefers-color-scheme: dark) { :root {…} }` to `.dark {…}`. "System" is resolved in script (one
  `matchMedia` check) so CSS has a single source of truth: the class.
- **Rationale**: the documented Tailwind v4 / shadcn pattern; every existing `dark:` utility in the shadcn and
  ui-layouts components keeps working unchanged.

## R3. Native controls (audio and podcast player, scrollbars, form controls)

- **Decision**: `:root { color-scheme: light }` and `.dark { color-scheme: dark }`.
- **Rationale**: the native `<audio controls>` element and scrollbars take their colours from `color-scheme`,
  not from the page's CSS variables. Without this a light choice on a dark device would show a dark player.

## R4. The switch

- **Decision**: one ghost icon button cycling light → dark → system, icon Sun / Moon / Monitor, `aria-label` and
  `title` "Theme: <current>. Switch to <next>." Placed beside sign-out in the top bar, and fixed top-right on the
  sign-in and rating pages.
- **Alternatives**: a dropdown menu (needs a new shadcn dropdown component for three options, rejected); a
  two-state light/dark switch (loses "system", which is the default and the request's likely third state).

## R5. Contrast

- **Decision**: keep the shadcn neutral palette. In dark: foreground `oklch(0.985)` on background `oklch(0.145)`
  is about 17:1 and muted text `oklch(0.708)` on it about 7:1; both pass WCAG AA (4.5:1). The password field moves
  from `neutral-50/950` and `blue-700` to the same tokens as the other inputs.
