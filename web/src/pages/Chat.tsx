import { useText } from "@/lib/language"
import { SendHorizontal, Sparkles } from "lucide-react"
import { useContext, useEffect, useRef, useState } from "react"

import { api, SignedOut, SignedOutContext } from "@/api"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Message, MessageContent } from "@/components/ui/message"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"

type Proposal = { key: string; action: string; percent: number; revision: number }
export type Line = { from: "me" | "assistant"; text: string; failed?: boolean; proposal?: Proposal }

const MAX = 2000
const EXAMPLES = ["What am I following?", "More on Rust, less on JavaScript", "No more crypto news", "Undo the last change"]

export default function Chat({ lines, setLines }: { lines: Line[]; setLines: React.Dispatch<React.SetStateAction<Line[]>> }) {
  const t = useText()
  const actions:Record<string,string>={accept:"elfogadás",enable:"bekapcsolás",disable:"kikapcsolás",reset:"visszaállítás",remove:"törlés"}
  const examples=t("en","hu")==="hu"?["Milyen témákat követek?","Több Rust, kevesebb JavaScript","Nem kérek több kriptós hírt","Vond vissza az utolsó módosítást"]:EXAMPLES
  const signedOut = useContext(SignedOutContext)
  const [draft, setDraft] = useState("")
  const [sending, setSending] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const message = draft.trim()
  const valid = message.length >= 1 && message.length <= MAX

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" })
  }, [lines, sending])

  async function approve(line: Line) {
    setSending(true)
    try {
      await api("learning", line.proposal)
      setLines((l) => l.map((v) => v === line ? { ...v, text:t("Preference updated.","Beállítás frissítve."), proposal: undefined } : v))
    } catch (e) {
      if (e instanceof SignedOut) return signedOut()
      setLines((l) => [...l, { from: "assistant", text: (e as Error).message, failed: true }])
    } finally {
      setSending(false)
    }
  }

  async function send() {
    if (!valid || sending) return
    setLines((l) => [...l, { from: "me", text: message }])
    setDraft("")
    setSending(true)
    try {
      const { reply, proposal } = await api<{ reply: string; proposal?: Proposal }>("chat", { message })
      setLines((l) => [...l, { from: "assistant", text: reply, proposal }])
    } catch (e) {
      if (e instanceof SignedOut) return signedOut()
      setLines((l) => [...l, { from: "assistant", text: t("Couldn't send that: ","Nem sikerült elküldeni: ")+(e as Error).message, failed: true }])
      setDraft(message) // keep what was typed
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="grid gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{t("Topics assistant","Témaasszisztens")}</h1>
        <p className="text-sm text-muted-foreground">{t("Tell it what to follow or drop. Changes show up on the Topics tab.","Írd meg, mit kövessünk vagy hagyjunk ki. A változásokat a Témák oldalon látod.")}</p>
      </div>

      <div className="grid min-h-48 content-start gap-3" aria-live="polite">
        {!lines.length && (
          <div className="flex flex-wrap gap-2">
            {examples.map((ex) => (
              <Button key={ex} variant="outline" size="sm" className="h-auto min-h-11 rounded-full whitespace-normal" onClick={() => setDraft(ex)}>
                <Sparkles />
                {ex}
              </Button>
            ))}
          </div>
        )}
        {lines.map((line, i) => (
          <Message key={i} align={line.from === "me" ? "end" : "start"}>
            <MessageContent>
              <Bubble
                align={line.from === "me" ? "end" : "start"}
                variant={line.from === "me" ? "default" : line.failed ? "destructive" : "muted"}
              >
                <BubbleContent className="whitespace-pre-wrap">{line.text}</BubbleContent>
                {line.proposal && <Button disabled={sending} className="h-auto whitespace-normal" onClick={() => approve(line)}>
                  {t("Confirm","Megerősítés")} {t(line.proposal.action,actions[line.proposal.action]??line.proposal.action)} · {line.proposal.key} {line.proposal.action === "accept" && `${line.proposal.percent}%`}
                </Button>}
              </Bubble>
            </MessageContent>
          </Message>
        ))}
        {sending && (
          <Message>
            <MessageContent>
              <Bubble variant="muted">
                <BubbleContent className="flex items-center gap-2 text-muted-foreground">
                  <Spinner /> {t("Thinking…","Gondolkodom…")}
                </BubbleContent>
              </Bubble>
            </MessageContent>
          </Message>
        )}
        <div ref={end} />
      </div>

      <Card className="sticky bottom-4 gap-2 p-3">
        <form
          className="grid gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            send()
          }}
        >
          <Textarea
            aria-label={t("Message","Üzenet")}
            placeholder={t("e.g. more on Rust, no more crypto","pl. több Rust, kevesebb kriptó")}
            rows={2}
            maxLength={MAX}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                send()
              }
            }}
            className="resize-none border-0 shadow-none focus-visible:ring-0"
          />
          <div className="flex items-center justify-between">
            <span className="text-xs text-muted-foreground">
              {draft.length}/{MAX}
              <span className="hidden sm:inline"> · {t("Enter to send, Shift+Enter for a new line","Enter a küldéshez, Shift+Enter új sorhoz")}</span>
            </span>
            <Button type="submit" size="sm" disabled={!valid || sending}>
              {t("Send","Küldés")}
              <SendHorizontal />
            </Button>
          </div>
        </form>
      </Card>
    </div>
  )
}
