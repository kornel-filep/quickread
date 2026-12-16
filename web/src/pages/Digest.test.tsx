import { fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, expect, test } from "vitest"

import App from "@/App"
import { at, item, mockApi } from "@/test-utils"

const days = ["2026-11-26", "2026-11-25"]
const latest = { day: days[0], digest: { intro: "Newest intro", items: [item(1), item(2)] } }
const older = { day: days[1], digest: { intro: "Older intro", items: [item(3)] } }

beforeEach(() => at("/"))

test("shows the latest digest with article links", async () => {
  mockApi({ "GET digests": { body: { days, latest } } })
  render(<App />)
  expect(await screen.findByText("Newest intro")).toBeInTheDocument()
  expect(screen.getAllByRole("listitem")).toHaveLength(2)
  const card = screen.getAllByRole("listitem")[0]
  expect(within(card).getByRole("link", { name: /Story 1/ })).toHaveAttribute("href", "https://news.example/1")
  expect(within(card).getByText("Summary 1")).toBeInTheDocument()
  expect(within(card).getByText("Reason 1")).toBeInTheDocument()
  expect(within(card).getByText("Example News")).toBeInTheDocument()
})

test("a digest with audio has a player, one without has none", async () => {
  const audio_url = "https://qr-audio.s3.eu-central-1.amazonaws.com/audio/2026-11-26/t1.mp3?sig"
  const audio_stories = ["Story 1", "Story 2"]
  mockApi({ "GET digests": { body: { days, latest: { ...latest, digest: { ...latest.digest, audio_url, audio_stories } } } }, "GET digests/2026-11-25": { body: older } })
  render(<App />)
  expect(await screen.findByLabelText("Listen to this digest")).toHaveAttribute("src", audio_url)
  await userEvent.click(screen.getByText("In this episode"))
  expect(screen.getByText("Story 1 · Story 2")).toBeVisible()
  await userEvent.selectOptions(screen.getByLabelText("Earlier digests"), "2026-11-25")
  await screen.findByText("Older intro")
  expect(screen.queryByLabelText("Listen to this digest")).not.toBeInTheDocument()
})

test("picking an earlier day loads it and updates the URL", async () => {
  mockApi({ "GET digests": { body: { days, latest } }, "GET digests/2026-11-25": { body: older } })
  render(<App />)
  await screen.findByText("Newest intro")
  await userEvent.selectOptions(screen.getByLabelText("Earlier digests"), "2026-11-25")
  expect(await screen.findByText("Older intro")).toBeInTheDocument()
  expect(location.pathname).toBe("/digest/2026-11-25")
  await userEvent.selectOptions(screen.getByLabelText("Earlier digests"), "2026-11-26")
  expect(await screen.findByText("Newest intro")).toBeInTheDocument()
  expect(location.pathname).toBe("/")
})

test("a digest URL opened directly shows that day", async () => {
  mockApi({ "GET digests": { body: { days, latest } }, "GET digests/2026-11-25": { body: older } })
  at("/digest/2026-11-25")
  render(<App />)
  expect(await screen.findByText("Older intro")).toBeInTheDocument()
  expect(screen.queryByText("Newest intro")).not.toBeInTheDocument()
})

test("an unknown day says so", async () => {
  mockApi({ "GET digests": { body: { days, latest } }, "GET digests/2020-01-01": { status: 404, body: { error: "No digest for that day." } } })
  at("/digest/2020-01-01")
  render(<App />)
  expect(await screen.findByText("No digest for that day.")).toBeInTheDocument()
})

test("no digests yet shows the empty state with a way to the chat", async () => {
  mockApi({ "GET digests": { body: { days: [], latest: null } } })
  render(<App />)
  expect(await screen.findByText("No digest yet")).toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: "Open chat" }))
  expect(location.pathname).toBe("/chat")
})

test("stored text is shown as text and non-web links are not linked", async () => {
  const evil = item(9, { title: "<img src=x onerror=alert(1)>", url: "javascript:alert(1)", summary: "<b>bold</b>" })
  mockApi({ "GET digests": { body: { days: [days[0]], latest: { day: days[0], digest: { intro: "<script>x</script>", items: [evil] } } } } })
  render(<App />)
  expect(await screen.findByText("<script>x</script>")).toBeInTheDocument()
  expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument()
  expect(screen.getByText("<b>bold</b>")).toBeInTheDocument()
  expect(screen.queryByRole("link", { name: /img/ })).not.toBeInTheDocument()
  expect(document.querySelector("img, script:not([src])")).toBeNull()
})

test("a session that expires sends you to sign-in", async () => {
  mockApi({ "GET digests": { status: 401, body: { error: "sign in" } } })
  render(<App />)
  expect(await screen.findByLabelText("Password")).toBeInTheDocument()
})

test("shows saved ratings and switches one", async () => {
  const calls = mockApi({
    "GET digests": { body: { days, latest: { ...latest, feedback: { "1": "up" }, reasons: { "1": "practical" } } } },
    "POST feedback": { body: { day: days[0], item: 0, rating: "down", title: "Story 1" } },
  })
  render(<App />)
  await screen.findByText("Newest intro")
  const [first, second] = screen.getAllByRole("listitem")
  expect(within(second).getByRole("button", { name: "Useful" })).toHaveAttribute("aria-pressed", "true")
  expect(within(first).getByRole("button", { name: "Useful" })).toHaveAttribute("aria-pressed", "false")
  await userEvent.click(within(first).getByRole("button", { name: "Not for me" }))
  expect(within(first).getByRole("button", { name: "Not for me" })).toHaveAttribute("aria-pressed", "true")
  expect(calls.find((c) => c.route === "POST feedback")?.body).toEqual({ day: days[0], item: 0, rating: "down" })
  expect(within(second).getByRole("combobox")).toHaveValue("practical")
  await userEvent.click(within(second).getByRole("button", { name: "Useful" }))
  expect(calls.at(-1)?.body).toEqual({ day: days[0], item: 1, rating: null })
  expect(within(second).queryByRole("combobox")).toBeNull()
  expect(within(second).getByRole("button", { name: "Useful" })).toHaveAttribute("aria-pressed", "false")
})

