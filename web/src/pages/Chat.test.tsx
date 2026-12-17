import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, expect, test } from "vitest"

import App from "@/App"
import { at, mockApi } from "@/test-utils"

beforeEach(() => at("/chat"))

test("sending shows my message, a thinking state, then the reply", async () => {
  let release!: () => void
  const gate = new Promise<void>((r) => (release = r))
  const calls = mockApi({ "POST chat": async () => (await gate, { body: { reply: "Added <Rust>." } }) })
  render(<App />)
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "  more on rust {Enter}")
  expect(screen.getByText("more on rust")).toBeInTheDocument()
  expect(screen.getByText("Thinking…")).toBeInTheDocument()
  release()
  expect(await screen.findByText("Added <Rust>.")).toBeInTheDocument()
  expect(screen.queryByText("Thinking…")).not.toBeInTheDocument()
  expect(calls).toEqual([{route:"GET me"}, { route: "POST chat", body: { message: "more on rust" } }])
  expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("")
})

test("a failed send shows an error and keeps the draft", async () => {
  mockApi({ "POST chat": { status: 500, body: { error: "Internal error" } } })
  render(<App />)
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "no more crypto{Enter}")
  expect(await screen.findByText("Couldn't send that: Internal error")).toBeInTheDocument()
  expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("no more crypto")
})

test("empty messages are not sent; examples fill the box", async () => {
  const calls = mockApi({})
  render(<App />)
  const box = await screen.findByRole("textbox", { name: "Message" })
  await userEvent.type(box, "   {Enter}")
  expect(screen.getByRole("button", { name: /Send/ })).toBeDisabled()
  expect(calls).toEqual([{route:"GET me"}])
  await userEvent.click(screen.getByRole("button", { name: "No more crypto news" }))
  expect(box).toHaveValue("No more crypto news")
  expect(box).toHaveAttribute("maxLength", "2000")
})

test("the conversation survives switching tabs", async () => {
  mockApi({ "POST chat": { body: { reply: "Sure." } }, "GET topics": { body: { topics: [], history: [] } } })
  render(<App />)
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "hi{Enter}")
  await screen.findByText("Sure.")
  await userEvent.click(screen.getByRole("tab", { name: /Topics/ }))
  await userEvent.click(screen.getByRole("tab", { name: /Chat/ }))
  expect(screen.getByText("Sure.")).toBeInTheDocument()
})

test("preference proposals wait for confirmation", async () => {
  const proposal = { action: "disable", key: "Publisher · news.example", revision: 1 }
  const calls = mockApi({
    "POST chat": { body: { reply: "Review this preference.", proposal } },
    "POST learning": { body: {} },
  })
  render(<App />)
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "Stop learning from this publisher{Enter}")
  const confirm = await screen.findByRole("button", { name: /Confirm disable/ })
  expect(calls).toHaveLength(2)
  await userEvent.click(confirm)
  expect(calls.at(-1)).toEqual({ route: "POST learning", body: proposal })
  expect(await screen.findByText("Preference updated.")).toBeInTheDocument()
})
