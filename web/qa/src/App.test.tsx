import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { at, mockApi } from "@/test-utils"

import App from "./App"
import { fold, lineDiff } from "./Run"
import Trend, { domain, togglePick } from "./Trend"

const ID = "0e9a3b1c-1111-2222-3333-444455556666"
const config = {
  suites: [
    { id: "ranking", label: "Ranking", live: true },
    { id: "guardrail", label: "Guardrail scores", live: true },
    { id: "offline", label: "Offline evals", live: false },
  ],
  models: ["eu.amazon.nova-2-lite-v1:0", "eu.amazon.nova-micro-v1:0"],
  judges: ["eu.amazon.nova-pro-v1:0", "eu.amazon.nova-2-lite-v1:0"],
  prompts: { digest: "You write QuickRead.\n- Pick 8-12 items.\n- Read at most 10.", podcast: "You write the podcast.", topics: "You manage topics." },
  signals: { // specs/024-agentcore-optimization
    digest: [
      { id: "Builtin.Faithfulness", label: "AgentCore faithfulness", owner: "agentcore" },
      { id: "Builtin.GoalSuccessRate", label: "AgentCore goal success", owner: "agentcore" },
      { id: "quickread", label: "QuickRead judge rubric", owner: "quickread" },
    ],
    podcast: [{ id: "Builtin.Faithfulness", label: "AgentCore faithfulness", owner: "agentcore" }],
    topics: [{ id: "Builtin.GoalSuccessRate", label: "AgentCore goal success", owner: "agentcore" }],
  },
  agent_sections: { digest: ["ranking", "summaries"], podcast: ["podcasts"], topics: ["chats"] },
}
const run = (extra = {}) => ({
  id: ID, status: "passed", suites: ["ranking"], model: config.models[0], judge: config.judges[0], guardrail: false, prompt_cache: true,
  agentcore: false, recommend: false, git_sha: "abc1234def", label: null, edited_prompts: [], started: "2026-11-27T10:00:00+00:00", ended: "2026-11-27T10:09:00+00:00", log_url: "https://logs.example/x", ...extra,
})
// History requests are computed from the clock: tests pin it to 30 Nov 2026 12:00 UTC (13:00 in Budapest, vite.config.ts)
const NOW = Date.parse("2026-11-30T12:00:00Z")
const pinClock = () => vi.useFakeTimers({ toFake: ["Date"], now: NOW })
const range = (from: string, to: string) => `GET history?from=${from}&to=${to}`
const LAST30 = range("2026-10-31T12:00:00.000Z", "2026-11-30T12:00:00.000Z")
const history = {
  from: "2026-10-31T12:00:00+00:00",
  to: "2026-11-30T12:00:00+00:00",
  evals: [
    { suite: "golden_live", metric: "digest pick precision", at: "2026-11-20T10:00:00+00:00", value: 0.7, passed: false, git_sha: "aaa", model: config.models[0], judge: config.judges[0], source: "ci", op: null, bar: null },
    { suite: "golden_live", metric: "digest pick precision", at: "2026-11-27T10:00:00+00:00", value: 0.9, passed: true, git_sha: "bbb", model: config.models[1], judge: config.judges[0], source: "qa", op: ">=", bar: 0.8 },
    { suite: "golden_offline", metric: "golden integrity", at: "2026-11-27T10:00:00+00:00", value: 1, passed: true, git_sha: "bbb", model: null, judge: null, source: "ci", op: "==", bar: 1 },
  ],
  production: [{ day: "2026-11-27", measure: "Live judge faithfulness", value: 0.8, n: 6, op: ">=", bar: 0.8 }],
}

