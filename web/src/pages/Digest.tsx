import { ChevronDown, Headphones, MessageCircle, Newspaper, ThumbsDown, ThumbsUp, X } from "lucide-react"
import { useContext, useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"

import { api, SignedOut, SignedOutContext, useData, type Digest, type Reader, type Item, type Rating, type Ratings } from "@/api"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { StoryControls } from "@/pages/Following"
import { Spinner } from "@/components/ui/spinner"
import { useText } from "@/lib/language"
import { Skeleton } from "@/components/ui/skeleton"

type One = { day: string; digest: Digest; feedback?: Ratings; reasons?: Record<string, string> }
type Vote = { rating?: Rating; reason?: string; saving?: boolean }
const reasons = {
  up: {
    interested: "Interested in this subject", learned_something: "Learned something new", good_depth: "Good technical depth",
    practical: "Useful in practice", trustworthy_source: "Trustworthy source",
  },
  down: {
    not_interested: "Not interested in this subject", already_knew: "Already knew this", too_shallow: "Too shallow",
    irrelevant: "Not relevant to me", poor_source: "Poor source", too_much_coverage: "Too much coverage", inaccurate: "Inaccurate or misleading",
  },
}
const magyarReasons:Record<string,string> = {
  interested:"Érdekel a téma",learned_something:"Újat tanultam",good_depth:"Kellően részletes",practical:"Hasznos a gyakorlatban",trustworthy_source:"Megbízható forrás",
  not_interested:"Nem érdekel a téma",already_knew:"Már tudtam",too_shallow:"Túl felületes",irrelevant:"Számomra nem fontos",poor_source:"Gyenge forrás",too_much_coverage:"Túl sok hír erről",inaccurate:"Pontatlan vagy félrevezető",
}
type List = { preparing?:boolean; days: string[]; latest: One | null }

export const longDate = (day: string,locale="en-GB") =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString(locale, { timeZone:"UTC",weekday: "long", day: "numeric", month: "long", year: "numeric" })

const shortDate = (day: string,locale="en-GB") =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString(locale, { timeZone:"UTC",weekday: "short", day: "numeric", month: "short", year: "numeric" })

const isWebUrl = (url: string) => /^https?:\/\//i.test(url)

export default function DigestPage({ archive, day, go, reader }: { reader:Reader; archive: HTMLDivElement | null; day?: string; go: (path: string) => void }) {
  const t=useText()
  const locale=t("en-GB","hu-HU")
  const list = useData<List>("digests")
  const [fresh,setFresh]=useState<List>()
  const issues=fresh??list.data
  const one = useData<One>(day ? `digests/${day}` : null)
  const shown = day ? one.data : issues?.latest
  const loading = list.loading || one.loading
  const error = list.error ?? one.error
  const signedOut = useContext(SignedOutContext)
  const [rated, setRated] = useState<Record<string, Vote>>({}) // this visit's changes, by "day#item"
  const [rateError, setRateError] = useState("")

  useEffect(()=>{
    if(!issues?.preparing || day) return
    let live=true
    const id=window.setInterval(async()=>{
      try {
        const current=await api<List>("digests")
        if(live && !current.preparing) setFresh(current)
      } catch(e) { if(live && e instanceof SignedOut) signedOut() }
    },5000)
    return ()=>{live=false;window.clearInterval(id)}
  },[issues,day,signedOut])

  async function rate(day: string, item: number, before: Vote, vote: Vote) {
    const key = `${day}#${item}`
    setRated((r) => ({ ...r, [key]: { ...vote, saving: true } })) // optimistic; put back on failure
    setRateError("")
    try {
      await api("feedback", { day, item, rating: vote.rating ?? null, reason: vote.reason })
      setRated((r) => ({ ...r, [key]: vote }))
    } catch (e) {
      setRated((r) => ({ ...r, [key]: before }))
      if (e instanceof SignedOut) signedOut()
      else setRateError(t("Rating not saved: ","Nem sikerült menteni az értékelést: ")+(e as Error).message)
    }
  }

  if(issues?.preparing && !day) return <Preparing retry={reader.retry}/>
  if (!loading && !error && !issues?.days.length) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <Newspaper />
          </EmptyMedia>
          <EmptyTitle>{t("No digest yet","Még nincs válogatás")}</EmptyTitle>
          <EmptyDescription>{t("Tell the topics assistant what you’d like to read.", "Írd meg az asszisztensnek, miről olvasnál szívesen.")}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button onClick={() => go("/chat")}>
            <MessageCircle />
            {t("Open chat","Csevegés megnyitása")}
          </Button>
        </EmptyContent>
      </Empty>
    )
  }

  const days = issues?.days ?? []
  return (
    <>
      {archive && days.length > 1 && createPortal(
        <NativeSelect aria-label={t("Earlier digests","Korábbi válogatások")} className="border-0 font-medium shadow-none dark:bg-transparent"
          value="" onChange={(e) => go(e.target.value === days[0] ? "/" : `/digest/${e.target.value}`)}>
          <NativeSelectOption value="" disabled>{t("Earlier digests","Korábbi válogatások")}</NativeSelectOption>
          {days.map((d) => (
            <NativeSelectOption key={d} value={d}>{shortDate(d,locale)}</NativeSelectOption>
          ))}
        </NativeSelect>, archive)}
      {loading && <Skeletons />}
      {!loading && error && <p className="text-muted-foreground">{error}</p>}
      {!loading && !error && shown && (
        <DigestContent name={reader.name} key={shown.day} digest={shown.digest} day={shown.day} latest={shown.day === days[0]} rateError={rateError}>
          {(item, i, lead) => {
            const key = `${shown.day}#${i}`
            const vote = rated[key] ?? { rating: shown.feedback?.[i], reason: shown.reasons?.[i] }
            return (
              <ItemCard key={key} day={shown.day} item={item} n={i + 1} lead={lead} vote={vote}
                onRate={(next) => rate(shown.day, i, vote, next)} />
            )
          }}
        </DigestContent>
      )}
    </>
  )
}

