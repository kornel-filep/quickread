// Applies the saved theme before first paint (specs/011-dark-mode-toggle). A file, not inline: the CSP forbids
// inline scripts. Same rules as savedTheme/useTheme in src/lib/theme.ts.
;(function () {
  var t
  try {
    t = localStorage.getItem("theme")
  } catch (e) {} // storage blocked: follow the device
  var dark = t === null || t === "dark" || (t !== "light" && matchMedia("(prefers-color-scheme: dark)").matches)
  document.documentElement.classList.toggle("dark", dark)
})()
