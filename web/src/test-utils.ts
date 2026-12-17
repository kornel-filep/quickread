import { vi } from "vitest"

export const reader = { email: "reader@example.com", name: "Riley", ready: true, ui: "en", language: "en", sources: "en", mail: true, podcast: false, admin: false, consent: false, mfa: false }

type Result = { status?: number; body?: unknown }
type Reply = Result | ((init?: RequestInit) => Result | Promise<Result>)

/** Stubs fetch for /api/<route> keys ("GET digests", "POST chat"); unknown routes get 404. Returns the call log. */
export function mockApi(routes: Record<string, Reply>) {
  const calls: { route: string; body?: unknown }[] = []
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const route = `${init?.method ?? "GET"} ${url.replace(/^\/api\//, "")}`
    calls.push({ route, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    const r = routes[route] ?? (route === "GET me" ? { body: reader } : undefined)
    const { status = 200, body } = (typeof r === "function" ? await r(init) : r) ?? { status: 404, body: { error: "Not found." } }
    return new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } })
  }))
  return calls
}

export const item = (n: number, extra = {}) => ({
  title: `Story ${n}`, url: `https://news.example/${n}`, source: "Example News", summary: `Summary ${n}`, reason: `Reason ${n}`, topic: "Rust", ...extra,
})

export function at(path: string) {
  history.replaceState(null, "", path)
}

/** jsdom has no matchMedia: fakes the device theme. Returns a function that flips it and notifies listeners. */
export function deviceTheme(dark: boolean) {
  const listeners = new Set<() => void>()
  const query = {
    get matches() {
      return dark
    },
    addEventListener: (_: string, f: () => void) => listeners.add(f),
    removeEventListener: (_: string, f: () => void) => listeners.delete(f),
  }
  window.matchMedia = () => query as unknown as MediaQueryList
  return (next: boolean) => {
    dark = next
    listeners.forEach((f) => f())
  }
}
