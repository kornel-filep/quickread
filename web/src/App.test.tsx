import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, expect, test } from "vitest"

import App from "@/App"
import { at, item, mockApi, reader } from "@/test-utils"

const digests = { days: ["2026-11-26"], latest: { day: "2026-11-26", digest: { intro: "Hello", items: [item(1)] } } }

beforeEach(() => at("/"))

test("no session shows sign-in, a wrong password shows the error", async () => {
  const calls = mockApi({
    "GET me": { status: 401, body: { error: "sign in" } },
    "POST login": { status: 401, body: { error: "Wrong password." } },
  })
  render(<App />)
  await userEvent.type(await screen.findByLabelText("Email"), reader.email)
  await userEvent.type(await screen.findByLabelText("Password"), "nope")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByText("Wrong password.")).toBeInTheDocument()
  expect(calls.at(-1)).toEqual({ route: "POST login", body: { email: reader.email, password: "nope" } })
})

test("password can be shown", async () => {
  mockApi({ "GET me": { status: 401 } })
  render(<App />)
  const input = await screen.findByLabelText("Password")
  expect(input).toHaveAttribute("type", "password")
  await userEvent.click(screen.getByRole("button", { name: "Show password" }))
  expect(input).toHaveAttribute("type", "text")
})

test("signing in shows the digest; signing out returns to sign-in", async () => {
  let signedIn = false
  mockApi({
    "GET me": { status: 401 },
    "GET digests": () => (signedIn ? { body: digests } : { status: 401, body: { error: "sign in" } }),
    "POST login": () => ((signedIn = true), { body: reader }),
    "POST logout": () => ((signedIn = false), { status: 204 }),
  })
  render(<App />)
  await userEvent.type(await screen.findByLabelText("Email"), reader.email)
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

test("unknown path says not found", async () => {
  mockApi({})
  at("/nope")
  render(<App />)
  expect(await screen.findByText("Not found.")).toBeInTheDocument()
})

test("authenticator enrollment never opens a digest before verification and recovery codes", async () => {
  const calls = mockApi({
    "GET me": { status: 401 },
    "POST login": { body: { step: "enroll", flow: "abc", email: reader.email, secret: "TESTKEY" } },
    "POST mfa": { body: { ...reader, admin: true, mfa: true, codes: ["unique-code"] } },
    "GET digests": { body: digests },
  })
  render(<App />)
  await userEvent.type(await screen.findByLabelText("Email"), reader.email)
  await userEvent.type(screen.getByLabelText("Password"), "pw")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByText("TESTKEY")).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText("Authenticator code"), "123456")
  await userEvent.click(screen.getByRole("button", { name: "Verify" }))
  expect(await screen.findByText("unique-code")).toBeInTheDocument()
  expect(calls.some((c) => c.route === "GET digests")).toBe(false)
  await userEvent.click(screen.getByRole("button", { name: "I saved my codes" }))
  expect(await screen.findByText("Story 1")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Administration" })).toBeInTheDocument()
})

test("detects Hungarian, falls back to English and allows manual switching", async () => {
  mockApi({ "GET me": { status: 401 } })
  const original = Object.getOwnPropertyDescriptor(navigator, "languages")
  Object.defineProperty(navigator, "languages", { value: ["de-DE", "hu-HU"], configurable: true })
  try {
    render(<App />)
    expect(await screen.findByLabelText("Jelszó")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "English" }))
    expect(await screen.findByLabelText("Password")).toBeInTheDocument()
  } finally {
    Reflect.deleteProperty(navigator, "languages")
    if (original) Object.defineProperty(navigator, "languages", original)
  }
})
