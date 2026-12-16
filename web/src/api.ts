import { createContext, useContext, useEffect, useState } from "react"

export type Correction = { corrected?: string; correction_url?: string }
type Source = { title: string; url: string }
export type Item = Correction & {
  story?: string; change?: string; following?: boolean; expired?: boolean
  earlier?: (Source & Correction & { day: string; summary: string })[]; sources?: Source[]
  title: string; url: string; source?: string; summary: string; reason: string; topic?: string; image?: string }
export type Digest = { intro?: string; fallback?: boolean; items: Item[]; audio_url?: string; audio_stories?: string[] }
export type Rating = "up" | "down"
/** The owner's ratings for one day, by 0-based story position (specs/007-digest-feedback). */
export type Ratings = Record<string, Rating>
export type Topic = { id: string; name: string; category: string; kind: "interest" | "not_interested"; weight: number; keywords: string[] }
export type Change = { at: string; action: string; topic_id: string; undone: boolean }

/** The session is missing or expired: the app shows sign-in. */
export class SignedOut extends Error {}

/** GET /api/<path>, or POST JSON when a body is given. */
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(
    `/api/${path}`,
    body === undefined
      ? undefined
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
  )
  if (res.status === 401 && path !== "login") throw new SignedOut()
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) throw new Error(data?.error ?? `Request failed (${res.status})`)
  return data as T
}

export const SignedOutContext = createContext<() => void>(() => {})

/** Loads /api/<path> (skipped when path is null); a lost session calls the SignedOutContext handler. */
export function useData<T>(path: string | null) {
  const signedOut = useContext(SignedOutContext)
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: path !== null })
  useEffect(() => {
    if (path === null) {
      // oxlint-disable-next-line react/set-state-in-effect -- resets the state when the request is dropped
      setState({ loading: false })
      return
    }
    let live = true
    setState({ loading: true })
    api<T>(path).then(
      (data) => live && setState({ data, loading: false }),
      (e: Error) => {
        if (!live) return
        if (e instanceof SignedOut) signedOut()
        else setState({ error: e.message, loading: false })
      }
    )
    return () => {
      live = false
    }
  }, [path, signedOut])
  return state
}
