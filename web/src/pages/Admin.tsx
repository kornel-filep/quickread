import { Copy, Plus } from "lucide-react"
import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData } from "@/api"
import { Button } from "@/components/ui/button"

type AdminData = {
  open: boolean
  usage: { published: number; failed: number; sent: number; chat: number; cost: number }
  accounts: { id: string; email: string; name: string; status: string; admin: boolean }[]
  invites: { id: string; state: string; created: number; expires: number }[]
}

const date = (seconds: number) => new Date(seconds * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })

export default function Admin() {
  const { data, error } = useData<AdminData>("admin")
  const [updated, setUpdated] = useState<AdminData>()
  const [code, setCode] = useState("")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const signedOut = useContext(SignedOutContext)
  const state = updated ?? data
  if (!state) return <p>{error ?? "Loading accounts…"}</p>

  async function act(action: string, id?: string) {
    setBusy(true)
    setMessage("")
    try {
      const result = await api<{ code?: string }>("admin", { action, id })
      if (result.code) setCode(result.code)
      if (action === "reset") setMessage("Recovery requested. The reader can enter the code under Forgot your password.")
      setUpdated(await api<AdminData>("admin"))
    } catch (e) {
      if (e instanceof SignedOut) signedOut()
      else setMessage((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const { usage } = state
  return (
    <div lang="en" className="grid gap-8">
      <div>
        <h1 className="text-3xl font-extrabold tracking-tight">Administration</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          This month · Estimated model costs exclude speech and infrastructure.
        </p>
        <dl className="mt-4 flex flex-wrap gap-6">
          {Object.entries({
            Published: usage.published,
            Emailed: usage.sent,
            Failures: usage.failed,
            Chats: usage.chat,
            "Model cost": "$" + Number(usage.cost).toFixed(2),
          }).map(([label, value]) => (
            <div key={label}>
              <dt className="text-sm text-muted-foreground">{label}</dt>
              <dd className="text-xl font-bold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <section>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-bold">Invitations</h2>
          <Button onClick={() => act("invite")} disabled={busy || !state.open || !!code}>
            <Plus /> New code
          </Button>
        </div>
        <p className="my-3 text-sm text-muted-foreground">
          {state.open
            ? "Each code works once for any available email. Codes expire after seven days."
            : "Registration is closed."}
        </p>
        {code && (
          <div className="mb-4 grid gap-3 rounded-xl bg-muted p-4">
            <strong>Copy this code before closing. You can’t view it again.</strong>
            <code className="break-all select-all">{code}</code>
            <div className="flex gap-2">
              <Button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(code)
                    setMessage("Code copied.")
                  } catch {
                    setMessage("Select the code to copy it manually.")
                  }
                }}
              >
                <Copy /> Copy code
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  setCode("")
                  setMessage("")
                }}
              >
                Close
              </Button>
            </div>
          </div>
        )}
        {message && (
          <p role="status" className="mb-3">
            {message}
          </p>
        )}
        {[...state.invites]
          .sort((a, b) => b.created - a.created)
          .map((i) => (
            <div key={i.id} className="flex flex-wrap items-center justify-between gap-3 border-t py-3">
              <div>
                <strong className="capitalize">{i.state}</strong>
                <p className="text-sm text-muted-foreground">
                  Created {date(i.created)} · Expiry {date(i.expires)}
                </p>
              </div>
              {i.state === "pending" && (
                <Button variant="outline" disabled={busy} onClick={() => act("revoke", i.id)}>
                  Revoke
                </Button>
              )}
            </div>
          ))}
      </section>
      <section>
        <h2 className="mb-4 text-xl font-bold">Accounts</h2>
        {state.accounts.map((a) => (
          <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 border-t py-4">
            <div className="min-w-0 wrap-anywhere">
              <strong>{a.name}</strong> · {a.admin ? "Administrator" : a.status}
              <p className="text-sm text-muted-foreground">{a.email}</p>
            </div>
            {!a.admin && a.status !== "deleting" && (
              <div className="flex flex-wrap gap-2">
                {a.status === "active" && (
                  <Button variant="outline" disabled={busy} onClick={() => act("reset", a.id)}>
                    Send recovery code
                  </Button>
                )}
                <Button variant="outline" disabled={busy} onClick={() => act(a.status === "active" ? "disable" : "enable", a.id)}>
                  {a.status === "active" ? "Suspend" : "Reactivate"}
                </Button>
              </div>
            )}
          </div>
        ))}
      </section>
    </div>
  )
}
