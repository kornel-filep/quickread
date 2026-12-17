import { act, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, expect, test, vi } from "vitest"

import App from "@/App"
import { api, clearView } from "@/api"
import { at, mockApi, reader } from "@/test-utils"

beforeEach(() => {
  at("/")
  clearView()
})
const button = (name: string) => screen.findByRole("button", { name })
const click = async (name: string) => userEvent.click(await button(name))
const fill = async (name: string, value: string) => userEvent.type(await screen.findByLabelText(name), value)

test("only a verified invitation starts calibration, edits are applied after review", async () => {
  const topic = { name: "Science", id: "science", kind: "interest", keywords: ["science", "space"], weight: 2 }
  const draft = {
    presets: { Science: ["space"] },
    existing: [],
    topics: [topic],
    alternatives: [],
    limit: 1,
    count: 1,
    version: "start",
  }
  const card = { url: "https://example.org/a", publisher: "Journal", title: "A new telescope", lang: "en" }
  const steps = [{ phase: "preview", examples: [card] }, { phase: "headlines", card, answered: 0 }, { phase: "review" }]
  const calls = mockApi({
    "GET me": { status: 401 },
    "POST register": { body: {} },
    "POST login": { body: { ...reader, ready: false } },
    "GET calibration": { body: { ...draft, topics: [], phase: "topics" } },
    "POST calibration": () => ({ body: steps.length ? { ...draft, ...steps.shift() } : reader }),
    "GET digests": { body: { days: [], latest: null, preparing: true } },
  })
  render(<App />)
  await click("Use an invite code")
  await fill("Invite code", "ABC123")
  await fill("Email", reader.email)
  expect(screen.getByText(/sending identity/)).toBeInTheDocument()
  await click("Send code")
  await click("Request QuickRead code")
  expect(await screen.findByText(/Check your inbox again/)).toBeInTheDocument()
  expect(calls.filter((c) => c.route === "POST register")).toHaveLength(2)
  await fill("Email verification code", "demo")
  await fill("First name", reader.name)
  await fill("New password", "kiwi orchard and lime")
  expect(calls.at(-1)).toEqual({ route: "POST register", body: { ui: "en", email: reader.email, code: "ABC123" } })
  await click("Create account")
  expect(await screen.findByText("Hello, Riley!")).toHaveFocus()
  expect(await button("See recent coverage")).toBeDisabled()
  await click("Science")
  expect(await button("Science")).toHaveAttribute("aria-pressed", "true")
  await click("See recent coverage")
  await click("Try 1 headline")
  expect(await screen.findByRole("heading", { name: card.title })).toBeInTheDocument()
  await click("Less like this")
  await userEvent.selectOptions(await screen.findByLabelText("Science"), "3")
  expect(screen.getByLabelText("Daily email")).toBeChecked()
  expect(screen.getByLabelText("English podcast")).not.toBeChecked()
  expect(screen.getByLabelText("Improve QuickRead")).not.toBeChecked()
  await userEvent.click(screen.getByLabelText("Daily email"))
  await click("Prepare my first digest")
  expect(await screen.findByText("Preparing your digest")).toBeInTheDocument()
  expect(calls.filter((c) => c.route === "POST calibration").map((c) => c.body)).toEqual([
    { action: "preview", topics: [{ name: "Science", kind: "interest" }], sources: "en", language: "en", version: "start" },
    { action: "begin", version: "start" },
    { action: "react", version: "start", vote: "less" },
    { action: "confirm", version: "start", weights: { science: 3 }, mail: false, podcast: false, consent: false },
  ])
})

test("resumes a sparse preview and skips the exercise without adding topics", async () => {
  const draft = {
    existing: [],
    presets: {},
    phase: "preview",
    version: "v1",
    count: 0,
    alternatives: [{ name: "Food", count: 3 }],
  }
  const calls = mockApi({
    "GET me": { body: { ...reader, ready: false } },
    "GET calibration": { body: draft },
    "POST calibration": {
      body: { ...draft, phase: "review", topics: [{ id: "art", name: "Art", kind: "interest", keywords: ["art"], weight: 2 }] },
    },
  })
  render(<App />)
  expect(await screen.findByText("No matches yet")).toHaveFocus()
  expect(screen.getByText(/Food/)).toBeInTheDocument()
  await click("Review my choices")
  expect(await screen.findByText("Your daily digest")).toBeInTheDocument()
  expect(calls.at(-1)?.body).toEqual({ action: "review", version: "v1" })
  expect(screen.queryByText(/Food/)).toBeNull()
})

