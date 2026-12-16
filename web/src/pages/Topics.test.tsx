import userEvent from "@testing-library/user-event"
import { render, screen, within } from "@testing-library/react"
import { beforeEach, expect, test } from "vitest"

import App from "@/App"
import { at, mockApi } from "@/test-utils"

beforeEach(() => at("/topics"))

const topics = [
  { id: "rust", name: "Rust", category: "Tech", kind: "interest", weight: 3, keywords: ["rust", "cargo"] },
  { id: "db", name: "<b>Databases</b>", category: "Tech", kind: "interest", weight: 2, keywords: ["postgres"] },
  { id: "crypto", name: "Crypto", category: "Finance", kind: "not_interested", weight: 2, keywords: ["bitcoin"] },
]
const history = [
  { at: "2026-11-26T09:12:00", action: "update", topic_id: "rust", undone: false },
  { at: "2026-11-25T18:40:00", action: "remove", topic_id: "javascript", undone: true },
]

test("topics are grouped by category with weight or not-interested, plus keywords", async () => {
  mockApi({ "GET topics": { body: { topics, history } } })
  render(<App />)
  const tech = (await screen.findByText("Tech")).closest("[data-slot=card]") as HTMLElement
  expect(within(tech).getByText("Rust")).toBeInTheDocument()
  expect(within(tech).getByText("Weight 3")).toBeInTheDocument()
  expect(within(tech).getByText("rust, cargo")).toBeInTheDocument()
  expect(within(tech).getByText("<b>Databases</b>")).toBeInTheDocument()
  const finance = screen.getByText("Finance").closest("[data-slot=card]") as HTMLElement
  expect(within(finance).getByText("Not interested")).toBeInTheDocument()
})

test("recent changes are listed, undone ones marked", async () => {
  mockApi({ "GET topics": { body: { topics, history } } })
  render(<App />)
  const changes = (await screen.findByText("Recent changes")).closest("[data-slot=card]") as HTMLElement
  expect(within(changes).getAllByRole("listitem")).toHaveLength(2)
  expect(within(changes).getByText("javascript")).toHaveClass("line-through")
  expect(within(changes).getByText("undone")).toBeInTheDocument()
})

test("learning starts in shadow mode and needs explicit activation", async () => {
  const state = { mode: "shadow", paused: false, rules: {}, history: [], explicit: {}, dismissed: {}, disabled: [] }
  const calls = mockApi({
    "GET topics": { body: { topics, history } },
    "GET learning": { body: state },
    "POST learning": { body: { ...state, mode: "personalized" } },
  })
  render(<App />)
  await userEvent.click(await screen.findByText("Learning from feedback"))
  expect(await screen.findByLabelText("Delivery mode")).toHaveValue("shadow")
  await userEvent.selectOptions(screen.getByLabelText("Delivery mode"), "personalized")
  expect(calls.at(-1)?.body).toMatchObject({ action: "mode", mode: "personalized" })
})

test("the owner can edit a suggestion and judge a blind pair separately", async () => {
  const key = "Publisher · news.example"
  const rule = { percent: 15, agreement: 88, suggest: true, evidence: [] }
  const state = { mode: "shadow", paused: false, rules: { [key]: rule }, history: [], explicit: {}, dismissed: {}, disabled: [] }
  const calls = mockApi({
    "GET topics": { body: { topics, history } },
    "GET learning": { body: state },
    "POST learning": { body: { ...state, explicit: { [key]: 12 } } },
    "GET comparisons": { body: [{ id: "pair", items: [{ title: "First", url: "https://eval.example/a" }, { title: "Second", url: "https://eval.example/b" }] }] },
    "POST comparisons": { status: 204 },
  })
  render(<App />)
  await userEvent.click(await screen.findByText("Learning from feedback"))
  const percent = await screen.findByRole("spinbutton")
  await userEvent.clear(percent)
  await userEvent.type(percent, "12")
  await userEvent.click(screen.getByText("Approve"))
  expect(calls.at(-1)?.body).toMatchObject({ action: "accept", key, percent: 12 })
  expect(await screen.findByText("Approved · +12%")).toBeInTheDocument()
  await userEvent.click(screen.getByText("Compare up to five pairs"))
  await userEvent.click(await screen.findByText("First only"))
  expect(calls.at(-1)).toEqual({ route: "POST comparisons", body: { id: "pair", answer: "0" } })
})