function DigestContent({ digest, day, latest, name, rateError, children }: {
  name:string
  digest: Digest
  day: string
  latest: boolean
  rateError: string
  children: (item: Item, index: number, lead: boolean) => React.ReactNode
}) {
  const t=useText()
  const locale=t("en-GB","hu-HU")
  const [topic, setTopic] = useState("")
  const topics = new Set(digest.items.flatMap((item) => item.topic ? [item.topic] : []))
  const visible = digest.items.map((item, i) => ({ item, i })).filter(({ item }) => !topic || item.topic === topic)
  const words = visible.reduce((n, { item }) => n + item.summary.trim().split(/\s+/).length, 0)
  const [hour] = useState(() => new Date().getHours())
  const greeting = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening"

  return (
    <div className="wrap-anywhere has-[audio]:pb-28">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          {latest && <p className="text-sm font-medium text-muted-foreground">{longDate(day,locale)}</p>}
          <h1 className="text-2xl font-extrabold tracking-tight lg:text-4xl">
            {latest ? t(`Good ${greeting}, ${name}.`, `${hour<12?"Jó reggelt":hour<18?"Jó napot":"Jó estét"}, ${name}!`) : longDate(day,locale)}
          </h1>
          <p aria-live="polite" className="mt-1 text-sm text-muted-foreground">
            {visible.length} {t(visible.length === 1 ? "story" : "stories","hír")} · {Math.ceil(words / 200)} {t("min read","perc")}
          </p>
          {digest.intro && <p lang={digest.language} className="mt-2 max-w-prose text-pretty">{digest.intro}</p>}
        </div>
        {digest.audio_url && <Player url={digest.audio_url} stories={digest.audio_stories} />}
      </div>
      {topics.size > 0 && (
        <div className="mt-2 flex gap-6 overflow-x-auto" role="group" aria-label={t("Filter by topic","Szűrés téma szerint")}>
          {["", ...topics].map((name) => (
            <button type="button" key={name} onClick={() => setTopic(name)} aria-pressed={name === topic}
              className="min-h-11 shrink-0 cursor-pointer border-b-2 border-transparent px-1 text-sm font-semibold text-muted-foreground outline-offset-[-3px] hover:text-foreground aria-pressed:border-foreground aria-pressed:text-foreground">
              {name || t("All","Mind")}
            </button>
          ))}
        </div>
      )}
      {rateError && <p role="alert" className="sticky top-14 z-10 bg-background py-2 text-destructive">{rateError}</p>}
      <ol className="grid gap-x-8 lg:grid-cols-2 min-[1800px]:grid-cols-3">
        {visible.map(({ item, i }) => children(item, i, !topic && i === 0))}
      </ol>
    </div>
  )
}

