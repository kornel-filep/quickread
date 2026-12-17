import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"

import App from "@/App"
import { at, mockApi } from "@/test-utils"

const sig = "a".repeat(32)

test("a signed-in email rating link saves and names the story", async () => {
  const calls = mockApi({ "POST rate": { body: { day: "2026-11-26", item: 2, rating: "up", title: "Story 3" } } })
  at(`/rate/2026-11-26/2/up/${sig}`)
  render(<App />)
  expect(await screen.findByText("Story 3")).toBeInTheDocument()
  expect(screen.getByText(/Saved: useful/)).toBeInTheDocument()
  expect(screen.queryByLabelText("Password")).not.toBeInTheDocument()
  expect(calls.find((c) => c.route === "POST rate")?.body).toEqual({ day: "2026-11-26", item: 2, rating: "up", sig })
  mockApi({ "GET digests/2026-11-26": { status: 401, body: { error: "sign in" } } })
  await userEvent.click(screen.getByRole("button", { name: "Open the digest" }))
  expect(location.pathname).toBe("/digest/2026-11-26")
})

test("an altered link says it is not valid", async () => {
  mockApi({ "POST rate": { status: 403, body: { error: "This rating link is not valid." } } })
  at(`/rate/2026-11-26/2/down/${sig}`)
  render(<App />)
  expect(await screen.findByText("This rating link is not valid.")).toBeInTheDocument()
  expect(screen.getByText("Rating not saved")).toBeInTheDocument()
})

test("a malformed rating path is not a rating page", async () => {
  const calls = mockApi({})
  at("/rate/2026-11-26/2/meh/xyz")
  render(<App />)
  expect(await screen.findByText("Not found.")).toBeInTheDocument()
  expect(calls.some((c) => c.route === "POST rate")).toBe(false)
})

test("anonymous rating links require sign-in before any rating request", async () => {
  const calls = mockApi({ "GET me": { status: 401 } })
  at(`/rate/2026-11-26/2/up/${sig}`)
  render(<App />)
  expect(await screen.findByLabelText("Email")).toBeInTheDocument()
  expect(calls.some((c) => c.route === "POST rate")).toBe(false)
})
