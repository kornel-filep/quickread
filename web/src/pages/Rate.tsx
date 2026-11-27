import { Newspaper, ThumbsDown, ThumbsUp } from "lucide-react"
import { useEffect, useState } from "react"

import { api, type Rating } from "@/api"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Spinner } from "@/components/ui/spinner"

export type RateLink = { day: string; item: number; rating: Rating; sig: string }

/** /rate/{day}/{item}/{rating}/{sig} from the digest email: no sign-in; only this script's POST saves (a GET does not). */
export function parseRateLink(path: string): RateLink | null {
  const m = path.match(/^\/rate\/(\d{4}-\d{2}-\d{2})\/(\d{1,2})\/(up|down)\/([0-9a-f]{32})$/)
  return m ? { day: m[1], item: Number(m[2]), rating: m[3] as Rating, sig: m[4] } : null
}

export default function Rate({ link, go }: { link: RateLink; go: (path: string) => void }) {
  const [state, setState] = useState<{ title?: string; error?: string }>({})
  useEffect(() => {
    let live = true
    api<{ title: string }>("rate", link).then(
      (r) => live && setState({ title: r.title }),
      (e: Error) => live && setState({ error: e.message })
    )
    return () => {
      live = false
    }
  }, [link])

  const Icon = link.rating === "up" ? ThumbsUp : ThumbsDown
  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 p-4">
      <ThemeToggle className="fixed top-3 right-3" />
      <Card className="w-full max-w-sm">
        <CardHeader className="items-center text-center">
          <span className="mx-auto mb-2 flex size-11 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <Newspaper className="size-5" />
          </span>
          <CardTitle className="text-xl">
            {state.title ? (
              <span className="inline-flex items-center gap-2">
                <Icon className="size-5" />
                Saved: {link.rating === "up" ? "useful" : "not for me"}
              </span>
            ) : state.error ? (
              "Rating not saved"
            ) : (
              "Saving your rating…"
            )}
          </CardTitle>
          <CardDescription>{state.title ?? state.error ?? <Spinner className="mx-auto" />}</CardDescription>
        </CardHeader>
        {(state.title || state.error) && (
          <CardContent className="flex justify-center">
            <Button variant="outline" onClick={() => go(`/digest/${link.day}`)}>
              Open the digest
            </Button>
          </CardContent>
        )}
      </Card>
    </main>
  )
}
