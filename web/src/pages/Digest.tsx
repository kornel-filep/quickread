import { ExternalLink, Headphones, MessageCircle, Newspaper } from "lucide-react"

import { useData, type Digest, type Item } from "@/api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Skeleton } from "@/components/ui/skeleton"

type List = { days: string[]; latest: { day: string; digest: Digest } | null }
type One = { day: string; digest: Digest }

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
            <div className="flex items-center gap-3 rounded-xl border bg-card p-3">
              <Headphones className="size-5 shrink-0 text-muted-foreground" aria-hidden />
              <audio controls preload="none" src={shown.digest.audio_url} aria-label="Listen to this digest" className="h-10 w-full" />
            </div>
          )}
          {shown.digest.intro && <p className="text-pretty leading-relaxed text-muted-foreground">{shown.digest.intro}</p>}
          <ol className="grid gap-4">
            {shown.digest.items.map((item, i) => (
              <ItemCard key={`${item.url}-${i}`} item={item} n={i + 1} />
            ))}
          </ol>
        </>
      )}
    </div>
  )
}

function ItemCard({ item, n }: { item: Item; n: number }) {
  return (
    <li>
      <Card className="gap-3">
        <CardHeader>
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
        <CardContent className="grid gap-2">
          <p className="leading-relaxed">{item.summary}</p>
          <p className="text-sm text-muted-foreground">
            <span className="font-medium">Why: </span>
            {item.reason}
          </p>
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
