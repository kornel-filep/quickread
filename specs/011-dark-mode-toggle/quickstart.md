# Quickstart: validate dark mode

## Automated

```sh
cd web && npm ci && npm test && npm run lint && npm run build
make check   # from the repo root, before the PR is ready
```

Expected: theme hook, toggle and pre-paint script tests pass; `web/dist/theme.js` exists and `dist/index.html`
references it in `<head>`.

## Manual (built UI or live site)

1. Open the site with no saved choice: it matches the device theme.
2. Click the theme button (top right): Light → Dark → System; the page recolours at once and the button's
   label names the current choice.
3. Choose Dark on a light device, reload: dark from the first frame, audio player dark.
4. Choose Light on a dark device: inputs, password field and audio player are light.
5. Choose System, flip the device theme: the page follows without reload.
6. Open `/login` and a `/rate/...` link: the theme button is in the corner.
7. Browser devtools: no CSP violation in the console.