function Player({ url, stories }: { url: string; stories?: string[] }) {
  const t=useText()
  const player = useRef<HTMLAudioElement>(null)
  const [active, setActive] = useState(false)
  const [failed, setFailed] = useState(false)
  return (
    <div className="flex flex-wrap items-center gap-2 lg:max-w-sm lg:shrink-0 lg:justify-end">
      <Button variant="outline" className="rounded-full font-semibold" onClick={() => {
        setActive(true)
        player.current?.play().catch(() => setFailed(true))
      }}>
        <Headphones /> {t(stories?.length?"Listen to deep dive":"Listen to full digest",stories?.length?"Angol podcast":"Angol felolvasás")}
      </Button>
      {!!stories?.length && (
        <details className="text-sm text-muted-foreground">
          <summary className="cursor-pointer">{t("In this episode","Az epizód tartalma")}</summary>
          <p>{stories.join(" · ")}</p>
        </details>
      )}
      <div className={active ? "fixed inset-x-3 bottom-3 z-20 mx-auto max-w-lg rounded-2xl border bg-card p-2 shadow-lg" : "hidden"}>
        {failed && <p role="alert">{t("Could not play audio.","Nem sikerült lejátszani a hanganyagot.")}</p>}
        <div className="flex items-center gap-1">
          <audio ref={player} controls preload="none" src={url} aria-label={t("Listen to this digest","A válogatás meghallgatása")}
            onPlaying={() => setFailed(false)} onEnded={() => setActive(false)} className="h-11 min-w-0 flex-1" />
          <Button variant="ghost" size="icon" aria-label={t("Close player","Lejátszó bezárása")} onClick={() => {
            player.current?.pause()
            setActive(false)
          }}>
            <X />
          </Button>
        </div>
      </div>
    </div>
  )
}

type CardProps = { day: string; item: Item; n: number; lead?: boolean; vote: Vote; onRate: (vote: Vote) => void }

