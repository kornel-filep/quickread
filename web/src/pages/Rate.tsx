import { Newspaper, ThumbsDown, ThumbsUp } from "lucide-react"
import { useContext, useEffect, useState } from "react"

import { api, SignedOut, SignedOutContext, type Rating, type Reader } from "@/api"
import { useText } from "@/lib/language"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Spinner } from "@/components/ui/spinner"

export type RateLink = { day: string; item: number; rating: Rating; sig: string }

/** /rate/{day}/{item}/{rating}/{sig} from the digest email. Require the current reader and a signed POST. */
export function parseRateLink(path: string): RateLink | null {
  const m = path.match(/^\/rate\/(\d{4}-\d{2}-\d{2})\/(\d{1,2})\/(up|down)\/([0-9a-f]{32})$/)
  return m ? { day: m[1], item: Number(m[2]), rating: m[3] as Rating, sig: m[4] } : null
}

export default function Rate({ link, go }: { link: RateLink; go: (path: string) => void }) {
  const t = useText()
  const signedOut = useContext(SignedOutContext)
  const [state, setState] = useState<{ title?: string; error?: string }>({})
  useEffect(() => {
    let live = true
    api<{ title: string }>("rate", link).then(
      (r) => live && setState({ title: r.title }),
      (e: Error) => { if (live) { if(e instanceof SignedOut) signedOut(); else setState({ error: e.message }) } }
    )
    return () => {
      live = false
    }
  }, [link, signedOut])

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
                {link.rating === "up" ? t("Saved: useful","Mentve: hasznos") : t("Saved: not for me","Mentve: nem érdekel")}
              </span>
            ) : state.error ? (
              t("Rating not saved","Nem sikerült menteni az értékelést")
            ) : (
              t("Saving your rating…","Értékelés mentése…")
            )}
          </CardTitle>
          <CardDescription>{state.title ?? state.error ?? <Spinner className="mx-auto" />}</CardDescription>
        </CardHeader>
        {(state.title || state.error) && (
          <CardContent className="flex justify-center">
            <Button variant="outline" onClick={() => go(`/digest/${link.day}`)}>
              {t("Open the digest","A válogatás megnyitása")}
            </Button>
          </CardContent>
        )}
      </Card>
    </main>
  )
}

export function Unsubscribe({ sig, save, go }: { sig: string; save: (account: Reader) => void; go: (path: string) => void }) {
  const t = useText()
  const signedOut = useContext(SignedOutContext)
  const [error,setError] = useState("")
  const [done,setDone] = useState(false)
  return <div className="mx-auto grid max-w-md gap-5 py-10">
    <h1 className="text-2xl font-bold">{done ? t("Daily email turned off","Kikapcsoltad a napi e-mailt") : t("Stop daily email?", "Leiratkozol a napi e-mailről?")}</h1>
    <p>{t("Your digest stays on QuickRead. We’ll still send security messages.", "A válogatásodat továbbra is itt olvashatod. A biztonsági üzeneteket ezután is elküldjük.")}</p>
    {error && <p role="alert">{error}</p>}
    {!done && <Button onClick={async()=>{
      try { save(await api<Reader>("unsubscribe",{sig})); setDone(true) }
      catch(e) { if(e instanceof SignedOut) signedOut(); else setError((e as Error).message) }
    }}>{t("Unsubscribe","Leiratkozás")}</Button>}
    <Button variant="link" onClick={()=>go("/")}>{t("Open QuickRead","QuickRead megnyitása")}</Button>
  </div>
}
