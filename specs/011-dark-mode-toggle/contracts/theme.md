# Contract: theme switch (UI)

## Pre-paint script `/theme.js`

- Classic script, same origin, loaded blocking from `<head>` of `index.html` before the stylesheet and bundle.
- Reads `localStorage.theme`; sets `document.documentElement.classList` `dark` per [data-model.md](../data-model.md).
- Must not throw when storage is blocked.

## `ThemeToggle` button

- Role `button`, accessible name `Theme: <Current>. Switch to <Next>.` (Current/Next in Light, Dark, System).
- Click: saves the next choice, applies it at once.
- Present on: top bar (digest, topics, chat), sign-in page, rating page.

## CSS

- `dark:` utilities apply under `.dark` on an ancestor (the `<html>` element).
- `color-scheme` is `light` by default and `dark` under `.dark`.