test("a rating that fails to save is put back and explained", async () => {
  mockApi({
    "GET digests": { body: { days, latest: { ...latest, feedback: { "0": "up" } } } },
    "POST feedback": { status: 500, body: { error: "Internal error" } },
  })
  render(<App />)
  await screen.findByText("Newest intro")
  const first = screen.getAllByRole("listitem")[0]
  await userEvent.click(within(first).getByRole("button", { name: "Not for me" }))
  expect(await screen.findByRole("alert")).toHaveTextContent("Rating not saved: Internal error")
  expect(within(first).getByRole("button", { name: "Useful" })).toHaveAttribute("aria-pressed", "true")
  expect(within(first).getByRole("button", { name: "Not for me" })).toHaveAttribute("aria-pressed", "false")
})

test("stories show their stored picture, a banner first, and none when missing or broken", async () => {
  const image = (n: number) => `https://qr-audio.s3.eu-central-1.amazonaws.com/images/2026-11-26/${n}.jpg?sig`
  const items = [{ ...item(1), image: image(0) }, { ...item(2), image: image(1) }, item(3)]
  mockApi({ "GET digests": { body: { days, latest: { ...latest, digest: { ...latest.digest, items } } } } })
  render(<App />)
  await screen.findByText("Newest intro")
  const cards = screen.getAllByRole("listitem")
  const pic = (card: HTMLElement) => card.querySelector("img")
  expect(pic(cards[0])).toHaveAttribute("src", image(0))
  expect(pic(cards[0])).toHaveAttribute("alt", "")
  expect(pic(cards[0])).toHaveClass("aspect-[2/1]")
  expect(pic(cards[1])).toHaveAttribute("src", image(1))
  expect(pic(cards[1])).not.toHaveClass("aspect-[2/1]")
  expect(pic(cards[2])).toBeNull()
  fireEvent.error(pic(cards[1])!)
  expect(pic(cards[1])).toBeNull()
})

test("filtering updates reading time and keeps the original rating index and audio", async () => {
  const digest = { items: [item(1, { summary: "a ".repeat(200) }), item(2, { topic: "Space" })], audio_url: "/audio" }
  const calls = mockApi({ "GET digests": { body: { days, latest: { ...latest, digest } } }, "POST feedback": { status: 204 } })
  render(<App />)
  await screen.findByText("2 stories · 2 min read")
  const player = screen.getByLabelText("Listen to this digest")
  await userEvent.click(screen.getByRole("button", { name: "Space" }))
  expect(screen.getByText("1 story · 1 min read")).toBeInTheDocument()
  expect(screen.queryByText("Story 1")).toBeNull()
  expect(screen.getByLabelText("Listen to this digest")).toBe(player)
  await userEvent.click(screen.getByText("Why this matters"))
  expect(screen.getByText("Reason 2")).toBeVisible()
  await userEvent.click(screen.getByRole("button", { name: "Useful" }))
  expect(calls.at(-1)?.body).toEqual({ day: days[0], item: 1, rating: "up" })
  await userEvent.selectOptions(screen.getByLabelText("Reason for rating story 2"), "practical")
  expect(calls.at(-1)?.body).toEqual({ day: days[0], item: 1, rating: "up", reason: "practical" })
  await userEvent.click(screen.getByRole("button", { name: "All" }))
  expect(screen.getByLabelText("Reason for rating story 2")).toHaveValue("practical")
  expect(screen.getAllByRole("listitem")).toHaveLength(2)
})

test("follows a development by original position and opens Following", async () => {
  const update = item(2, { change: "Preview is now available", story: "2026-11-25#0", earlier: [{ ...item(3), day: days[1], corrected: days[0], correction_url: item(2).url }] })
  const calls = mockApi({
    "GET digests": { body: { days, latest: { day: days[0], digest: { items: [item(1), update] } } } },
    "POST stories": { body: { following: true } },
    "GET following": { body: { items: [{ ...update, day: days[0], item: 1, following: true, until: "2027-02-23" }] } },
  })
  render(<App />)
  await userEvent.click(await screen.findByText("Earlier coverage"))
  expect(screen.getByText(/Summary 3/)).toBeVisible()
  expect(screen.getByRole("link", { name: /Corrected on/ })).toHaveAttribute("href", item(2).url)
  await userEvent.click(screen.getAllByRole("button", { name: "Follow" })[1])
  expect(calls.at(-1)?.body).toEqual({ day: days[0], item: 1, action: "follow" })
  await userEvent.click(screen.getByRole("tab", { name: "Following" }))
  expect(await screen.findByText(/2027-02-23/)).toBeVisible()
  expect(screen.getByText("Unfollow")).toBeVisible()
})

test("renewing an expired follow shows the new date", async () => {
  at("/following")
  mockApi({
    "GET following": { body: { items: [{ ...item(1), day: days[0], item: 0, following: true, expired: true, until: "2027-02-24" }] } },
    "POST stories": { body: { following: true, until: "2027-05-25" } },
  })
  render(<App />)
  await userEvent.click(await screen.findByText(/Renew for 90 days/))
  expect(await screen.findByText(/Expires 2027-05-25/)).toBeVisible()
})