describe("QA dashboard", () => {
  afterEach(() => vi.useRealTimers())

  it("asks to sign in when the session is missing", async () => {
    at("/")
    pinClock()
    const calls = mockApi({ "GET config": { status: 401, body: { error: "sign in" } }, [LAST30]: { status: 401 }, "POST login": { status: 204 } })
    render(<App />)
    await userEvent.type(await screen.findByLabelText("Password"), "pw")
    expect(screen.getByText("Quality dashboard. Sign in to see it.")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
    expect(calls.some((c) => c.route === "POST login")).toBe(true)
  })

  it("charts eval metrics per model and production measures", async () => {
    at("/")
    pinClock()
    mockApi({ "GET config": { body: config }, [LAST30]: { body: history } })
    render(<App />)
    expect(await screen.findByRole("img", { name: "digest pick precision: 2 points" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Live judge faithfulness: 1 points" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "golden integrity: 1 points" })).toBeInTheDocument()
    expect(within(screen.getByRole("group", { name: "Models" })).getByRole("button", { name: config.models[1] })).toHaveAttribute("aria-pressed", "true")
    const missed = screen.getByLabelText(/digest pick precision: 0.7 missed the bar/)
    await userEvent.hover(missed)
    expect(screen.getByRole("tooltip")).toHaveTextContent("aaa")
    expect(screen.getByRole("tooltip")).toHaveTextContent("Main (evals after each deploy)")
    expect(screen.getByRole("tooltip")).toHaveTextContent("20 Nov 2026, 11:00") // 10:00 UTC in Budapest
    expect(screen.getAllByRole("cell", { name: "20 Nov 2026, 11:00" })).toHaveLength(1)
  })

  it("fits the y-axis to the points and the bar, says when it is zoomed, and spaces runs evenly", async () => {
    at("/")
    pinClock()
    mockApi({ "GET config": { body: config }, [LAST30]: { body: history } })
    render(<App />)
    const chart = (await screen.findByRole("img", { name: "digest pick precision: 2 points" })).closest("figure")!
    expect(chart).toHaveTextContent("zoomed 0.7–0.9") // values 0.7, 0.9 and the latest bar 0.8, not 0..1
    expect(chart).toHaveTextContent("bar ≥ 0.8") // the older record has no bar: the latest one is used
    expect(chart).toHaveTextContent("2 runs")
    const golden = screen.getByRole("img", { name: "golden integrity: 1 points" }).closest("figure")!
    expect(golden).not.toHaveTextContent("zoomed") // every value 1: the axis starts at zero
    expect(screen.getAllByRole("cell", { name: "≥ 0.8" })).toHaveLength(1)
  })

  it("domain: rounded steps, 0..1 clamp, equal values from zero, counts unclamped", () => {
    expect(domain([0.68, 1, 0.95])).toMatchObject({ lo: 0.6, hi: 1, ticks: [0.6, 0.8, 1], zoomed: true })
    expect(domain([0.84, 0.96, 0.8])).toMatchObject({ lo: 0.8, hi: 1, zoomed: true })
    expect(domain([1, 1])).toMatchObject({ lo: 0, hi: 1, zoomed: false })
    expect(domain([0, 0])).toMatchObject({ lo: 0, hi: 1, zoomed: false })
    expect(domain([0, 0.3])).toMatchObject({ lo: 0, zoomed: false })
    expect(domain([5, 10])).toMatchObject({ lo: 4, hi: 10, ticks: [4, 6, 8, 10], zoomed: true })
    expect(domain([0.99, 1.5]).hi).toBeGreaterThan(1) // not all in 0..1: no clamp
  })

  it("abbreviates large y-axis values so they fit the gutter (docs/bugs/qa-history-axis-labels-clipped)", () => {
    const point = (t: number, y: number) => ({ t, y, series: "m", source: "qa" as const, note: `${y}` })
    render(<Trend title="eval tokens in (info)" colors={{ m: "red" }} points={[point(1, 0), point(2, 579387)]} byRun />)
    const labels = [...document.querySelectorAll("svg text")].map((t) => t.textContent)
    expect(labels).toEqual(expect.arrayContaining(["0", "200K", "400K", "600K"]))
  })

  it("togglePick: three colours at most, a fourth replaces the earliest, survivors keep their slot", () => {
    let picks = ["a", "b", "c"].map((model, slot) => ({ model, slot }))
    picks = togglePick(picks, "b") // off: frees slot 1
    expect(picks).toEqual([{ model: "a", slot: 0 }, { model: "c", slot: 2 }])
    picks = togglePick(picks, "d") // takes the free slot
    expect(picks).toEqual([{ model: "a", slot: 0 }, { model: "c", slot: 2 }, { model: "d", slot: 1 }])
    picks = togglePick(picks, "e") // full: replaces "a", the earliest, in its slot
    expect(picks).toEqual([{ model: "c", slot: 2 }, { model: "d", slot: 1 }, { model: "e", slot: 0 }])
  })

  it("names each point's source and filters by it", async () => {
    at("/")
    pinClock()
    const odd = { ...history.evals[2], metric: "backfilled", source: "backfill" }
    mockApi({ "GET config": { body: config }, [LAST30]: { body: { ...history, evals: [...history.evals, odd] } } })
    render(<App />)
    const sources = await screen.findByRole("group", { name: "Sources" })
    expect(within(sources).getByRole("button", { name: /Other source/ })).toHaveAttribute("aria-pressed", "true") // unknown: still shown
    await userEvent.hover(screen.getByLabelText(/digest pick precision: 0.9 passed/))
    expect(screen.getByRole("tooltip")).toHaveTextContent("Manual (QA run tool)")
    await userEvent.click(within(sources).getByRole("button", { name: /Manual/ }))
    expect(within(sources).getByRole("button", { name: /Manual/ })).toHaveAttribute("aria-pressed", "false")
    expect(screen.getByRole("img", { name: "digest pick precision: 1 points" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "digest pick precision: 1 points" }).closest("figure")).toHaveTextContent("bar ≥ 0.8") // kept
    await userEvent.click(within(sources).getByRole("button", { name: /Main/ }))
    expect(screen.queryByRole("img", { name: /digest pick precision/ })).not.toBeInTheDocument()
    expect(screen.queryByRole("img", { name: /golden integrity/ })).not.toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Live judge faithfulness: 1 points" }).closest("figure")).toHaveTextContent("bar ≥ 0.8")
    await userEvent.click(within(sources).getByRole("button", { name: /Production/ }))
    await userEvent.click(within(sources).getByRole("button", { name: /Other source/ }))
    expect(screen.getByText(/Every source with records is turned off/)).toBeInTheDocument()
  })

  it("defaults to the last 30 days and switches presets in one click", async () => {
    at("/")
    pinClock()
    const calls = mockApi({
      "GET config": { body: config },
      [LAST30]: { body: history },
      [range("2026-11-30T11:00:00.000Z", "2026-11-30T12:00:00.000Z")]: { body: { ...history, evals: [], production: [] } },
    })
    render(<App />)
    expect(await screen.findByRole("img", { name: "digest pick precision: 2 points" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Last 30 days" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByLabelText("Shown period")).toHaveTextContent("31 Oct 2026, 13:00 – 30 Nov 2026, 13:00Europe/Budapest, CET")
    await userEvent.click(screen.getByRole("button", { name: "Last hour" }))
    expect(await screen.findByText("No quality records from 30 Nov 2026, 12:00 – 30 Nov 2026, 13:00.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Last hour" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByRole("button", { name: "Last 30 days" })).toHaveAttribute("aria-pressed", "false")
    expect(calls.filter((c) => c.route.startsWith("GET history"))).toHaveLength(2)
  })

  it("applies a custom range in local time and refuses a reversed one", async () => {
    at("/")
    pinClock()
    const custom = range("2026-11-27T08:00:00.000Z", "2026-11-27T11:00:00.000Z") // 09:00-12:00 in Budapest
    const calls = mockApi({ "GET config": { body: config }, [LAST30]: { body: history }, [custom]: { body: history } })
    render(<App />)
    await userEvent.click(await screen.findByRole("button", { name: "Custom" }))
    const [from, to] = [screen.getByLabelText("From"), screen.getByLabelText("To")]
    expect(from).toHaveValue("2026-10-31T13:00") // pre-filled with the period shown
    expect(to).toHaveValue("2026-11-30T13:00")
    fireEvent.change(from, { target: { value: "2026-11-27T12:00" } })
    fireEvent.change(to, { target: { value: "2026-11-27T09:00" } })
    await userEvent.click(screen.getByRole("button", { name: "Apply" }))
    expect(screen.getByRole("alert")).toHaveTextContent("The start must be before the end.")
    expect(calls.filter((c) => c.route.startsWith("GET history"))).toHaveLength(1)
    fireEvent.change(from, { target: { value: "2026-11-27T09:00" } })
    fireEvent.change(to, { target: { value: "2026-11-27T12:00" } })
    await userEvent.click(screen.getByRole("button", { name: "Apply" }))
    await waitFor(() => expect(calls.some((c) => c.route === custom)).toBe(true))
    expect(screen.getByRole("button", { name: "Custom" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByLabelText("Shown period")).toHaveTextContent("27 Nov 2026, 09:00 – 27 Nov 2026, 12:00")
    expect(screen.queryByLabelText("From")).not.toBeInTheDocument()
  })

  it("offers a retry when the ledger cannot be read", async () => {
    at("/")
    pinClock()
    mockApi({
      "GET config": { body: config },
      [LAST30]: { status: 502, body: { error: "The quality ledger could not be read: slow" } },
      [`${LAST30}&retry=1`]: { body: history },
    })
    render(<App />)
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }))
    expect(await screen.findByRole("img", { name: "digest pick precision: 2 points" })).toBeInTheDocument()
  })

  it("says so when the ledger has nothing for the period", async () => {
    at("/")
    pinClock()
    mockApi({ "GET config": { body: config }, [LAST30]: { body: { ...history, evals: [], production: [] } } })
    render(<App />)
    expect(await screen.findByText("No quality records from 31 Oct 2026, 13:00 – 30 Nov 2026, 13:00.")).toBeInTheDocument()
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
      suites: ["ranking", "offline"], model: config.models[1], judge: config.judges[0], guardrail: false, prompt_cache: true,
      agentcore: false,
    }))
    expect(await screen.findByText("This page refreshes on its own until the run finishes.")).toBeInTheDocument()
  })

  it("starts a run with an edited prompt and a label; only edited prompts are sent", async () => {
    at("/runs")
    const calls = mockApi({
      "GET config": { body: config },
      "GET runs?n=0": { body: { runs: [run({ label: "weak digest", edited_prompts: ["digest"] })] } },
      "POST runs": { status: 201, body: { run: run({ status: "queued", ended: null }) } },
      [`GET runs/${ID}`]: { body: { run: run({ status: "queued", ended: null }), reports: {} } },
    })
    render(<App />)
    expect(await screen.findByText("weak digest")).toBeInTheDocument() // the list names the variant
    expect(screen.getByText("edited: digest")).toBeInTheDocument()
    const podcast = screen.getByLabelText("Podcast agent prompt")
    await userEvent.type(podcast, " Extra.")
    await userEvent.click(screen.getAllByRole("button", { name: "Reset to production" })[1])
    expect(podcast).toHaveValue(config.prompts.podcast)
    const digest = screen.getByLabelText("Digest agent prompt")
    await userEvent.clear(digest)
    await userEvent.type(digest, "Pick one story.")
    await userEvent.type(screen.getByLabelText("Label (optional)"), " one story ")
    await userEvent.click(screen.getByRole("button", { name: "Start run" }))
    await waitFor(() => expect(calls.find((c) => c.route === "POST runs")?.body).toEqual({
      suites: ["ranking"], model: config.models[0], judge: config.judges[0], guardrail: false, prompt_cache: true,
      agentcore: false, label: "one story", prompts: { digest: "Pick one story." },
    }))
  })

  it("starts a run without prompt caching, and the list says which runs cached", async () => {
    at("/runs")
    const runs = [run({ id: ID, prompt_cache: false, label: "uncached" }), run({ id: ID.replace("0e9a", "1e9a"), prompt_cache: null, label: "old" })]
    const calls = mockApi({
      "GET config": { body: config },
      "GET runs?n=0": { body: { runs } },
      "POST runs": { status: 201, body: { run: run({ status: "queued", ended: null, prompt_cache: false }) } },
      [`GET runs/${ID}`]: { body: { run: run({ status: "queued", ended: null, prompt_cache: false }), reports: {} } },
    })
    render(<App />)
    expect((await screen.findByText("uncached")).closest("a")).toHaveTextContent("caching off")
    expect(screen.getByText("old").closest("a")).not.toHaveTextContent("caching") // started before specs/022: not recorded
    const toggle = screen.getByLabelText(/^Prompt caching/)
    expect(toggle).toBeChecked() // on by default
    await userEvent.click(toggle)
    await userEvent.click(screen.getByRole("button", { name: "Start run" }))
    await waitFor(() => expect(calls.find((c) => c.route === "POST runs")?.body).toMatchObject({ prompt_cache: false }))
    expect((await screen.findByText("Prompt caching", { selector: "dt" })).nextElementSibling).toHaveTextContent("off") // run page
  })

  it("starts a run with AgentCore Evaluations, and the list says which runs had it", async () => {  // specs/023
    at("/runs")
    const runs = [run({ id: ID, agentcore: true, label: "graded twice" }), run({ id: ID.replace("0e9a", "1e9a"), agentcore: null, label: "old" })]
    const calls = mockApi({
      "GET config": { body: config },
      "GET runs?n=0": { body: { runs } },
      "POST runs": { status: 201, body: { run: run({ status: "queued", ended: null, agentcore: true }) } },
      [`GET runs/${ID}`]: { body: { run: run({ status: "queued", ended: null, agentcore: true }), reports: {} } },
    })
    render(<App />)
    expect((await screen.findByText("graded twice")).closest("a")).toHaveTextContent("AgentCore on")
    expect(screen.getByText("old").closest("a")).not.toHaveTextContent("AgentCore") // started before specs/023: not recorded
    const toggle = screen.getByLabelText(/^AgentCore Evaluations/)
    expect(toggle).not.toBeChecked() // off by default
    await userEvent.click(toggle)
    await userEvent.click(screen.getByRole("button", { name: "Start run" }))
    await waitFor(() => expect(calls.find((c) => c.route === "POST runs")?.body).toMatchObject({ agentcore: true }))
    expect((await screen.findByText("AgentCore Evaluations", { selector: "dt" })).nextElementSibling).toHaveTextContent("on")
  })

  it("starts a run that asks AgentCore for a prompt, and the list says which runs asked", async () => {  // specs/024
    at("/runs")
    const asked = { agent: "digest", signal: "quickread" }
    const runs = [run({ id: ID, recommend: asked, label: "tuned" }), run({ id: ID.replace("0e9a", "1e9a"), recommend: null, label: "old" })]
    const calls = mockApi({
      "GET config": { body: config },
      "GET runs?n=0": { body: { runs } },
      "POST runs": { status: 201, body: { run: run({ status: "queued", ended: null, recommend: asked }) } },
      [`GET runs/${ID}`]: { body: { run: run({ status: "queued", ended: null, recommend: asked }), reports: {} } },
    })
    render(<App />)
    expect((await screen.findByText("tuned")).closest("a")).toHaveTextContent("recommends digest prompt")
    expect(screen.getByText("old").closest("a")).not.toHaveTextContent("recommends") // started before specs/024: not recorded
    expect(screen.queryByLabelText("Signal")).not.toBeInTheDocument() // none by default
    await userEvent.selectOptions(screen.getByLabelText("Recommend a prompt"), "digest")
    expect(screen.getByLabelText("Signal")).toHaveValue("Builtin.Faithfulness") // the agent's first signal
    expect(screen.getByText(/it needs Ranking or summaries in the evals/)).toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText("Signal"), "quickread")
    await userEvent.click(screen.getByRole("button", { name: "Start run" }))
    await waitFor(() => expect(calls.find((c) => c.route === "POST runs")?.body).toMatchObject({ recommend: asked }))
    expect((await screen.findByText("Prompt recommendation", { selector: "dt" })).nextElementSibling).toHaveTextContent("Digest agent, quickread")
  })

  it("lets a model judge itself, and the guardrail suite forces the guardrail on", async () => {
    at("/runs")
    mockApi({ "GET config": { body: config }, "GET runs?n=0": { body: { runs: [] } } })
    render(<App />)
    await userEvent.selectOptions(await screen.findByLabelText("Judge"), config.judges[1])
    expect(screen.getByRole("button", { name: "Start run" })).toBeEnabled()
    expect(screen.queryByText(/must be a different model/)).not.toBeInTheDocument()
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
    expect(screen.queryByText("AgentCore vs QuickRead")).not.toBeInTheDocument() // no agentcore block
  })

  it("shows where AgentCore and QuickRead agree, the disagreeing cases, both graders' cost and what was not scored", async () => {
    at(`/runs/${ID}`)
    const pair = { name: "summary faithfulness", homemade: "summary faithfulness (judge)", label: "faithfulness", both_pass: 26, both_fail: 1,
      only_agentcore_fails: 2, only_quickread_fails: 1, agreement: 0.9,
      disagreements: [{ id: "sum-014", quickread: false, agentcore: true, explanation: "Every claim is in the source." }] }
    const empty = { ...pair, name: "topic chat outcome", homemade: "topic chats exact", label: "goal success", both_pass: 0, both_fail: 0,
      only_agentcore_fails: 0, only_quickread_fails: 0, agreement: null, disagreements: [] }
    const agentcore = {
      pass_rule: "value >= 1.0", judge_model: "eu.amazon.nova-pro-v1:0", pairs: [pair, empty],
      results: [{ value: 1, error: null }, { value: null, error: "held back by the guardrail" }, { value: null, error: "held back by the guardrail" }],
      usage: { tokens_in: 512340, tokens_out: 61210, cost_usd: 1.9637, seconds: 241.6, judge_seconds: 38.2, judge_cost_usd: 0.4102 },
    }
    const live = { passed: true, metrics: [], failures: [], agentcore }
    mockApi({ [`GET runs/${ID}`]: { body: { run: run({ agentcore: true }), reports: { live } } } })
    render(<App />)
    const card = (await screen.findByText("AgentCore vs QuickRead")).closest("div[data-slot=card]") as HTMLElement
    expect(within(card).getByText(/passes a case at value >= 1.0/)).toBeInTheDocument()
    const row = within(card).getByRole("cell", { name: "summary faithfulness (judge)" }).closest("tr")!
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["summary faithfulness (judge)", "faithfulness", "26", "1", "2", "1", "90%"])
    expect(within(card).getByRole("cell", { name: "topic chats exact" }).closest("tr")).toHaveTextContent("n/a") // nothing to compare
    expect(within(card).getByText("summary faithfulness: 1 disagreeing cases").closest("details")).toHaveTextContent(
      "sum-014 QuickRead fail, AgentCore pass: Every claim is in the source.",
    )
    expect(within(card).queryByText(/topic chat outcome: /)).not.toBeInTheDocument()
    expect(card).toHaveTextContent("AgentCore: 512,340 tokens in, 61,210 out, about $1.96, 241.6 s. QuickRead's judge: about $0.41, 38.2 s.")
    expect(card).toHaveTextContent("runs on eu.amazon.nova-pro-v1:0")
    expect(within(card).getByText("2 of 3 AgentCore results not scored").closest("details")).toHaveTextContent("2 held back by the guardrail")
  })

  it("shows AgentCore's recommended prompt against the run's and verifies it in one click", async () => {  // specs/024
    at(`/runs/${ID}`)
    const NEXT = "1e9a3b1c-1111-2222-3333-444455556666"
    const better = config.prompts.digest.replace("Read at most 10.", "Read at most 6.")
    const recommendation = {
      agent: "digest", signal: "Builtin.Faithfulness", label: "AgentCore faithfulness", owner: "agentcore", sessions: 31, status: "COMPLETED",
      prompt: config.prompts.digest, recommended: better, explanation: "Fewer reads keep summaries grounded.", seconds: 412.3, error: null,
      held_back: 1,
    }
    const live = { passed: true, metrics: [], failures: [], prompts: { ...config.prompts, topics: "Be terse." }, edited_prompts: ["topics"], recommendation }
    const source = run({ suites: ["ranking", "offline"], edited_prompts: ["topics"], recommend: { agent: "digest", signal: "Builtin.Faithfulness" } })
    let posts = 0
    const calls = mockApi({
      [`GET runs/${ID}`]: { body: { run: source, reports: { live } } },
      "POST runs": () => (++posts === 1
        ? { status: 409, body: { error: "A run is already queued or running." } }
        : { status: 201, body: { run: run({ id: NEXT, status: "queued", ended: null }) } }),
      [`GET runs/${NEXT}`]: { body: { run: run({ id: NEXT, status: "queued", ended: null, label: "verifying" }), reports: {} } },
    })
    render(<App />)
    const card = (await screen.findByText("AgentCore recommendation")).closest("div[data-slot=card]") as HTMLElement
    expect(card).toHaveTextContent("aimed at AgentCore faithfulness (AWS's evaluator), learned from 31 conversations of this run in 412.3 s")
    expect(card).toHaveTextContent("Fewer reads keep summaries grounded.")
    expect(card).toHaveTextContent("AWS never saw this prompt's rule about untrusted text") // specs/024 research R12
    expect(card).toHaveTextContent("removed: - Read at most 10.")
    expect(card).toHaveTextContent("added: - Read at most 6.")
    const full = within(card).getByText("Recommended prompt").closest("details") as HTMLElement // the whole prompt, folded away
    expect(full.querySelector("pre")?.textContent).toBe(better)
    expect(card).toHaveTextContent("Recommendations are free; AWS bills the evaluations they run")
    expect(screen.getByText("Prompt recommendation", { selector: "dt" }).nextElementSibling).toHaveTextContent("Digest agent, AgentCore faithfulness")
    const button = within(card).getByRole("button", { name: "Run the evals with this prompt" })
    await userEvent.click(button)
    expect(await within(card).findByText("A run is already queued or running.")).toBeInTheDocument() // shown in place
    await userEvent.click(button)
    expect(await screen.findByText("verifying")).toBeInTheDocument() // the new run opens
    expect(location.pathname).toBe(`/runs/${NEXT}`)
    expect(calls.filter((c) => c.route === "POST runs").at(-1)?.body).toEqual({
      suites: ["ranking", "offline"], model: config.models[0], judge: config.judges[0], guardrail: false, prompt_cache: true, agentcore: true,
      prompts: { topics: "Be terse.", digest: better }, label: "Digest prompt from AgentCore (AgentCore faithfulness), run 0e9a3b1c",
    })
  })

  it("says why there is no recommendation, or that AgentCore changed nothing, and offers no run then", async () => {  // specs/024
    at(`/runs/${ID}`)
    const none = {
      agent: "digest", signal: "quickread", label: "QuickRead judge rubric", owner: "quickread", sessions: 0, status: "NOT_STARTED",
      prompt: config.prompts.digest, recommended: null, explanation: "", seconds: 0, error: "not available (AGENTCORE_EVALUATOR_ARN unset)",
    }
    const live = (recommendation: object) => ({ passed: true, metrics: [], failures: [], prompts: config.prompts, edited_prompts: [], recommendation })
    mockApi({ [`GET runs/${ID}`]: { body: { run: run({ recommend: { agent: "digest", signal: "quickread" } }), reports: { live: live(none) } } } })
    const { unmount } = render(<App />)
    const card = (await screen.findByText("AgentCore recommendation")).closest("div[data-slot=card]") as HTMLElement
    expect(card).toHaveTextContent("(QuickRead's judge rubric in AgentCore)")
    expect(card).toHaveTextContent("No recommendation: not available (AGENTCORE_EVALUATOR_ARN unset)")
    expect(within(card).queryByRole("button")).not.toBeInTheDocument()
    unmount()
    const same = { ...none, owner: "agentcore", label: "AgentCore faithfulness", status: "COMPLETED", recommended: config.prompts.digest, error: null }
    mockApi({ [`GET runs/${ID}`]: { body: { run: run(), reports: { live: live(same) } } } })
    render(<App />)
    const again = (await screen.findByText("AgentCore recommendation")).closest("div[data-slot=card]") as HTMLElement
    expect(again).toHaveTextContent("AgentCore proposed no change.")
    expect(again).not.toHaveTextContent("AWS never saw") // a run from before research R12 says nothing about held-back rules
    expect(within(again).queryByRole("button")).not.toBeInTheDocument()
  })

  it("shows the prompts a run used, edited ones marked", async () => {
    at(`/runs/${ID}`)
    const live = { passed: true, metrics: [], failures: [], prompts: { ...config.prompts, digest: "Pick one story." }, edited_prompts: ["digest"] }
    mockApi({ [`GET runs/${ID}`]: { body: { run: run({ label: "one story", edited_prompts: ["digest"] }), reports: { live } } } })
    const { unmount } = render(<App />)
    expect(await screen.findByText("one story")).toBeInTheDocument()
    const digest = screen.getByText("Digest agent").closest("details")!
    expect(within(digest).getByText("edited for this run")).toBeInTheDocument()
    expect(within(digest).getByText("Pick one story.")).toBeInTheDocument()
    expect(within(screen.getByText("Podcast agent").closest("details")!).getByText("production")).toBeInTheDocument()
    unmount()
    mockApi({ [`GET runs/${ID}`]: { body: { run: run(), reports: { live: { passed: true, metrics: [], failures: [] } } } } })
    render(<App />)
    expect(await screen.findByText("No prompts were recorded for this run.")).toBeInTheDocument()
  })

  it("says when a finished run wrote no results", async () => {
    at(`/runs/${ID}`)
    mockApi({ [`GET runs/${ID}`]: { body: { run: run({ status: "errored" }), reports: {} } } })
    render(<App />)
    expect(await screen.findByText("This run wrote no results. The log says what went wrong.")).toBeInTheDocument()
  })

  describe("comparing runs", () => {
    const A = "aaaaaaaa-0000-0000-0000-000000000000"
    const B = "bbbbbbbb-0000-0000-0000-000000000000"
    const C = "cccccccc-0000-0000-0000-000000000000"
    const m = (name: string, value: number, passed = true, op = ">=", bar = 0.8) => ({ name, value, op, bar, passed })
    const detail = (id: string, started: string, metrics: object[], extra = {}) => ({
      run: run({ id, started, ended: null, ...extra }),
      reports: { live: { passed: true, metrics, failures: [] } },
    })
    // B is listed first but started later: letters follow start time, not the address
    const routes = {
      [`GET runs/${A}`]: { body: detail(A, "2026-11-27T10:00:00+00:00", [m("digest pick precision", 0.9), m("podcasts produced", 0.96), m("eval cost usd (info)", 0.0064, true, ">=", 0)]) },
      [`GET runs/${B}`]: {
        body: detail(B, "2026-11-28T10:00:00+00:00", [m("digest pick precision", 0.85), m("podcasts produced", 0.26, false), m("summary faithfulness (judge)", 1, true, ">=", 0.95)], {
          model: "claude-haiku-5-5", suites: ["ranking", "podcasts", "summaries"],
        }),
      },
      [`GET runs/${C}`]: { body: detail(C, "2026-11-29T10:00:00+00:00", [m("digest pick precision", 0.7, false)], { judge: config.models[0] }) },
    }

    it("picks runs on the list and opens the comparison", async () => {
      at("/runs")
      const runs = [run({ id: B }), run({ id: A })]
      const calls = mockApi({ "GET config": { body: config }, "GET runs?n=0": { body: { runs } }, ...routes })
      render(<App />)
      const compare = await screen.findByRole("button", { name: /Compare \(0\)/ })
      await userEvent.click(screen.getByLabelText("Select run bbbbbbbb"))
      expect(compare).toBeDisabled()
      await userEvent.click(screen.getByLabelText("Select run aaaaaaaa"))
      await userEvent.click(screen.getByRole("button", { name: "Compare (2)" }))
      expect(location.pathname).toBe(`/compare/${B},${A}`)
      expect(await screen.findByRole("heading", { name: "Compare runs" })).toBeInTheDocument()
      expect(calls.filter((c) => c.route.startsWith("GET runs/")).length).toBe(2)
    })

    it("lines metrics up per run, with bars, deltas, changes and what differs", async () => {
      at(`/compare/${B},${A}`)
      mockApi(routes)
      render(<App />)
      const precision = await screen.findByLabelText("B · claude-haiku-5-5 · 0.850 · bar >= 0.8 met · −0.050 vs A")
      expect(screen.getByLabelText(`A · ${config.models[0]} · 0.900 · bar >= 0.8 met`)).toBeInTheDocument()
      await userEvent.hover(precision)
      expect(screen.getByRole("tooltip")).toHaveTextContent("−0.050 vs A")
      // set-up: model and evals differ, judge does not
      const rowOf = (name: string) => screen.getByRole("rowheader", { name: new RegExp(`^${name}`) })
      expect(within(rowOf("Model")).getByText("differs")).toBeInTheDocument()
      expect(within(rowOf("Evals")).getByText("differs")).toBeInTheDocument()
      expect(within(rowOf("Judge")).queryByText("differs")).not.toBeInTheDocument()
      // changes against A: podcasts produced went from met to missed
      const changes = screen.getByRole("list", { name: "Changes against A" })
      expect(changes).toHaveTextContent("1 newly missed")
      expect(changes).toHaveTextContent("missed: podcasts produced")
      expect(changes).toHaveTextContent("2 shared metrics with a bar")
      // a metric only B ran shows "not run" for A; info metrics have no met / missed mark
      expect(screen.getByLabelText("A · not run")).toBeInTheDocument()
      expect(screen.getByLabelText(`A · ${config.models[0]} · 0.006`)).toBeInTheDocument()
      expect(screen.getByText(/ran different evals/)).toBeInTheDocument()
    })

    it("flags self-grading and differing judges, and filters the metrics", async () => {
      at(`/compare/${A},${B},${C}`)
      mockApi(routes)
      render(<App />)
      expect(await screen.findByText("Run C graded itself: its judge is the model under test.")).toBeInTheDocument()
      expect(screen.getByText(/The judges differ/)).toBeInTheDocument()
      const metrics = () => within(screen.getByRole("list", { name: "Metrics" })).getAllByRole("listitem").map((li) => li.querySelector("p")!.textContent)
      expect(metrics()).toEqual(["digest pick precision", "podcasts produced", "summary faithfulness (judge)", "eval cost usd (info)"])
      await userEvent.click(screen.getByRole("radio", { name: "Shared by every run" }))
      expect(metrics()).toEqual(["digest pick precision"])
      await userEvent.click(screen.getByRole("radio", { name: "Met / missed differs" }))
      expect(metrics()).toEqual(["digest pick precision", "podcasts produced"])
    })

    it("marks differing prompts and diffs them against A", async () => {
      const prompts = config.prompts
      const weak = { ...prompts, digest: "You write QuickRead.\n- Pick 1 item.\n- Read at most 10." }
      const withPrompts = (id: string, started: string, p: object, edited: string[], extra = {}) => ({
        body: { run: run({ id, started, ...extra }), reports: { live: { passed: true, metrics: [m("digest pick precision", 0.9)], failures: [], prompts: p, edited_prompts: edited } } },
      })
      at(`/compare/${A},${B},${C}`)
      mockApi({
        [`GET runs/${A}`]: withPrompts(A, "2026-11-27T10:00:00+00:00", prompts, []),
        [`GET runs/${B}`]: withPrompts(B, "2026-11-28T10:00:00+00:00", weak, ["digest"], { label: "weak digest" }),
        [`GET runs/${C}`]: { body: detail(C, "2026-11-29T10:00:00+00:00", [m("digest pick precision", 0.7, false)]) }, // older run: no prompts
      })
      render(<App />)
      const row = await screen.findByRole("rowheader", { name: /^Prompts/ })
      expect(within(row).getByText("differs")).toBeInTheDocument()
      expect(within(row.closest("tr")!).getByText("edited: digest")).toBeInTheDocument()
      expect(within(row.closest("tr")!).getByText("not recorded")).toBeInTheDocument()
      expect(within(screen.getByRole("rowheader", { name: /^Label/ })).queryByText("differs")).not.toBeInTheDocument()
      const digest = screen.getByRole("region", { name: "Digest agent prompt changes" })
      expect(digest).toHaveTextContent("removed: - Pick 8-12 items.")
      expect(digest).toHaveTextContent("added: - Pick 1 item.")
      expect(screen.queryByRole("region", { name: "Podcast agent prompt changes" })).not.toBeInTheDocument()
      expect(screen.getByText(/Run C recorded no prompts/)).toBeInTheDocument()
    })

    it("marks prompt caching, AgentCore Evaluations and prompt recommendations as differing between runs", async () => {  // specs/022-024
      at(`/compare/${A},${B}`)
      const asked = { prompt_cache: true, agentcore: true, recommend: { agent: "digest", signal: "Builtin.Faithfulness" } }
      mockApi({
        [`GET runs/${A}`]: { body: detail(A, "2026-11-27T10:00:00+00:00", [m("digest pick precision", 0.9)], asked) },
        [`GET runs/${B}`]: { body: detail(B, "2026-11-28T10:00:00+00:00", [m("digest pick precision", 0.9)], { prompt_cache: false, agentcore: null }) },
      })
      render(<App />)
      const row = await screen.findByRole("rowheader", { name: /^Prompt caching/ })
      expect(within(row).getByText("differs")).toBeInTheDocument()
      expect(within(row.closest("tr")!).getByText("on")).toBeInTheDocument()
      expect(within(row.closest("tr")!).getByText("off")).toBeInTheDocument()
      const agentcore = screen.getByRole("rowheader", { name: /^AgentCore Evaluations/ })
      expect(within(agentcore).getByText("differs")).toBeInTheDocument()
      expect(within(agentcore.closest("tr")!).getByText("on")).toBeInTheDocument()
      expect(within(agentcore.closest("tr")!).getByText("not recorded")).toBeInTheDocument() // a run from before specs/023
      const recommendation = screen.getByRole("rowheader", { name: /^Prompt recommendation/ })
      expect(within(recommendation).getByText("differs")).toBeInTheDocument()
      expect(within(recommendation.closest("tr")!).getByText("Digest agent, Builtin.Faithfulness")).toBeInTheDocument()
      expect(within(recommendation.closest("tr")!).getByText("off")).toBeInTheDocument()
    })

    it("still compares when a run cannot be read, and refuses a bad address", async () => {
      at(`/compare/${A},${C}`)
      mockApi({ [`GET runs/${A}`]: routes[`GET runs/${A}`], [`GET runs/${C}`]: { status: 404, body: { error: "No such run." } } })
      const { unmount } = render(<App />)
      expect(await screen.findByText("Run cccccccc: No such run.")).toBeInTheDocument()
      expect(screen.getByText("digest pick precision")).toBeInTheDocument()
      expect(screen.queryByRole("list", { name: "Changes against A" })).not.toBeInTheDocument() // no "vs A" for an unread run
      unmount()
      at(`/compare/${A}`)
      render(<App />)
      expect(screen.getByText(/Pick two to four runs to compare/)).toBeInTheDocument()
    })
  })

  it("diffs prompts line by line and folds long unchanged stretches", () => {
    expect(lineDiff("a\nb\nc", "a\nB\nc\nd")).toEqual([
      { op: " ", text: "a" }, { op: "-", text: "b" }, { op: "+", text: "B" }, { op: " ", text: "c" }, { op: "+", text: "d" },
    ])
    expect(lineDiff("same", "same")).toEqual([{ op: " ", text: "same" }])
    const long = fold(lineDiff("1\n2\n3\n4\n5\n6", "1\n2\n3\n4\n5\nsix"))
    expect(long.map((d) => d.op + d.text)).toEqual(["⋯4 unchanged lines", " 5", "-6", "+six"])
  })
})

it("reports insufficient ranking evidence without inventing scores", async () => {
  at("/learning")
  mockApi({ "GET learning": { body: { day: "2026-12-16", shadow: 14, wins: 0, decisive: 0, judgments: 0, month: 1.5,
    moves: [], history: [], scores: { independent: {}, historical: {} } } } })
  render(<App />)
  expect(await screen.findByText(/Insufficient evidence/)).toBeInTheDocument()
  expect(screen.getByText(/14 shadow runs/)).toBeInTheDocument()
})
