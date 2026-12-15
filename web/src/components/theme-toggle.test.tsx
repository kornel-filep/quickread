import { readFileSync } from "node:fs"
import path from "node:path"

import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"

import App from "@/App"
import { ThemeToggle } from "@/components/theme-toggle"
import { at, deviceTheme, mockApi } from "@/test-utils"

const web = path.resolve(import.meta.dirname, "../..")
const isDark = () => document.documentElement.classList.contains("dark")

test("the button names the current and next choice and switches the page", async () => {
  localStorage.setItem("theme", "system")
  render(<ThemeToggle />)
  await userEvent.click(screen.getByRole("button", { name: "Theme: System. Switch to Light." }))
  await userEvent.click(screen.getByRole("button", { name: "Theme: Light. Switch to Dark." }))
  expect(screen.getByRole("button", { name: "Theme: Dark. Switch to System." })).toBeInTheDocument()
  expect(isDark()).toBe(true)
})

test("the switch is on the sign-in page, the top bar and the rating page", async () => {
  at("/")
  mockApi({ "GET digests": { status: 401 } })
  const { unmount } = render(<App />)
  expect(await screen.findByLabelText("Password")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: /^Theme:/ })).toBeInTheDocument()
  unmount()

  mockApi({ "GET digests": { body: { days: [], latest: null } } })
  const top = render(<App />)
  expect(await screen.findByRole("button", { name: "Sign out" })).toBeInTheDocument()
  expect(screen.getByRole("button", { name: /^Theme:/ })).toBeInTheDocument()
  top.unmount()

  at(`/rate/2026-11-26/0/up/${"a".repeat(32)}`)
  mockApi({ "POST rate": { body: { title: "Story 1" } } })
  render(<App />)
  expect(await screen.findByText("Story 1")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: /^Theme:/ })).toBeInTheDocument()
})

test("the pre-paint script applies the saved choice and is loaded from <head> before the app", () => {
  const run = () => new Function(readFileSync(`${web}/public/theme.js`, "utf8"))()
  deviceTheme(false)
  run()
  expect(isDark()).toBe(true)
  localStorage.setItem("theme", "light")
  run()
  expect(isDark()).toBe(false)
  deviceTheme(false)
  localStorage.setItem("theme", "dark")
  run()
  expect(isDark()).toBe(true)
  localStorage.setItem("theme", "nonsense")
  run()
  expect(isDark()).toBe(false)

  const html = readFileSync(`${web}/index.html`, "utf8")
  const head = html.slice(0, html.indexOf("</head>"))
  expect(head).toContain('<script src="/theme.js"></script>')
  expect(html.indexOf("/theme.js")).toBeLessThan(html.indexOf("/src/main.tsx"))
})
