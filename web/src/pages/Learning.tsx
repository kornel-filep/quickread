import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData } from "@/api"
import { useText } from "@/lib/language"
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

export default function Learning() {
  const t = useText()
  const percent = (n: number | null) => n == null ? t("automatic","automatikus") : `${n > 0 ? "+" : ""}${n}%`
  const features:Record<string,string>={Topic:"Téma",Subject:"Tárgy",Depth:"Mélység",Publisher:"Kiadó",advanced:"haladó",introductory:"bevezető"}
  const feature=(key:string)=>t(key,key.split(" · ").map(word=>features[word]??word).join(" · "))
  const { data, error } = useData<State>("learning")
  const [saved, setSaved] = useState<State>()
  const [pairs, setPairs] = useState<Pair[]>()
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState("")
  const signedOut = useContext(SignedOutContext)
  const state = saved ?? data
  if (!state) return <p>{error ?? t("Loading preferences…","Beállítások betöltése…")}</p>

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
        <NativeSelect aria-label={t("Delivery mode","Rangsorolás")} value={state.mode} onChange={(e) => submit("mode", { mode: e.target.value })}>
          <NativeSelectOption value="baseline">{t("Baseline","Alapértelmezett")}</NativeSelectOption>
          <NativeSelectOption value="shadow">{t("Shadow comparison","Háttérben összehasonlítva")}</NativeSelectOption>
          <NativeSelectOption value="personalized">{t("Personalized delivery","Személyre szabott")}</NativeSelectOption>
        </NativeSelect>
        <Button variant="outline" onClick={() => submit("pause", { paused: !state.paused })}>{state.paused ? t("Resume learning","Tanulás folytatása") : t("Pause learning","Tanulás szüneteltetése")}</Button>
        <Button variant="ghost" onClick={() => confirm(t("Ignore earlier ratings for all learning? Ratings and approved preferences will stay.","Hagyjuk figyelmen kívül az eddigi értékeléseket a tanulásnál? A szavazatok és jóváhagyott beállítások megmaradnak.")) && submit("resetAll")}>{t("Reset all learning","Tanulás visszaállítása")}</Button>
      </div>
      <p className="text-muted-foreground">
        {state.mode === "personalized" ? t("Learned preferences affect the next digest.","A tanult beállítások hatással lesznek a következő válogatásra.") : t("Delivery uses your explicit preferences.","A válogatást a saját beállításaid alapján készítjük.")}
        {state.mode === "shadow" && t(" QuickRead compares personalized results in the background."," A háttérben összehasonlítjuk az eredményeket a személyre szabott sorrenddel.")}
        {state.paused && t(" Preferences are frozen. New ratings count when you resume."," A tanulás szünetel. Folytatáskor az új értékelések is számítanak.")}
      </p>
      {!keys.size && <p>{t("No patterns yet. Learning needs three consistent ratings on different stories.","Még nincs elég adat. A tanuláshoz három különböző hír hasonló értékelése szükséges.")}</p>}
      {Array.from(keys).map((key) => {
        const rule = state.rules[key], fixed = state.explicit[key], disabled = state.disabled.includes(key)
        const proposed = rule?.suggest && !disabled && fixed == null
        return (
          <section key={key} className="grid min-w-0 gap-2 border-t pt-3">
            <h3 className="font-semibold break-words">{feature(key)}</h3>
            {fixed != null && <p>{t("Approved","Jóváhagyva")} · {percent(fixed)}</p>}
            {rule && <details>
              <summary className="cursor-pointer">{disabled ? t("Disabled","Kikapcsolva") : t("Learned","Tanult")} · {percent(rule.percent)} · {rule.agreement}% {t("agreement","egyezés")} · {rule.evidence.length} {rule.evidence.length === 1 ? t("rating","értékelés") : t("ratings","értékelés")}</summary>
              <ul>{rule.evidence.map((e, i) => <li className="mt-2 break-words" key={i}>{e.day} · {e.rating === "up" ? t("Useful","Hasznos") : t("Not for me","Nem érdekel")} · {e.title} {e.reason && `(${e.reason.replaceAll("_", " ")})`}</li>)}</ul>
            </details>}
            {(proposed || fixed != null) && (
              <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => {
                e.preventDefault()
                submit("accept", { key, percent: Number(new FormData(e.currentTarget).get("percent")) })
              }}>
                <label>{proposed ? t("Suggested change","Javasolt módosítás") : t("Edit preference","Beállítás módosítása")} <input className="w-20 rounded border p-2" name="percent" type="number" min="-25" max="25" required
                  defaultValue={fixed ?? (Math.round(rule.percent) || Math.sign(rule.percent))} /> %</label>
                <Button size="sm">{proposed ? t("Approve","Jóváhagyás") : t("Save","Mentés")}</Button>
              </form>
            )}
            <div className="flex flex-wrap gap-2">
              {fixed != null && <Button variant="outline" onClick={() => submit("remove", { key })}>{t("Remove preference","Beállítás törlése")}</Button>}
              {proposed && <>
                <Button variant="outline" onClick={() => submit("dismiss", { key })}>{t("Dismiss for 30 days","Elrejtés 30 napra")}</Button>
                <Button variant="outline" onClick={() => submit("suppress", { key })}>{t("Don’t suggest again","Ne javasold újra")}</Button>
              </>}
              {state.dismissed[key] && !proposed && <Button variant="outline" onClick={() => submit("restore", { key })}>{t("Restore suggestions","Javaslatok visszaállítása")}</Button>}
              <Button variant="outline" onClick={() => submit(disabled ? "enable" : "disable", { key })}>{disabled ? t("Enable learning","Tanulás bekapcsolása") : t("Disable learning","Tanulás kikapcsolása")}</Button>
              {rule && <Button variant="ghost" onClick={() => confirm(t(`Reset learning for ${key}?`,`Törlöd a tanult beállításokat ehhez: ${feature(key)}?`)) && submit("reset", { key })}>{t("Reset","Visszaállítás")}</Button>}
            </div>
          </section>
        )
      })}
      {!!state.history.length && <details>
        <summary className="cursor-pointer">{t("Preference history","Beállítások előzményei")}</summary>
        {state.history.map((h, index) => <p key={index}>{h.at.slice(0, 10)} · {feature(h.key)} · {percent(h.before)} → {percent(h.after)} {h.undone ? t("Undone","Visszavonva") :
          <Button size="sm" variant="outline" onClick={() => submit("undo", { index })}>{t("Undo","Visszavonás")}</Button>}</p>).reverse()}
      </details>}
      <div className="border-t pt-4">
        {!pairs && <Button variant="outline" onClick={() => submit("compare")}>{t("Compare up to five pairs","Legfeljebb öt pár összehasonlítása")}</Button>}
        {pairs && !pair && <p>{t("No more comparisons in this session.","Most nincs több összehasonlítás.")}</p>}
        {pair && <>
          <p>{t("Which articles would you find useful? Answers are for evaluation only.","Melyik cikket találnád hasznosnak? A válaszok csak az értékelést szolgálják.")}</p>
          {pair.items.map((it) => <a className="block py-2 underline" key={it.url} href={/^https?:\/\//i.test(it.url) ? it.url : undefined} target="_blank" rel="noopener noreferrer">{it.title}</a>)}
          <div className="flex flex-wrap gap-2">
            {Object.entries({ "0": t("First only","Csak az első"), "1": t("Second only","Csak a második"), both: t("Both","Mindkettő"), neither: t("Neither","Egyik sem"), skip: t("Skip","Kihagyás") }).map(([answer, label]) =>
              <Button key={answer} variant="outline" onClick={() => submit("judge", { id: pair.id, answer })}>{label}</Button>)}
          </div>
        </>}
      </div>
    </fieldset>
  )
}
