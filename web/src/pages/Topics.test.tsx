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
