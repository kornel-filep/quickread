import { useText } from "@/lib/language"
import { useState } from "react"
import Learning from "./Learning"
import { MessageCircle } from "lucide-react"

import { useData, type Change, type Topic } from "@/api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"

const when = (at: string,locale:string) =>
  new Date(`${at}Z`).toLocaleString(locale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })

export default function Topics({ go }: { go: (path: string) => void }) {
  const tr = useText()
  const actions:Record<string,string> = {add:"hozzáadás",update:"módosítás",remove:"eltávolítás",undo:"visszavonás"}
  const [open, setOpen] = useState(false)
  const { data, loading, error } = useData<{ topics: Topic[]; history: Change[] }>("topics")
  const groups = new Map<string, Topic[]>() // not Object.groupBy: Safari before 17.4 lacks it
  for (const t of data?.topics ?? []) groups.set(t.category, [...(groups.get(t.category) ?? []), t])
  const byCategory = [...groups]

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{tr("Topics","Témák")}</h1>
          <p className="text-sm text-muted-foreground">{tr("What the digest looks for. Change it by chatting.","Ezeket a témákat keressük. A csevegésben módosíthatod a listát.")}</p>
        </div>
        <Button variant="outline" onClick={() => go("/chat")}>
          <MessageCircle />
          {tr("Change topics","Témák módosítása")}
        </Button>
      </div>

      <details className="border-y py-4" onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="cursor-pointer font-semibold">{tr("Learning from feedback","Tanulás a visszajelzésekből")}</summary>
        {open && <Learning />}
      </details>
      {loading && <Skeleton className="h-48 w-full rounded-xl" aria-label={tr("Loading","Betöltés")} />}
      {error && <p className="text-muted-foreground">{error}</p>}
      {data && !byCategory.length && <p className="text-muted-foreground">{tr("No topics yet.","Még nincsenek témák.")}</p>}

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
                        <Badge variant="destructive">{tr("Not interested","Nem érdekel")}</Badge>
                      ) : (
                        <Badge variant="secondary">{tr("Weight","Súly")} {t.weight}</Badge>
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
            <CardTitle>{tr("Recent changes","Legutóbbi változások")}</CardTitle>
          </CardHeader>
          <CardContent>
            {!data.history.length && <p className="text-sm text-muted-foreground">{tr("None yet.","Még nincs változás.")}</p>}
            <ul>
              {data.history.map((h, i) => (
                <li key={`${h.at}-${i}`}>
                  {i > 0 && <Separator className="my-2" />}
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <Badge variant="outline">{tr(h.action,actions[h.action]??h.action)}</Badge>
                    <span className={h.undone ? "line-through text-muted-foreground" : ""}>{h.topic_id}</span>
                    {h.undone && <Badge variant="secondary">{tr("undone","visszavonva")}</Badge>}
                    <span className="ml-auto text-xs text-muted-foreground">{when(h.at,tr("en-GB","hu-HU"))}</span>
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
