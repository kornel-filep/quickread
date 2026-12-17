import { ArrowLeft, ArrowRight, Check, LogOut, Minus, Plus, ThumbsDown, ThumbsUp, X } from "lucide-react"
import { motion, useReducedMotion } from "motion/react"
import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData, type Reader, type Topic } from "@/api"
import { Field, Step, Submit } from "@/components/forms"
import { Languages, PreferencesList, type Preferences } from "@/components/preferences"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Spinner } from "@/components/ui/spinner"
import { useText } from "@/lib/language"

type Headline = { title: string; url: string; publisher: string; lang: string }
type Draft = {
  phase: "topics" | "preview" | "headlines" | "more" | "review"
  existing: Topic[]
  presets: Record<string, string[]>
  topics?: Topic[]
  version?: string
  language?: Reader["language"]
  sources?: Reader["sources"]
  count: number
  alternatives: { name: string; count: number }[]
  examples?: Headline[]
  card?: Headline
  answered: number
  limit: number
}
type Props = { reader: Reader; done: (account: Reader) => void; cancel: () => void; logout: () => void; error: string }

export default function Calibration(props: Props) {
  const { data, error } = useData<Draft>("calibration")
  if (!data) return <div className="grid min-h-svh place-items-center">{error ? <p role="alert">{error}</p> : <Spinner />}</div>
  return <Wizard initial={data} {...props} />
}

