import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, expect, test } from "vitest"

import App from "@/App"
import { at, item, mockApi } from "@/test-utils"

const digests = { days: ["2026-11-26"], latest: { day: "2026-11-26", digest: { intro: "Hello", items: [item(1)] } } }

beforeEach(() => at("/"))

test("no session shows sign-in, a wrong password shows the error", async () => {
  const calls = mockApi({ "GET digests": { status: 401, body: { error: "sign in" } }, "POST login": { status: 401, body: { error: "Wrong password." } } })
  render(<App />)
  await userEvent.type(await screen.findByLabelText("Password"), "nope")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByText("Wrong password.")).toBeInTheDocument()
  expect(calls.at(-1)).toEqual({ route: "POST login", body: { password: "nope" } })
})

test("password can be shown", async () => {
  mockApi({ "GET digests": { status: 401 } })
  render(<App />)
  const input = await screen.findByLabelText("Password")
  expect(input).toHaveAttribute("type", "password")
  await userEvent.click(screen.getByRole("button", { name: "Show password" }))
  expect(input).toHaveAttribute("type", "text")
})

test("signing in shows the digest; signing out returns to sign-in", async () => {
  let signedIn = false
  mockApi({
    "GET digests": () => (signedIn ? { body: digests } : { status: 401, body: { error: "sign in" } }),
    "POST login": () => ((signedIn = true), { status: 204 }),
    "POST logout": () => ((signedIn = false), { status: 204 }),
  })
  render(<App />)
  await userEvent.type(await screen.findByLabelText("Password"), "right")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByText("Story 1")).toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }))
  expect(await screen.findByLabelText("Password")).toBeInTheDocument()
})

test("tabs navigate and update the address bar", async () => {
  mockApi({ "GET digests": { body: digests }, "GET topics": { body: { topics: [], history: [] } } })
  render(<App />)
  await screen.findByText("Story 1")
  await userEvent.click(screen.getByRole("tab", { name: /Topics/ }))
  expect(await screen.findByText("No topics yet.")).toBeInTheDocument()
  expect(location.pathname).toBe("/topics")
  expect(screen.getByRole("tab", { name: /Topics/ })).toHaveAttribute("aria-selected", "true")
  await userEvent.click(screen.getByRole("tab", { name: /Chat/ }))
  expect(location.pathname).toBe("/chat")
  expect(screen.getByRole("textbox", { name: "Message" })).toBeInTheDocument()
})

test("unknown path says not found", () => {
  mockApi({})
  at("/nope")
  render(<App />)
  expect(screen.getByText("Not found.")).toBeInTheDocument()
})
