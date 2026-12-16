import { useState } from "react"
import Learning from "./Learning"
import { MessageCircle } from "lucide-react"

import { useData, type Change, type Topic } from "@/api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"

const when = (at: string) =>
  new Date(`${at}Z`).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })

export default function Topics({ go }: { go: (path: string) => void }) {
  const [open, setOpen] = useState(false)
  const { data, loading, error } = useData<{ topics: Topic[]; history: Change[] }>("topics")
  const groups = new Map<string, Topic[]>() // not Object.groupBy: Safari before 17.4 lacks it
  for (const t of data?.topics ?? []) groups.set(t.category, [...(groups.get(t.category) ?? []), t])
  const byCategory = [...groups]

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Topics</h1>
          <p className="text-sm text-muted-foreground">What the digest looks for. Change it by chatting.</p>
        </div>
        <Button variant="outline" onClick={() => go("/chat")}>
          <MessageCircle />
          Change topics
        </Button>
      </div>

      <details className="border-y py-4" onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="cursor-pointer font-semibold">Learning from feedback</summary>
        {open && <Learning />}
      </details>
      {loading && <Skeleton className="h-48 w-full rounded-xl" aria-label="Loading" />}
      {error && <p className="text-muted-foreground">{error}</p>}
      {data && !byCategory.length && <p className="text-muted-foreground">No topics yet.</p>}

      <div className="grid gap-4 sm:grid-cols-2">
        {byCategory.map(([category, topics]) => (
          <Card key={category} className="gap-3">
            <CardHeader>
              <CardTitle>{category}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="grid gap-3">
                {topics.map((t) => (
                  <li key={t.id} className="grid gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{t.name}</span>
                      {t.kind === "not_interested" ? (
                        <Badge variant="destructive">Not interested</Badge>
                      ) : (
                        <Badge variant="secondary">Weight {t.weight}</Badge>
                      )}
                    </div>
                    <p className="text-sm break-words text-muted-foreground">{t.keywords.join(", ")}</p>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        ))}
      </div>

      {data && (
        <Card className="gap-3">
          <CardHeader>
            <CardTitle>Recent changes</CardTitle>
          </CardHeader>
          <CardContent>
            {!data.history.length && <p className="text-sm text-muted-foreground">None yet.</p>}
            <ul>
              {data.history.map((h, i) => (
                <li key={`${h.at}-${i}`}>
                  {i > 0 && <Separator className="my-2" />}
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <Badge variant="outline">{h.action}</Badge>
                    <span className={h.undone ? "line-through text-muted-foreground" : ""}>{h.topic_id}</span>
                    {h.undone && <Badge variant="secondary">undone</Badge>}
                    <span className="ml-auto text-xs text-muted-foreground">{when(h.at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
