import { ChevronDown, Headphones, MessageCircle, Newspaper, ThumbsDown, ThumbsUp, X } from "lucide-react"
import { useContext, useRef, useState } from "react"
import { createPortal } from "react-dom"

import { api, SignedOut, SignedOutContext, useData, type Digest, type Item, type Rating, type Ratings } from "@/api"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { StoryControls } from "@/pages/Following"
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
type List = { days: string[]; latest: One | null }

export const longDate = (day: string) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })

const shortDate = (day: string) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" })

const isWebUrl = (url: string) => /^https?:\/\//i.test(url)

export default function DigestPage({ archive, day, go }: { archive: HTMLDivElement | null; day?: string; go: (path: string) => void }) {
  const list = useData<List>("digests")
  const one = useData<One>(day ? `digests/${day}` : null)
  const shown = day ? one.data : list.data?.latest
  const loading = list.loading || one.loading
  const error = list.error ?? one.error
  const signedOut = useContext(SignedOutContext)
  const [rated, setRated] = useState<Record<string, Vote>>({}) // this visit's changes, by "day#item"
  const [rateError, setRateError] = useState("")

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
      else setRateError(`Rating not saved: ${(e as Error).message}`)
    }
  }

  if (!loading && !error && !list.data?.days.length) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <Newspaper />
          </EmptyMedia>
          <EmptyTitle>No digest yet</EmptyTitle>
          <EmptyDescription>Tell the topics assistant what you care about. The first digest arrives tomorrow morning.</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button onClick={() => go("/chat")}>
            <MessageCircle />
            Open chat
          </Button>
        </EmptyContent>
      </Empty>
    )
  }

  const days = list.data?.days ?? []
  return (
    <>
      {archive && days.length > 1 && createPortal(
        <NativeSelect aria-label="Earlier digests" className="border-0 font-medium shadow-none dark:bg-transparent"
          value="" onChange={(e) => go(e.target.value === days[0] ? "/" : `/digest/${e.target.value}`)}>
          <NativeSelectOption value="" disabled>Earlier digests</NativeSelectOption>
          {days.map((d) => (
            <NativeSelectOption key={d} value={d}>{shortDate(d)}</NativeSelectOption>
          ))}
        </NativeSelect>, archive)}
      {loading && <Skeletons />}
      {!loading && error && <p className="text-muted-foreground">{error}</p>}
      {!loading && !error && shown && (
        <DigestContent key={shown.day} digest={shown.digest} day={shown.day} latest={shown.day === days[0]} rateError={rateError}>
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

function DigestContent({ digest, day, latest, rateError, children }: {
  digest: Digest
  day: string
  latest: boolean
  rateError: string
  children: (item: Item, index: number, lead: boolean) => React.ReactNode
}) {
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
          {latest && <p className="text-sm font-medium text-muted-foreground">{longDate(day)}</p>}
          <h1 className="text-2xl font-extrabold tracking-tight lg:text-4xl">
            {latest ? `Good ${greeting}, Kornel.` : longDate(day)}
          </h1>
          <p aria-live="polite" className="mt-1 text-sm text-muted-foreground">
            {visible.length} {visible.length === 1 ? "story" : "stories"} · {Math.ceil(words / 200)} min read
          </p>
          {digest.intro && <p className="mt-2 max-w-prose text-pretty">{digest.intro}</p>}
        </div>
        {digest.audio_url && <Player url={digest.audio_url} stories={digest.audio_stories} />}
      </div>
      {topics.size > 0 && (
        <div className="mt-2 flex gap-6 overflow-x-auto" role="group" aria-label="Filter by topic">
          {["", ...topics].map((name) => (
            <button type="button" key={name} onClick={() => setTopic(name)} aria-pressed={name === topic}
              className="min-h-11 shrink-0 cursor-pointer border-b-2 border-transparent px-1 text-sm font-semibold text-muted-foreground outline-offset-[-3px] hover:text-foreground aria-pressed:border-foreground aria-pressed:text-foreground">
              {name || "All"}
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
  const player = useRef<HTMLAudioElement>(null)
  const [active, setActive] = useState(false)
  const [failed, setFailed] = useState(false)
  return (
    <div className="flex flex-wrap items-center gap-2 lg:max-w-sm lg:shrink-0 lg:justify-end">
      <Button variant="outline" className="rounded-full font-semibold" onClick={() => {
        setActive(true)
        player.current?.play().catch(() => setFailed(true))
      }}>
        <Headphones /> Listen to {stories?.length ? "deep dive" : "full digest"}
      </Button>
      {!!stories?.length && (
        <details className="text-sm text-muted-foreground">
          <summary className="cursor-pointer">In this episode</summary>
          <p>{stories.join(" · ")}</p>
        </details>
      )}
      <div className={active ? "fixed inset-x-3 bottom-3 z-20 mx-auto max-w-lg rounded-2xl border bg-card p-2 shadow-lg" : "hidden"}>
        {failed && <p role="alert">Could not play audio.</p>}
        <div className="flex items-center gap-1">
          <audio ref={player} controls preload="none" src={url} aria-label="Listen to this digest"
            onPlaying={() => setFailed(false)} onEnded={() => setActive(false)} className="h-11 min-w-0 flex-1" />
          <Button variant="ghost" size="icon" aria-label="Close player" onClick={() => {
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
            <a href={item.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{item.title}</a>
          ) : item.title}
        </h2>
        <p className={lead ? "mt-3 max-w-prose lg:text-lg" : "mt-2 max-lg:clear-both"}>{item.summary}</p>
        <StoryControls item={item} day={day} index={n - 1} />
        <div className="clear-both flex items-start justify-between gap-2 pt-2">
          <details className="min-w-0">
            <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1 text-sm font-semibold [&::-webkit-details-marker]:hidden in-open:[&>svg]:rotate-180">
              <ChevronDown className="size-4 shrink-0" /> Why this matters
            </summary>
            <p className="max-w-prose text-sm text-muted-foreground">{item.reason}</p>
          </details>
          <div className="flex gap-1" role="group" aria-label={`Rate story ${n}`}>
            {(
              [
                ["up", "Useful", ThumbsUp],
                ["down", "Not for me", ThumbsDown],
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
            <NativeSelect aria-label={`Reason for rating story ${n}`} value={reason ?? ""} disabled={saving}
              onChange={(e) => onRate({ rating, reason: e.target.value })}>
              <NativeSelectOption value="" disabled>Optional reason</NativeSelectOption>
              {Object.entries(reasons[rating]).map(([code, label]) => (
                <NativeSelectOption key={code} value={code}>{label}</NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
        )}
      </div>
    </li>
  )
}

function Skeletons() {
  return (
    <div className="grid gap-4" aria-label="Loading">
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-36 w-full rounded-xl" />
      ))}
    </div>
  )
}
