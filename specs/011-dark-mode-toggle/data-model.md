# Data model: Dark mode with a theme switch

## Theme choice (browser only)

| Field | Where | Values | Default |
|---|---|---|---|
| `theme` | `localStorage` of the browser | `light`, `dark`, `system` | absent → `system` |

- Any other stored value is treated as `system`.
- Read or write failures (storage blocked) are ignored: the page follows the device, and a click still changes
  the theme for the current page view.
- Never sent to the server; signing out does not touch it.

## Applied theme (derived)

`dark` class on `<html>` = choice is `dark`, or choice is `system` and the device prefers dark. Recomputed on
load (pre-paint script), on every click, and on device theme change while the choice is `system`.

Cycle on click: `light` → `dark` → `system` → `light`.
