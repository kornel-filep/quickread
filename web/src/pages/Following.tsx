import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData, type Correction, type Item } from "@/api"
import { useText } from "@/lib/language"
import { Button } from "@/components/ui/button"

type Follow = Item & { day: string; item: number; until: string; paused?: string; overflow?: (Item & {day: string})[] }

function Source({ item }: { item: Pick<Item, "title" | "url"> }) {
  return /^https?:\/\//i.test(item.url)
    ? <a href={item.url} className="underline" target="_blank" rel="noopener noreferrer">{item.title}</a>
    : item.title
}

function CorrectionLink({ corrected, correction_url }: Correction) {
  const t = useText()
  return corrected && correction_url && <Source item={{ title: t("Corrected on ","Javítva · ")+corrected, url: correction_url }} />
}

export function StoryControls({ item, day, index, onRemove, onRenew }: {
  item: Item; day: string; index: number; onRemove?: () => void; onRenew?: (until: string) => void
}) {
  const t=useText()
  const signedOut = useContext(SignedOutContext)
  const [following, setFollowing] = useState(item.following)
  const [expired, setExpired] = useState(item.expired)
  const [detached, setDetached] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function save(action: string) {
    setBusy(true)
    setError("")
    try {
      const result = await api<{ following?: boolean; until?: string }>("stories", { day, item: index, action })
      setFollowing(result.following)
      if (action === "renew" && result.until) onRenew?.(result.until)
      if (action === "detach") setDetached(true)
      if (action === "unfollow") onRemove?.()
      if (action === "renew" || action === "follow") setExpired(false)
    } catch (e) {
      if (e instanceof SignedOut) signedOut()
      else setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="clear-both text-sm">
      {!detached && item.change && <p className="mt-2 border-l-2 pl-3">{item.change}</p>}
      {item.sources?.map((s) => <p key={s.url}>{t("Also reported by","Más forrás")} <Source item={s} /></p>)}
      <CorrectionLink {...item} />
      {!detached && !!item.earlier?.length && (
        <details>
          <summary className="cursor-pointer py-3 font-semibold">{t("Earlier coverage","Korábbi hírek")}</summary>
          {item.earlier.map((e) => (
            <div key={e.day + e.url} className="mb-2">
              <a className="text-muted-foreground underline" href={`/digest/${e.day}`}>{e.day}</a> · <Source item={e} />
              <p>{e.summary}</p>
              <CorrectionLink {...e} />
            </div>
          ))}
          <Button variant="link" disabled={busy} onClick={() => save("detach")}>{t("Detach this item","Hír leválasztása")}</Button>
        </details>
      )}
      <Button variant="link" className="min-h-11 px-0" disabled={busy} onClick={() => save(following ? "unfollow" : "follow")}>
        {following ? t("Unfollow","Követés leállítása") : t("Follow","Követés")}
      </Button>
      {following && expired && <Button variant="link" disabled={busy} onClick={() => save("renew")}>{t("Renew for 90 days","Megújítás 90 napra")}</Button>}
      {error && <p role="alert">{error}</p>}
    </div>
  )
}

export default function Following() {
  const t=useText()
  const { data, error, loading } = useData<{ items: Follow[] }>("following")
  const [renewed, setRenewed] = useState<Record<string, string>>({})
  const [removed, setRemoved] = useState<string[]>([])
  const items = data?.items.filter((it) => !removed.includes(it.day + it.item))
  return (
    <>
      <h1 className="mb-5 text-3xl font-bold">{t("Following","Követés")}</h1>
      {loading && <p>{t("Loading…","Betöltés…")}</p>}
      {error && <p role="alert">{error}</p>}
      {items?.length === 0 && <p>{t("Select Follow on a digest story to track developments here.","A fejleményekhez válaszd a Követés lehetőséget az adott hírnél.")}</p>}
      {items?.map((it) => {
        const key = it.day + it.item
        return (
          <section className="border-t py-4" key={key}>
            <p className="text-sm text-muted-foreground">{t("Updated","Frissítve")} {it.day} · {it.expired && !renewed[key] ? t("Expired","Lejárt") : t("Expires","Lejár")} {renewed[key] ?? it.until}</p>
            <h2 className="text-xl font-bold"><a className="hover:underline" href={`/digest/${it.day}`}>{it.headline??it.title}</a></h2>
            {it.paused && <p>{t("Paused by exclusion","Kizárás miatt szünetel")} · {it.paused}</p>}
            {it.overflow?.map((e) => <p key={e.day + e.url}>{e.day} · {t("Outside the digest","A válogatáson kívül")} · <Source item={e} /> {e.change}</p>)}
            <StoryControls item={it} day={it.day} index={it.item} onRenew={(until) => setRenewed((r) => ({ ...r, [key]: until }))}
              onRemove={() => setRemoved((r) => [...r, key])} />
          </section>
        )
      })}
    </>
  )
}
