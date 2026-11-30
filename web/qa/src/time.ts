// Periods and local-time formatting for the history page (specs/020-history-time-ranges, research.md R3).
export const HOUR = 3_600_000
export const DAY = 24 * HOUR
export const MAX_DAYS = 730 // the server's limit (contracts/qa-api.md)

export const PRESETS = [
  { id: "1h", short: "1h", label: "Last hour", ms: HOUR },
  { id: "24h", short: "24h", label: "Last 24 hours", ms: DAY },
  { id: "7d", short: "7d", label: "Last 7 days", ms: 7 * DAY },
  { id: "30d", short: "30d", label: "Last 30 days", ms: 30 * DAY },
  { id: "90d", short: "90d", label: "Last 90 days", ms: 90 * DAY },
  { id: "1y", short: "1y", label: "Last year", ms: 365 * DAY },
] as const

export type Period = { preset: (typeof PRESETS)[number]["id"] | "custom"; from: number; to: number }

export function presetPeriod(preset: (typeof PRESETS)[number]["id"]): Period {
  const to = Date.now()
  return { preset, from: to - PRESETS.find((p) => p.id === preset)!.ms, to }
}

// en-GB: 24-hour clock and day-month order, as read in Budapest; the zone is the browser's own
const local = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-GB", o)
const dateTime = local({ day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
const shortDateTime = local({ day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
const shortDate = local({ day: "numeric", month: "short" })
const utcDate = local({ day: "numeric", month: "short", timeZone: "UTC" })

/** "27 Nov 2026, 11:00" in local time. */
export const when = (t: number | string) => dateTime.format(new Date(t))

/** Axis label: daily values keep their (UTC) day; others show the time of day when the chart spans under two days. */
export const tick = (t: number, span: number, daily: boolean) =>
  (daily ? utcDate : span < 2 * DAY ? shortDateTime : shortDate).format(t)

/** "Europe/Budapest, CET": the zone every time on the page is in. */
export function zone() {
  const name = local({ timeZoneName: "short" }).formatToParts(new Date()).find((p) => p.type === "timeZoneName")?.value
  return [Intl.DateTimeFormat().resolvedOptions().timeZone, name].filter(Boolean).join(", ")
}

/** epoch ms -> a datetime-local input value ("2026-11-27T09:00") in local time, and back. */
export function toInput(t: number) {
  const d = new Date(t)
  const pad = (n: number) => String(n).padStart(2, "0")
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
export const fromInput = (v: string) => (v ? new Date(v).getTime() : NaN) // no offset: parsed as local time

/** Why a custom range is refused, or null (the server checks the same). */
export function rangeError(from: number, to: number) {
  if (Number.isNaN(from) || Number.isNaN(to)) return "Enter both a start and an end."
  if (from >= to) return "The start must be before the end."
  if (to - from > MAX_DAYS * DAY) return `Pick at most ${MAX_DAYS} days.`
  return null
}