test("saves independent preferences, replaces language and clears private pages across tabs", async () => {
  at("/settings")
  const calls = mockApi({ "POST settings": { body: { ...reader, ui: "hu", podcast: true } } })
  render(<App />)
  await userEvent.selectOptions(await screen.findByLabelText(/Interface language/), "hu")
  await userEvent.click(screen.getByLabelText("English podcast"))
  await click("Save settings")
  expect(await screen.findByText("Beállítások mentve.")).toBeInTheDocument()
  expect(calls.at(-1)?.body).toEqual({
    ui: "hu",
    podcast: true,
  })
  expect(screen.getByText(reader.email)).toBeInTheDocument()
  act(() => {
    window.dispatchEvent(new StorageEvent("storage", { key: "session-change" }))
  })
  expect(screen.queryByText(reader.email)).toBeNull()
  expect(await screen.findByLabelText("Password")).toBeInTheDocument()
})

test("ordinary readers cannot open admin data", async () => {
  at("/admin")
  const calls = mockApi({})
  render(<App />)
  expect(await screen.findByText("Not found.")).toBeInTheDocument()
  expect(calls.map((c) => c.route)).toEqual(["GET me"])
})

test("admin can copy a generated code once and cannot suspend the owner", async () => {
  at("/admin")
  const info = {
    open: true,
    invites: [],
    accounts: [{ id: "one", ...reader, admin: true }],
    usage: { published: 5, failed: 1, sent: 4, cost: 0.11, chat: 0 },
  }
  const calls = mockApi({
    "GET me": { body: { ...reader, admin: true } },
    "GET admin": { body: info },
    "POST admin": { body: { code: "only-once" } },
  })
  render(<App />)
  await click("New code")
  expect(await screen.findByText("only-once")).toBeInTheDocument()
  expect(screen.queryByText("Suspend")).toBeNull()
  await click("Close")
  expect(screen.queryByText("only-once")).toBeNull()
  expect(calls.find((c) => c.route === "POST admin")?.body).toEqual({ action: "invite" })
})

test("unsubscribe requires a confirmation for the signed-in reader", async () => {
  const sig = "a".repeat(32)
  at("/unsubscribe/" + sig)
  const calls = mockApi({ "POST unsubscribe": { body: { ...reader, mail: false } } })
  render(<App />)
  expect(await screen.findByText("Stop daily email?")).toBeInTheDocument()
  expect(calls.length).toBe(1)
  await click("Unsubscribe")
  expect(await screen.findByText("Daily email turned off")).toBeInTheDocument()
  expect(calls.at(-1)?.body).toEqual({ sig })
})

test("a stale request cannot restore the previous session or its data", async () => {
  let resolveOld!: (value: Response) => void
  const old = new Promise<Response>((resolve) => {
    resolveOld = resolve
  })
  const fetch = vi
    .fn()
    .mockReturnValueOnce(old)
    .mockResolvedValueOnce(Response.json(reader, { headers: { "X-QuickRead-Session": "new" } }))
    .mockResolvedValueOnce(Response.json({}))
  vi.stubGlobal("fetch", fetch)
  const pending = api("me")
  clearView()
  await api("login", {})
  resolveOld(Response.json({ email: "old@example.com" }, { headers: { "X-QuickRead-Session": "old" } }))
  await expect(pending).rejects.toThrow()
  await api("settings", {})
  expect(fetch.mock.calls.at(-1)![1]).toMatchObject({ cache: "no-store", headers: { "X-QuickRead-Session": "new" } })
})