// The story's picture (specs/012-article-pictures): a banner on the first story, a thumbnail beside the title on
// the others, nothing when there is none or it fails to load. Decorative, so empty alt text.
function ItemCard({ day, item, n, lead, vote: { rating, reason, saving }, onRate }: CardProps) {
  const t=useText()
  const [broken, setBroken] = useState(false)
  const picture = item.image && !broken && (
    <img
      src={item.image}
      alt=""
      loading={lead ? "eager" : "lazy"}
      onError={() => setBroken(true)}
      className={lead ? "mb-3 aspect-[2/1] w-full rounded-lg object-cover lg:mb-0 lg:w-[53%]" : "float-left mr-4 mb-2 aspect-[4/3] w-1/3 rounded-lg object-cover lg:aspect-video"}
    />
  )
  return (
    <li className={lead ? "col-span-full border-t py-5 lg:flex lg:items-center lg:gap-8" : "border-t py-5"}>
      {lead && picture}
      <div className="min-w-0 flex-1">
        {!lead && picture}
        <p className="mb-1 text-sm font-medium text-muted-foreground">
          {item.source && <span>{item.source}</span>}{item.source && item.topic && " · "}{item.topic}
        </p>
        <h2 className={lead ? "max-w-[35ch] text-3xl leading-tight font-extrabold tracking-tight lg:text-[clamp(2rem,3.5vw,4rem)] lg:leading-[1.08]" : "text-xl leading-tight font-bold tracking-tight lg:text-2xl"}>
          {isWebUrl(item.url) ? (
            <a href={item.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{item.headline ?? item.title}</a>
          ) : item.headline ?? item.title}
        </h2>
        <p className={lead ? "mt-3 max-w-prose lg:text-lg" : "mt-2 max-lg:clear-both"}>{item.summary}</p>
        <StoryControls item={item} day={day} index={n - 1} />
        <div className="clear-both flex items-start justify-between gap-2 pt-2">
          <details className="min-w-0">
            <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1 text-sm font-semibold [&::-webkit-details-marker]:hidden in-open:[&>svg]:rotate-180">
              <ChevronDown className="size-4 shrink-0" /> {t("Why this matters","Miért érdekes?")}
            </summary>
            <p className="max-w-prose text-sm text-muted-foreground">{item.reason}</p>
          </details>
          <div className="flex gap-1" role="group" aria-label={t(`Rate story ${n}`,`${n}. hír értékelése`)}>
            {(
              [
                ["up", t("Useful","Hasznos"), ThumbsUp],
                ["down", t("Not for me","Nem érdekel"), ThumbsDown],
              ] as const
            ).map(([value, label, Icon]) => (
              <Button
                key={value}
                variant={rating === value ? "secondary" : "ghost"}
                size="icon-lg"
                aria-label={label}
                aria-pressed={rating === value}
                disabled={saving}
                onClick={() => onRate(value === rating ? {} : { rating: value })}
              >
                <Icon className={rating === value ? "fill-current" : undefined} />
              </Button>
            ))}
          </div>
        </div>
        {rating && (
          <div className="flex justify-end pt-1">
            <NativeSelect aria-label={t(`Reason for rating story ${n}`,`${n}. hír értékelésének oka`)} value={reason ?? ""} disabled={saving}
              onChange={(e) => onRate({ rating, reason: e.target.value })}>
              <NativeSelectOption value="" disabled>{t("Optional reason","Indoklás (nem kötelező)")}</NativeSelectOption>
              {Object.entries(reasons[rating]).map(([code, label]) => (
                <NativeSelectOption key={code} value={code}>{t(label,magyarReasons[code])}</NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
        )}
      </div>
    </li>
  )
}

function Skeletons() {
  const t=useText()
  return (
    <div className="grid gap-4" aria-label={t("Loading","Betöltés")}>
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-36 w-full rounded-xl" />
      ))}
    </div>
  )
}

function Preparing({ retry }: {retry?:boolean}) {
  const t=useText()
  const signedOut=useContext(SignedOutContext)
  const [delayed,setDelayed]=useState(!!retry)
  const [error,setError]=useState("")
  useEffect(()=>{
    if(delayed) return
    const id=window.setTimeout(()=>setDelayed(true),90000)
    return ()=>window.clearTimeout(id)
  },[delayed])
  return <section className="mx-auto grid max-w-lg gap-5 py-16 text-center" role="status">
    {!delayed && <Spinner className="mx-auto size-7"/>}
    <h1 className="text-3xl font-extrabold tracking-tight">{delayed?t("Your digest isn’t ready yet","Még nem készült el a válogatásod"):t("Preparing your digest","Készül a válogatásod")}</h1>
    <p className="text-muted-foreground">{t("Your preferences are saved. The digest will appear here automatically. You can also come back later.","A beállításaidat elmentettük. A válogatásod automatikusan megjelenik itt. Később is visszatérhetsz.")}</p>
    {delayed && <Button onClick={async()=>{
      try {const result=await api<Reader>("calibration",{action:"retry"}); setError(""); setDelayed(!!result.retry)}
      catch(e) { if(e instanceof SignedOut) signedOut(); else setError((e as Error).message) }
    }}>{t("Try again","Újrapróbálkozás")}</Button>}
    {error && <p role="alert">{error}</p>}
  </section>
}
