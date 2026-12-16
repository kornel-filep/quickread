import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData } from "@/api"
import { Button } from "@/components/ui/button"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"

type Evidence = { day: string; title: string; rating: string; reason?: string }
type Rule = { percent: number; agreement: number; suggest: boolean; evidence: Evidence[] }
type State = {
  revision?: number; mode: string; paused: boolean; explicit: Record<string, number>; rules: Record<string, Rule>
  disabled: string[]; dismissed: Record<string, string>
  history: { key: string; at: string; before: number | null; after: number | null; undone?: string }[]
}
type Pair = { id: string; items: { title: string; url: string }[] }
const percent = (n: number | null) => n == null ? "automatic" : `${n > 0 ? "+" : ""}${n}%`

export default function Learning() {
  const { data, error } = useData<State>("learning")
  const [saved, setSaved] = useState<State>()
  const [pairs, setPairs] = useState<Pair[]>()
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState("")
  const signedOut = useContext(SignedOutContext)
  const state = saved ?? data
  if (!state) return <p>{error ?? "Loading preferences…"}</p>

  async function submit(action: string, fields: Record<string, unknown> = {}) {
    setBusy(true)
    setFailure("")
    try {
      if (action === "compare") setPairs(await api<Pair[]>("comparisons"))
      else if (action === "judge") {
        await api("comparisons", fields)
        setPairs(pairs?.slice(1))
      } else setSaved(await api<State>("learning", { action, revision: state?.revision ?? 0, ...fields }))
    } catch (e) {
      if (e instanceof SignedOut) signedOut()
      else setFailure((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const keys = new Set([...Object.keys(state.rules), ...Object.keys(state.explicit), ...state.disabled, ...Object.keys(state.dismissed)])
  const pair = pairs?.[0]
  return (
    <fieldset disabled={busy} className="grid min-w-0 gap-4 py-4 text-sm">
      {failure && <p role="alert" className="text-destructive">{failure}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect aria-label="Delivery mode" value={state.mode} onChange={(e) => submit("mode", { mode: e.target.value })}>
          <NativeSelectOption value="baseline">Baseline</NativeSelectOption>
          <NativeSelectOption value="shadow">Shadow comparison</NativeSelectOption>
          <NativeSelectOption value="personalized">Personalized delivery</NativeSelectOption>
        </NativeSelect>
        <Button variant="outline" onClick={() => submit("pause", { paused: !state.paused })}>{state.paused ? "Resume" : "Pause"} learning</Button>
        <Button variant="ghost" onClick={() => confirm("Ignore earlier ratings for all learning? Ratings and approved preferences will stay.") && submit("resetAll")}>Reset all learning</Button>
      </div>
      <p className="text-muted-foreground">
        {state.mode === "personalized" ? "Learned preferences affect the next digest." : "Delivery uses your explicit preferences."}
        {state.mode === "shadow" && " QuickRead compares personalized results in the background."}
        {state.paused && " Preferences are frozen. New ratings count when you resume."}
      </p>
      {!keys.size && <p>No patterns yet. Learning needs three consistent ratings on different stories.</p>}
      {Array.from(keys).map((key) => {
        const rule = state.rules[key], fixed = state.explicit[key], disabled = state.disabled.includes(key)
        const proposed = rule?.suggest && !disabled && fixed == null
        return (
          <section key={key} className="grid min-w-0 gap-2 border-t pt-3">
            <h3 className="font-semibold break-words">{key}</h3>
            {fixed != null && <p>Approved · {percent(fixed)}</p>}
            {rule && <details>
              <summary className="cursor-pointer">{disabled ? "Disabled" : "Learned"} · {percent(rule.percent)} · {rule.agreement}% agreement · {rule.evidence.length} {rule.evidence.length === 1 ? "rating" : "ratings"}</summary>
              <ul>{rule.evidence.map((e, i) => <li className="mt-2 break-words" key={i}>{e.day} · {e.rating === "up" ? "Useful" : "Not for me"} · {e.title} {e.reason && `(${e.reason.replaceAll("_", " ")})`}</li>)}</ul>
            </details>}
            {(proposed || fixed != null) && (
              <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => {
                e.preventDefault()
                submit("accept", { key, percent: Number(new FormData(e.currentTarget).get("percent")) })
              }}>
                <label>{proposed ? "Suggested change" : "Edit preference"} <input className="w-20 rounded border p-2" name="percent" type="number" min="-25" max="25" required
                  defaultValue={fixed ?? (Math.round(rule.percent) || Math.sign(rule.percent))} /> %</label>
                <Button size="sm">{proposed ? "Approve" : "Save"}</Button>
              </form>
            )}
            <div className="flex flex-wrap gap-2">
              {fixed != null && <Button variant="outline" onClick={() => submit("remove", { key })}>Remove preference</Button>}
              {proposed && <>
                <Button variant="outline" onClick={() => submit("dismiss", { key })}>Dismiss for 30 days</Button>
                <Button variant="outline" onClick={() => submit("suppress", { key })}>Don’t suggest again</Button>
              </>}
              {state.dismissed[key] && !proposed && <Button variant="outline" onClick={() => submit("restore", { key })}>Restore suggestions</Button>}
              <Button variant="outline" onClick={() => submit(disabled ? "enable" : "disable", { key })}>{disabled ? "Enable" : "Disable"} learning</Button>
              {rule && <Button variant="ghost" onClick={() => confirm(`Reset learning for ${key}?`) && submit("reset", { key })}>Reset</Button>}
            </div>
          </section>
        )
      })}
      {!!state.history.length && <details>
        <summary className="cursor-pointer">Preference history</summary>
        {state.history.map((h, index) => <p key={index}>{h.at.slice(0, 10)} · {h.key} · {percent(h.before)} → {percent(h.after)} {h.undone ? "Undone" :
          <Button size="sm" variant="outline" onClick={() => submit("undo", { index })}>Undo</Button>}</p>).reverse()}
      </details>}
      <div className="border-t pt-4">
        {!pairs && <Button variant="outline" onClick={() => submit("compare")}>Compare up to five pairs</Button>}
        {pairs && !pair && <p>No more comparisons in this session.</p>}
        {pair && <>
          <p>Which articles would you find useful? Answers are for evaluation only.</p>
          {pair.items.map((it) => <a className="block py-2 underline" key={it.url} href={/^https?:\/\//i.test(it.url) ? it.url : undefined} target="_blank" rel="noopener noreferrer">{it.title}</a>)}
          <div className="flex flex-wrap gap-2">
            {Object.entries({ "0": "First only", "1": "Second only", both: "Both", neither: "Neither", skip: "Skip" }).map(([answer, label]) =>
              <Button key={answer} variant="outline" onClick={() => submit("judge", { id: pair.id, answer })}>{label}</Button>)}
          </div>
        </>}
      </div>
    </fieldset>
  )
}