test("interrupted recovery restarts with a remaining code and requires a new authenticator", async () => {
  const calls = mockApi({
    "GET me": { status: 401 },
    "POST mfa": (init) =>
      JSON.parse(String(init?.body)).otp === "888888"
        ? { body: { ...reader, mfa: true, codes: ["save-this-code"] } }
        : { status: 401 },
    "POST login": (init) => {
      const data = JSON.parse(String(init?.body))
      return {
        body: data.recovery ? { step: "enroll", flow: "new", secret: "NEWTOTP", email: reader.email } : { step: "recovery" },
      }
    },
  })
  render(<App />)
  await fill("Email", reader.email)
  await fill("Password", "sample")
  await click("Sign in")
  await fill("Recovery code", "remaining")
  await click("Verify")
  expect(await screen.findByText("NEWTOTP")).toBeInTheDocument()
  expect(calls.map((c) => c.route)).toEqual(["GET me", "POST login", "POST login"])
  expect(await screen.findByTitle("Authenticator QR code")).toBeInTheDocument()
  await fill("Authenticator code", "123456")
  await click("Verify")
  expect(await screen.findByRole("alert")).toHaveTextContent("try again")
  await userEvent.clear(screen.getByLabelText("Authenticator code"))
  await fill("Authenticator code", "888888")
  await click("Verify")
  expect(await screen.findByText("save-this-code")).toBeInTheDocument()
  expect(screen.queryByRole("alert")).not.toBeInTheDocument()
})

test("replacing a sign-in token clears other tabs without sharing the token", async () => {
  localStorage.removeItem("session-change")
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(Response.json(reader, { headers: { "X-QuickRead-Session": "active" } }))
      .mockResolvedValueOnce(Response.json(reader, { headers: { "X-QuickRead-Session": "updated" } }))
  )
  await api("me")
  expect(localStorage.getItem("session-change")).toBeNull()
  await api("security", {})
  expect(localStorage.getItem("session-change")).toBeTruthy()
  expect(localStorage.getItem("session-change")).not.toContain("updated")
})

test("repeat calibration keeps existing interests and exclusions until changed in chat", async () => {
  at("/calibrate")
  const existing = [
    { name: "Science", kind: "interest" },
    { name: "Gossip", kind: "not_interested" },
  ]
  mockApi({ "GET calibration": { body: { phase: "topics", existing, presets: { Science: ["space"], Travel: ["rail"] } } } })
  render(<App />)
  expect(await button("Science")).toBeDisabled()
  expect(await button("Exclude Gossip")).toBeDisabled()
  await click("Travel")
  expect(await button("Travel")).toHaveAttribute("aria-pressed", "true")
})

test("shows codes after a verified login resumes interrupted enrollment", async () => {
  mockApi({
    "GET me": { status: 401 },
    "POST login": (init) => ({
      body: JSON.parse(String(init?.body)).otp ? { ...reader, mfa: true, codes: ["saved-after-retry"] } : { step: "mfa" },
    }),
  })
  render(<App />)
  await fill("Email", reader.email)
  await fill("Password", "sample")
  await click("Sign in")
  await fill("Authenticator code", "123456")
  await click("Verify")
  expect(await screen.findByText("saved-after-retry")).toBeInTheDocument()
  expect(await button("I saved my codes")).toBeEnabled()
})

test("changing an address keeps the old account until the separate QuickRead code is verified", async () => {
  at("/settings")
  const calls = mockApi({
    "POST security": (init) => ({
      body: JSON.parse(String(init?.body)).proof ? { ...reader, email: "new@example.com" } : { step: "verify" },
    }),
  })
  render(<App />)
  await click("Change email")
  expect(screen.getByText(/sending identity/)).toBeInTheDocument()
  await fill("New email", "new@example.com")
  await fill("Password", "old-password")
  await click("Send code")
  await fill("Email verification code", "invalid")
  await click("Request QuickRead code")
  expect(await screen.findByText(/Check your inbox again/)).toBeInTheDocument()
  expect(calls.at(-1)?.body).toEqual({ action: "email", email: "new@example.com", password: "old-password" })
  await userEvent.clear(await screen.findByLabelText("Email verification code"))
  await fill("Email verification code", "confirmed")
  await click("Change email")
  expect(await screen.findByText("new@example.com")).toBeInTheDocument()
})