function Wizard({ initial, reader, done, cancel, logout, error }: Props & { initial: Draft }) {
  const t = useText()
  const reduce = useReducedMotion()
  const signedOut = useContext(SignedOutContext)
  const [draft, setDraft] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState("")
  const [prefs, setPrefs] = useState<Preferences>({
    ...reader,
    language: initial.language ?? reader.language,
    sources: initial.sources ?? reader.sources,
  })
  const [weights, setWeights] = useState<Record<string, number>>({})
  const [picks, setPicks] = useState((initial.topics ?? initial.existing).map(({ name, kind }) => ({ name, kind })))
  const [custom, setCustom] = useState("")
  const [exclude, setExclude] = useState("")
  const { phase, card, count, limit } = draft
  const retained = new Set(draft.existing.map((p) => p.name))
  const suggestions = Object.keys(draft.presets)
  const selected = picks.filter((p) => p.kind === "interest")
  const step = phase === "topics" ? 1 : phase === "preview" ? 2 : phase === "review" ? 4 : 3
  const change = (fields: Partial<Preferences>) => setPrefs({ ...prefs, ...fields })

  async function send(action: string, data = {}) {
    setBusy(true)
    setFailure("")
    try {
      const result = await api<Draft | Reader>("calibration", { action, version: draft.version, ...data })
      if ("ready" in result) return done(result)
      if (result.phase === "review") setWeights(Object.fromEntries(result.topics!.map((topic) => [topic.id, topic.weight])))
      if (result.topics) setPicks(result.topics.map(({ name, kind }) => ({ name, kind })))
      setDraft(result)
      setCustom("")
      setExclude("")
      if (phase !== result.phase) window.scrollTo({ top: 0 })
    } catch (e) {
      if (e instanceof SignedOut) signedOut()
      else setFailure((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function edit() {
    setDraft({ ...draft, phase: "topics" })
    setFailure("")
    window.scrollTo({ top: 0 })
  }
  function toggle(name: string) {
    if (picks.some((p) => p.name === name)) setPicks(picks.filter((p) => p.name !== name))
    else setPicks([...picks, { name, kind: "interest" }])
  }
  function preview() {
    const terms = (text: string, kind: Topic["kind"]) =>
      text
        .split(",")
        .map((name) => name.trim())
        .filter(Boolean)
        .map((name) => ({ name, kind }))
    const all = [...picks, ...terms(custom, "interest"), ...terms(exclude, "not_interested")]
    return send("preview", { topics: all, sources: prefs.sources, language: prefs.language })
  }
  const back = (
    <Button variant="link" onClick={edit} disabled={busy}>
      <ArrowLeft />
      {t("Edit topics", "Témák szerkesztése")}
    </Button>
  )
  const finish = (
    <Button variant="ghost" disabled={busy} onClick={() => send("review")}>
      {t("Review my choices", "Választásaim áttekintése")}
    </Button>
  )

  return (
    <>
      <header className="flex min-h-14 flex-wrap items-center gap-x-1 gap-y-2 border-b px-4 lg:px-[2.5%]">
        <span className="mr-auto text-[min(1.5rem,7vw)] font-extrabold tracking-tight">QuickRead</span>
        <ThemeToggle />
        <Button variant="ghost" className="px-2 sm:px-3" size="sm" onClick={reader.ready ? cancel : logout}>
          {reader.ready ? <X /> : <LogOut />}
          <span className="max-sm:sr-only">{reader.ready ? t("Cancel", "Mégse") : t("Sign out", "Kijelentkezés")}</span>
        </Button>
      </header>
      <main className="mx-auto max-w-[42rem] px-5 pt-6 pb-12 sm:px-8 sm:pt-12">
        <div className="mb-7 flex items-center gap-4 text-sm font-medium text-muted-foreground">
          <span className="shrink-0">
            {t("Step ", "")}
            {step} / 4{t("", " lépés")}
          </span>
          <div className="h-[3px] flex-1 overflow-hidden rounded-full bg-muted">
            <motion.div
              initial={false}
              animate={{ scaleX: step / 4 }}
              transition={{ duration: reduce ? 0 : 0.36, ease: "easeOut" }}
              className="h-full origin-left rounded-full bg-foreground"
            />
          </div>
        </div>
        {phase === "topics" && (
          <Step
            key="topics"
            title={t("Hello, ", "Szia, ") + reader.name + "!"}
            intro={
              reader.ready
                ? t(
                    "Choose topics to add or fine-tune. Existing interests and exclusions stay until you change them in chat.",
                    "Adj hozzá új témákat, vagy pontosítsd a régieket. Meglévő témáidat és kizárásaidat a csevegésben módosíthatod."
                  )
                : t(
                    "What would you like to read about? Pick at least one topic. You can change it anytime.",
                    "Miről olvasnál szívesen? Válassz legalább egy témát. Később bármikor módosíthatod."
                  )
            }
          >
            <form
              className="grid min-w-0 gap-5"
              onSubmit={(e) => {
                e.preventDefault()
                void preview()
              }}
            >
              <div className="flex flex-wrap gap-2">
                {suggestions
                  .filter((name) => !picks.some((p) => p.kind === "not_interested" && p.name === name))
                  .map((name) => {
                    const active = selected.some((p) => p.name === name)
                    const Icon = active ? Check : Plus
                    return (
                      <motion.button
                        type="button"
                        key={name}
                        disabled={retained.has(name)}
                        onClick={() => toggle(name)}
                        aria-pressed={active}
                        whileTap={reduce ? undefined : { scale: 0.965 }}
                        className="inline-flex min-h-11 items-center gap-2 rounded-full border border-input px-3.5 text-sm font-medium transition-colors hover:border-foreground focus-visible:ring-2 focus-visible:ring-ring aria-pressed:border-foreground aria-pressed:bg-foreground aria-pressed:text-background motion-reduce:transition-none"
                      >
                        <Icon className="size-4" aria-hidden="true" />
                        {name}
                      </motion.button>
                    )
                  })}
                {picks
                  .filter((p) => !suggestions.includes(p.name) || p.kind === "not_interested")
                  .map((p) => (
                    <Button
                      key={p.name}
                      type="button"
                      className="h-auto min-h-11 max-w-full rounded-full whitespace-normal wrap-anywhere"
                      variant="secondary"
                      disabled={retained.has(p.name)}
                      onClick={() => toggle(p.name)}
                    >
                      {retained.has(p.name) ? <Check /> : <Minus />}
                      {p.kind === "not_interested" ? t("Exclude ", "Kizárás · ") : ""}
                      {p.name}
                    </Button>
                  ))}
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  label={t("Other interests", "Egyéb témák")}
                  id="interests"
                  required={false}
                  value={custom}
                  onChange={(e) => setCustom(e.target.value)}
                  placeholder={t("e.g. architecture, jazz", "pl. építészet, jazz")}
                />
                <Field
                  label={t("Leave out", "Kizárás")}
                  id="exclusions"
                  required={false}
                  value={exclude}
                  onChange={(e) => setExclude(e.target.value)}
                  placeholder={t("e.g. celebrity gossip", "pl. sztárpletykák")}
                />
              </div>
              <p className="-mt-2 text-sm text-muted-foreground">
                {t(
                  "Separate phrases with commas. We’ll match the words you enter.",
                  "A kifejezéseket vesszővel válaszd el. A megadott szavakra keresünk."
                )}
              </p>
              <Languages value={prefs} change={change} />
              <Submit busy={busy} disabled={!selected.length && !custom.trim()}>
                {t("See recent coverage", "Friss hírek megtekintése")} <ArrowRight />
              </Submit>
            </form>
          </Step>
        )}
        {phase === "preview" && (
          <Step
            key="preview"
            title={
              count
                ? t(count + " recent " + (count === 1 ? "match" : "matches"), count + " friss találat")
                : t("No matches yet", "Még nincs találat")
            }
            intro={
              count < 5
                ? t(
                    "Coverage is light. Keep your choices or try a related topic. We only add what you choose.",
                    "Most kevés a hír. Megtarthatod a témáidat, vagy választhatsz másikat. Csak azt adjuk hozzá, amit jóváhagysz."
                  )
                : t(
                    "Fine-tune your picks with five headlines. Skip any of them or stop whenever you like.",
                    "Öt cím segítségével finomíthatod a válogatást. Bármelyiket kihagyhatod, és bármikor megállhatsz."
                  )
            }
          >
            {!!draft.examples?.length && (
              <ul className="divide-y border-y">
                {draft.examples.map((h) => (
                  <li className="py-3" key={h.url}>
                    <p className="text-sm text-muted-foreground">{h.publisher}</p>
                    <p lang={h.lang} className="mt-1 font-bold wrap-anywhere">
                      {h.title}
                    </p>
                  </li>
                ))}
              </ul>
            )}
            {!!draft.alternatives.length && (
              <div className="flex flex-wrap gap-2">
                {draft.alternatives.map((a) => (
                  <Button
                    key={a.name}
                    variant="outline"
                    className="min-h-11 rounded-full"
                    onClick={() => {
                      toggle(a.name)
                      edit()
                    }}
                  >
                    <Plus />
                    {a.name} · {a.count}
                  </Button>
                ))}
              </div>
            )}
            <div className="grid gap-2">
              {count > 0 && (
                <Submit busy={busy} onClick={() => send("begin")}>
                  {t("Try ", "Kipróbálom · ")}
                  {limit}
                  {t(limit === 1 ? " headline" : " headlines", " cím")}
                  <ArrowRight />
                </Submit>
              )}
              {finish}
              {back}
            </div>
          </Step>
        )}
        {phase === "headlines" && card && (
          <Step
            key="headlines"
            title={t("More like this?", "Jöhet több ilyen?")}
            intro={t(
              "Your reactions suggest priorities. You’ll decide what to save.",
              "A válaszaid alapján fontossági sorrendet javaslunk. Te döntöd el, mit mentsünk el."
            )}
          >
            <div aria-live="polite" aria-atomic="true" className="min-h-48 border-y py-5">
              <motion.div
                key={card.url}
                initial={reduce ? false : { opacity: 0, x: 8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.18 }}
              >
                <p className="mb-3 text-sm text-muted-foreground">
                  {draft.answered + 1} / {limit} · {card.publisher}
                </p>
                <h2
                  className="text-2xl leading-tight font-bold tracking-tight text-balance wrap-anywhere sm:text-3xl"
                  lang={card.lang}
                >
                  {card.title}
                </h2>
              </motion.div>
            </div>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(min(9rem,100%),1fr))] gap-3 sm:grid-cols-2">
              <Button
                className="h-auto min-h-12 whitespace-normal wrap-anywhere"
                disabled={busy}
                variant="outline"
                onClick={() => send("react", { vote: "less" })}
              >
                <ThumbsDown />
                {t("Less like this", "Kevesebb ilyet")}
              </Button>
              <Button
                className="h-auto min-h-12 whitespace-normal wrap-anywhere"
                disabled={busy}
                onClick={() => send("react", { vote: "more" })}
              >
                <ThumbsUp />
                {t("More like this", "Több ilyet")}
              </Button>
              <Button variant="ghost" disabled={busy} onClick={() => send("react", { vote: "skip" })}>
                {t("Skip", "Kihagyás")}
              </Button>
              <Button variant="ghost" disabled={busy} onClick={() => send("review")}>
                {t("Stop here", "Megállok")}
              </Button>
            </div>
          </Step>
        )}
        {phase === "more" && (
          <Step
            key="more"
            title={t("Ready to review?", "Átnézed a választásaidat?")}
            intro={t("You can try up to five more headlines first.", "Ha szeretnéd, még legfeljebb öt címet értékelhetsz.")}
          >
            <Submit busy={busy} onClick={() => send("more")}>
              {t("Show more headlines", "További címek")}
            </Submit>
            {finish}
          </Step>
        )}
        {phase === "review" && (
          <Step
            key="review"
            title={t("Your daily digest", "A napi válogatásod")}
            intro={t(
              "Check the suggested priorities. Open a topic to see its search terms.",
              "Nézd át a javasolt prioritásokat. A keresőszavakhoz nyisd meg a témát."
            )}
          >
            <div className="divide-y border-y">
              {draft.topics?.map((topic) => (
                <div key={topic.id} className="flex flex-wrap items-start justify-between gap-2 py-3">
                  <details className="min-w-[45%] flex-1">
                    <summary className="cursor-pointer py-2 font-semibold wrap-anywhere">{topic.name}</summary>
                    <p className="text-sm wrap-anywhere text-muted-foreground">{topic.keywords.join(", ")}</p>
                  </details>
                  {topic.kind === "interest" ? (
                    <NativeSelect
                      aria-label={topic.name}
                      value={weights[topic.id] ?? topic.weight}
                      onChange={(e) => setWeights({ ...weights, [topic.id]: Number(e.target.value) })}
                    >
                      <NativeSelectOption value="1">{t("Lower", "Alacsony")}</NativeSelectOption>
                      <NativeSelectOption value="2">{t("Normal", "Normál")}</NativeSelectOption>
                      <NativeSelectOption value="3">{t("Higher", "Magas")}</NativeSelectOption>
                    </NativeSelect>
                  ) : (
                    <span className="py-2 text-sm text-muted-foreground">{t("Excluded", "Kizárva")}</span>
                  )}
                </div>
              ))}
            </div>
            {back}
            <PreferencesList value={prefs} change={change} />
            <Submit
              busy={busy}
              onClick={() =>
                send("confirm", {
                  weights: Object.fromEntries(draft.topics!.map((topic) => [topic.id, weights[topic.id] ?? topic.weight])),
                  mail: prefs.mail,
                  podcast: prefs.podcast,
                  consent: prefs.consent,
                })
              }
            >
              {reader.ready
                ? t("Save my choices", "Választásaim mentése")
                : t("Prepare my first digest", "Kérem az első válogatást")}{" "}
              <ArrowRight />
            </Submit>
          </Step>
        )}
        {(failure || error) && (
          <p role="alert" className="mt-4 text-destructive">
            {failure || error}
          </p>
        )}
      </main>
    </>
  )
}
