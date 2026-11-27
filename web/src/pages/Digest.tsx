import { ExternalLink, Headphones, MessageCircle, Newspaper, ThumbsDown, ThumbsUp } from "lucide-react"
import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData, type Digest, type Item, type Rating, type Ratings } from "@/api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Skeleton } from "@/components/ui/skeleton"

type One = { day: string; digest: Digest; feedback?: Ratings }
type List = { days: string[]; latest: One | null }

export const longDate = (day: string) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })

const shortDate = (day: string) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" })

const isWebUrl = (url: string) => /^https?:\/\//i.test(url)

export default function DigestPage({ day, go }: { day?: string; go: (path: string) => void }) {
  const list = useData<List>("digests")
  const one = useData<One>(day ? `digests/${day}` : null)
  const shown = day ? one.data : list.data?.latest
  const loading = list.loading || one.loading
  const error = list.error ?? one.error
  const signedOut = useContext(SignedOutContext)
  const [rated, setRated] = useState<Record<string, Rating | undefined>>({}) // this visit's changes, by "day#item"
  const [rateError, setRateError] = useState("")

  async function rate(day: string, item: number, rating: Rating, before?: Rating) {
    const key = `${day}#${item}`
    setRated((r) => ({ ...r, [key]: rating })) // optimistic; put back on failure
    setRateError("")
    try {
      await api("feedback", { day, item, rating })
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
  const current = day ?? days[0]
  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm text-muted-foreground">{current && current === days[0] ? "Latest digest" : "Digest"}</p>
          <h1 className="text-2xl font-semibold tracking-tight">{current ? longDate(current) : <Skeleton className="h-8 w-64" />}</h1>
        </div>
        {days.length > 1 && (
          <div className="grid gap-1.5">
            <Label htmlFor="day" className="text-xs text-muted-foreground">
              Earlier digests
            </Label>
            <NativeSelect
              id="day"
              value={days.includes(current ?? "") ? current : ""}
              onChange={(e) => go(e.target.value === days[0] ? "/" : `/digest/${e.target.value}`)}
            >
              {!days.includes(current ?? "") && <NativeSelectOption value="">Pick a day</NativeSelectOption>}
              {days.map((d) => (
                <NativeSelectOption key={d} value={d}>
                  {shortDate(d)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
        )}
      </div>

      {loading && <Skeletons />}
      {!loading && error && <p className="text-muted-foreground">{error}</p>}
      {!loading && !error && shown && (
        <>
          {shown.digest.audio_url && (
            <div className="grid gap-2 rounded-xl border bg-card p-3">
              <div className="flex items-center gap-3">
                <Headphones className="size-5 shrink-0 text-muted-foreground" aria-hidden />
                <audio controls preload="none" src={shown.digest.audio_url} aria-label="Listen to this digest" className="h-10 w-full" />
              </div>
              {!!shown.digest.audio_stories?.length && (
                <p className="text-sm text-muted-foreground">
                  <span className="font-medium">Deep dive: </span>
                  {shown.digest.audio_stories.join(" · ")}
                </p>
              )}
            </div>
          )}
          {shown.digest.intro && <p className="text-pretty leading-relaxed text-muted-foreground">{shown.digest.intro}</p>}
          {rateError && (
            <p role="alert" className="text-sm text-destructive">
              {rateError}
            </p>
          )}
          <ol className="grid gap-4">
            {shown.digest.items.map((item, i) => {
              const key = `${shown.day}#${i}`
              const rating = key in rated ? rated[key] : shown.feedback?.[String(i)]
              return (
                <ItemCard
                  key={`${item.url}-${i}`}
                  item={item}
                  n={i + 1}
                  lead={i === 0}
                  rating={rating}
                  onRate={(r) => r !== rating && rate(shown.day, i, r, rating)}
                />
              )
            })}
          </ol>
        </>
      )}
    </div>
  )
}

type CardProps = { item: Item; n: number; lead?: boolean; rating?: Rating; onRate: (r: Rating) => void }

// The story's picture (specs/012-article-pictures): a banner on the first story, a thumbnail beside the title on
// the others, nothing when there is none or it fails to load. Decorative, so empty alt text.
function ItemCard({ item, n, lead, rating, onRate }: CardProps) {
  const [broken, setBroken] = useState(false)
  const picture = item.image && !broken && (
    <img
      src={item.image}
      alt=""
      loading="lazy"
      onError={() => setBroken(true)}
      className={lead ? "aspect-[2/1] w-full object-cover" : "aspect-video w-full rounded-lg object-cover sm:w-44 sm:shrink-0"}
    />
  )
  const thumb = picture && !lead
  return (
    <li>
      <Card className={picture && lead ? "gap-3 overflow-hidden pt-0" : "gap-3"}>
        {lead && picture}
        <div className={thumb ? "flex flex-col-reverse gap-3 px-6 sm:flex-row sm:items-start" : "contents"}>
          <CardHeader className={thumb ? "flex-1 px-0" : undefined}>
            <CardDescription className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs">{String(n).padStart(2, "0")}</span>
              {item.source && <span>{item.source}</span>}
              {item.topic && <Badge variant="secondary">{item.topic}</Badge>}
            </CardDescription>
            <CardTitle className="text-lg leading-snug">
              {isWebUrl(item.url) ? (
                <a href={item.url} target="_blank" rel="noopener noreferrer" className="group hover:underline">
                  {item.title}
                  <ExternalLink className="ml-1 inline size-4 align-[-2px] text-muted-foreground group-hover:text-foreground" />
                </a>
              ) : (
                item.title
              )}
            </CardTitle>
          </CardHeader>
          {thumb && picture}
        </div>
        <CardContent className="grid gap-2">
          <p className="leading-relaxed">{item.summary}</p>
          <p className="text-sm text-muted-foreground">
            <span className="font-medium">Why: </span>
            {item.reason}
          </p>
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
                size="sm"
                aria-pressed={rating === value}
                onClick={() => onRate(value)}
              >
                <Icon className={rating === value ? "fill-current" : undefined} />
                {label}
              </Button>
            ))}
          </div>
        </CardContent>
      </Card>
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
