import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { at, mockApi } from "@/test-utils"

import App from "./App"

const ID = "0e9a3b1c-1111-2222-3333-444455556666"
const config = {
  suites: [
    { id: "ranking", label: "Ranking", live: true },
    { id: "guardrail", label: "Guardrail scores", live: true },
    { id: "offline", label: "Offline evals", live: false },
  ],
  models: ["eu.amazon.nova-2-lite-v1:0", "eu.amazon.nova-micro-v1:0"],
  judges: ["eu.amazon.nova-pro-v1:0", "eu.amazon.nova-2-lite-v1:0"],
}
const run = (extra = {}) => ({
  id: ID, status: "passed", suites: ["ranking"], model: config.models[0], judge: config.judges[0], guardrail: false,
  git_sha: "abc1234def", started: "2026-11-27T10:00:00+00:00", ended: "2026-11-27T10:09:00+00:00", log_url: "https://logs.example/x", ...extra,
})
const history = {
  days: 90,
  evals: [
    { suite: "golden_live", metric: "digest pick precision", at: "2026-11-20T10:00:00+00:00", value: 0.7, passed: false, git_sha: "aaa", model: config.models[0], judge: config.judges[0], source: "ci" },
    { suite: "golden_live", metric: "digest pick precision", at: "2026-11-27T10:00:00+00:00", value: 0.9, passed: true, git_sha: "bbb", model: config.models[1], judge: config.judges[0], source: "qa" },
    { suite: "golden_offline", metric: "golden integrity", at: "2026-11-27T10:00:00+00:00", value: 1, passed: true, git_sha: "bbb", model: null, judge: null, source: "ci" },
  ],
  production: [{ day: "2026-11-27", measure: "Live judge faithfulness", value: 0.8, n: 6 }],
}

describe("QA dashboard", () => {
  it("asks to sign in when the session is missing", async () => {
    at("/")
    const calls = mockApi({ "GET config": { status: 401, body: { error: "sign in" } }, "GET history?days=90": { status: 401 }, "POST login": { status: 204 } })
    render(<App />)
    await userEvent.type(await screen.findByLabelText("Password"), "pw")
    expect(screen.getByText("Quality dashboard. Sign in to see it.")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
    expect(calls.some((c) => c.route === "POST login")).toBe(true)
  })

  it("charts eval metrics per model and production measures", async () => {
    at("/")
    mockApi({ "GET config": { body: config }, "GET history?days=90": { body: history } })
    render(<App />)
    expect(await screen.findByRole("img", { name: "digest pick precision: 2 points" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Live judge faithfulness: 1 points" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "golden integrity: 1 points" })).toBeInTheDocument()
    expect(within(screen.getAllByRole("list", { name: "Models" })[0]).getByText(config.models[1])).toBeInTheDocument()
    const missed = screen.getByLabelText(/digest pick precision: 0.7 missed the bar/)
    await userEvent.hover(missed)
    expect(screen.getByRole("tooltip")).toHaveTextContent("aaa")
  })

  it("offers a retry when the ledger cannot be read", async () => {
    at("/")
    mockApi({
      "GET config": { body: config },
      "GET history?days=90": { status: 502, body: { error: "The quality ledger could not be read: slow" } },
      "GET history?days=90&retry=1": { body: history },
    })
    render(<App />)
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }))
    expect(await screen.findByRole("img", { name: "digest pick precision: 2 points" })).toBeInTheDocument()
  })

  it("says so when the ledger has nothing for the period", async () => {
    at("/")
    mockApi({ "GET config": { body: config }, "GET history?days=90": { body: { days: 90, evals: [], production: [] } } })
    render(<App />)
    expect(await screen.findByText("No quality records in the last 90 days.")).toBeInTheDocument()
  })

  it("starts a run with the chosen evals and models, then opens it", async () => {
    at("/runs")
    const calls = mockApi({
      "GET config": { body: config },
      "GET runs?n=0": { body: { runs: [run({ status: "failed" })] } },
      "POST runs": { status: 201, body: { run: run({ status: "queued", ended: null }) } },
      [`GET runs/${ID}`]: { body: { run: run({ status: "queued", ended: null }), reports: {} } },
    })
    render(<App />)
    expect(await screen.findByText("Failed")).toBeInTheDocument()
    expect(screen.getByText(/abc1234 *$/)).toBeInTheDocument() // the run's commit
    await userEvent.click(screen.getByLabelText("Offline evals"))
    await userEvent.selectOptions(screen.getByLabelText("Model under test"), config.models[1])
    await userEvent.click(screen.getByRole("button", { name: "Start run" }))
    await waitFor(() => expect(calls.find((c) => c.route === "POST runs")?.body).toEqual({
      suites: ["ranking", "offline"], model: config.models[1], judge: config.judges[0], guardrail: false,
    }))
    expect(await screen.findByText("This page refreshes on its own until the run finishes.")).toBeInTheDocument()
  })

  it("will not start a run judged by its own model, and the guardrail suite forces the guardrail on", async () => {
    at("/runs")
    mockApi({ "GET config": { body: config }, "GET runs?n=0": { body: { runs: [] } } })
    render(<App />)
    await userEvent.selectOptions(await screen.findByLabelText("Judge"), config.judges[1])
    expect(screen.getByRole("button", { name: "Start run" })).toBeDisabled()
    await userEvent.click(screen.getByLabelText("Guardrail scores"))
    expect(screen.getByLabelText("Run the agents behind the Bedrock guardrail")).toBeChecked()
  })

  it("shows a run's scores against the bars and its failures", async () => {
    at(`/runs/${ID}`)
    const report = {
      passed: false,
      metrics: [
        { name: "digest pick precision", value: 0.9, op: ">=", bar: 0.8, passed: true },
        { name: "digest non-interest leaks", value: 1, op: "==", bar: 0, passed: false },
      ],
      failures: [{ id: "rank-007", why: "picked a non-interest" }],
    }
    mockApi({ [`GET runs/${ID}`]: { body: { run: run({ status: "failed" }), reports: { live: report } } } })
    render(<App />)
    expect(await screen.findByText("digest non-interest leaks")).toBeInTheDocument()
    expect(screen.getByText(">= 0.8")).toBeInTheDocument()
    expect(screen.getByLabelText("missed")).toBeInTheDocument()
    expect(screen.getByText("rank-007")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /Log/ })).toHaveAttribute("href", "https://logs.example/x")
  })

  it("says when a finished run wrote no results", async () => {
    at(`/runs/${ID}`)
    mockApi({ [`GET runs/${ID}`]: { body: { run: run({ status: "errored" }), reports: {} } } })
    render(<App />)
    expect(await screen.findByText("This run wrote no results. The log says what went wrong.")).toBeInTheDocument()
  })
})
