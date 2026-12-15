import { useEffect, useState } from "react"

/** The theme choice, saved per browser (specs/011-dark-mode-toggle/data-model.md). */
export type Theme = "light" | "dark" | "system"
export const NEXT: Record<Theme, Theme> = { light: "dark", dark: "system", system: "light" }

/** Same rules as public/theme.js, which applies the saved choice before first paint. */
export function savedTheme(): Theme {
  let t: string | null = null
  try {
    t = localStorage.getItem("theme")
  } catch {
    return "system"
  }
  if (t === null) return "dark"
  return t === "light" || t === "dark" ? t : "system"
}

/** The current choice and a function that moves to the next one, keeping <html class="dark"> in step. */
export function useTheme() {
  const [theme, setTheme] = useState(savedTheme)
  useEffect(() => {
    const device = matchMedia("(prefers-color-scheme: dark)")
    const apply = () => document.documentElement.classList.toggle("dark", theme === "dark" || (theme === "system" && device.matches))
    apply()
    if (theme !== "system") return
    device.addEventListener("change", apply)
    return () => device.removeEventListener("change", apply)
  }, [theme])

  const cycle = () => {
    const next = NEXT[theme]
    try {
      localStorage.setItem("theme", next)
    } catch {
      // not saved: still applies until the page changes
    }
    setTheme(next)
  }
  return [theme, cycle] as const
}
