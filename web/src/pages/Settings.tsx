import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, type Reader } from "@/api"
import { accountFields, EmailDelivery, Field, Otp, Password, Step, Submit, type AccountEvent } from "@/components/forms"
import { Languages, PreferencesList } from "@/components/preferences"
import { Button } from "@/components/ui/button"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { useText, type Language } from "@/lib/language"
import { Authenticator, type Factor } from "@/pages/Access"

type Action = "password" | "email" | "delete" | "enroll" | "codes" | "disable-mfa"
type Props = { reader: Reader; save: (account: Reader) => void; go: (path: string) => void }

export default function Settings({ reader, save, go }: Props) {
  const t = useText()
  const [values, setValues] = useState(reader)
  const [action, setAction] = useState<Action>()
  const [nextEmail, setNextEmail] = useState("")
  const [setup, setSetup] = useState<Factor>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [saved, setSaved] = useState(false)
  const signedOut = useContext(SignedOutContext)
  const labels = {
    email: t("Change email", "E-mail-cím módosítása"),
    password: t("Change password", "Jelszó módosítása"),
    enroll: t("Set up authenticator", "Hitelesítő beállítása"),
    codes: t("Replace recovery codes", "Új helyreállító kódok"),
    "disable-mfa": t("Turn off two-step sign-in", "Kétlépcsős belépés kikapcsolása"),
    delete: t("Delete account", "Fiók törlése"),
  }

  function edit(next?: Action) {
    setNextEmail("")
    setError("")
    setAction(next)
    setSetup(undefined)
    setSaved(false)
    window.scrollTo({ top: 0 })
  }
  function apply(account: Reader) {
    save(account)
    setValues(account)
    edit()
    setSaved(true)
  }

  async function submit(e: AccountEvent) {
    const { fields, resend } = accountFields(e)
    setBusy(true)
    setError("")
    setSaved(false)
    try {
      if (!action) {
        const fields = ["name", "ui", "language", "sources", "podcast", "mail", "consent"] as const
        const edits = fields.filter((key) => values[key] !== reader[key]).map((key) => [key, values[key]])
        apply(await api<Reader>("settings", Object.fromEntries(edits)))
        return
      }
      const result = await api<Factor | { step: "verify" | "login" } | { deleted: true }>("security", { ...fields, action })
      if ("deleted" in result) return signedOut()
      if ("step" in result) {
        if (result.step === "login") return signedOut()
        if (result.step === "verify") {
          setSaved(resend)
          return setNextEmail(String(fields.email))
        }
        if (result.step === "enroll") setSetup(result)
      } else if (result.codes) setSetup(result)
      else apply(result)
    } catch (e) {
      if (e instanceof SignedOut) signedOut()
      else setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  if (setup) return <Authenticator initial={setup} done={apply} cancel={() => edit()} />
  if (action)
    return (
      <Step
        key={action}
        title={labels[action]}
        intro={
          action === "delete"
            ? t(
                "This ends access immediately. We’ll delete your reading data and media within 24 hours. Encrypted backups expire separately. This can’t be undone.",
                "A hozzáférésed azonnal megszűnik. Az olvasási adataidat és a médiafájlokat 24 órán belül töröljük. A titkosított biztonsági másolatok külön járnak le. Ez végleges."
              )
            : action === "codes"
              ? t("Your old recovery codes will stop working.", "A korábbi helyreállító kódok érvényüket vesztik.")
              : t("Confirm your identity to continue.", "A folytatáshoz erősítsd meg a személyazonosságod.")
        }
      >
        <form className="grid max-w-md gap-4" onSubmit={submit}>
          {action === "email" && (
            <>
              <Field
                type="email"
                label={t("New email", "Új e-mail-cím")}
                id="email"
                autoComplete="email"
                readOnly={!!nextEmail}
              />
              {!nextEmail && <EmailDelivery />}
              {nextEmail && (
                <Field label={t("Email verification code", "E-mailben kapott kód")} id="proof" autoComplete="one-time-code" />
              )}
            </>
          )}
          <Password />
          {reader.mfa && <Otp key={nextEmail + saved} />}
          {action === "password" && (
            <>
              <Password fresh />
              <p className="text-sm text-muted-foreground">
                {t(
                  "Use at least 15 characters. Sign in again after saving.",
                  "Legalább 15 karaktert használj. Mentés után lépj be újra."
                )}
              </p>
            </>
          )}
          {saved && (
            <p role="status">
              {t(
                "Check your inbox again for the QuickRead code.",
                "Nézd meg újra a leveleidet, hogy megérkezett-e a QuickRead-kód."
              )}
            </p>
          )}
          {error && <p role="alert">{error}</p>}
          <Submit busy={busy} variant={action === "delete" ? "destructive" : "default"}>
            {action === "email" && !nextEmail ? t("Send code", "Kód küldése") : labels[action]}
          </Submit>
          {nextEmail && <EmailDelivery request={submit} busy={busy} />}
          <Button variant="ghost" type="button" onClick={() => edit()}>
            {t("Cancel", "Mégse")}
          </Button>
        </form>
      </Step>
    )

  return (
    <div className="grid grid-cols-1 gap-7 wrap-anywhere">
      <h1 className="text-3xl font-extrabold tracking-tight">{t("Settings", "Beállítások")}</h1>
      <form onSubmit={submit} className="grid gap-5" onChange={() => setSaved(false)}>
        <Field
          label={t("First name", "Keresztnév")}
          id="name"
          autoComplete="given-name"
          maxLength={60}
          value={values.name}
          onChange={(e) => setValues({ ...values, name: e.target.value })}
        />
        <label className="grid gap-1 text-sm font-medium [&>div]:w-full">
          {t("Interface language", "A felület nyelve")}
          <NativeSelect
            className="h-11 text-base font-normal"
            value={values.ui}
            onChange={(e) => setValues({ ...values, ui: e.target.value as Language })}
          >
            <NativeSelectOption value="en">English</NativeSelectOption>
            <NativeSelectOption value="hu">Magyar</NativeSelectOption>
          </NativeSelect>
        </label>
        <Languages value={values} change={(fields) => setValues({ ...values, ...fields })} />
        <PreferencesList value={values} change={(fields) => setValues({ ...values, ...fields })} />
        {saved && <p role="status">{t("Settings saved.", "Beállítások mentve.")}</p>}
        {error && <p role="alert">{error}</p>}
        <Submit busy={busy}>{t("Save settings", "Beállítások mentése")}</Submit>
      </form>
      <Button variant="outline" className="h-auto min-h-11 whitespace-normal" onClick={() => go("/calibrate")}>
        {t("Calibrate my interests again", "Érdeklődési körök újbóli beállítása")}
      </Button>
      <div className="grid gap-3 border-t pt-6">
        <h2 className="text-xl font-bold">{t("Account security", "Fiókbiztonság")}</h2>
        <p className="mb-1 wrap-anywhere text-muted-foreground">{reader.email}</p>
        {(
          ["email", "password", ...(reader.mfa ? ["codes", ...(!reader.admin ? ["disable-mfa"] : [])] : ["enroll"])] as Action[]
        ).map((key) => (
          <Button
            key={key}
            className="h-auto min-h-11 justify-start whitespace-normal"
            variant="outline"
            onClick={() => edit(key)}
          >
            {labels[key]}
          </Button>
        ))}
        <Button
          variant="outline"
          className="h-auto min-h-11 justify-start whitespace-normal"
          onClick={async () => {
            try {
              await api("logout-all", {})
              signedOut()
            } catch (e) {
              if (e instanceof SignedOut) signedOut()
              else setError((e as Error).message)
            }
          }}
        >
          {t("Sign out on all devices", "Kijelentkezés minden eszközön")}
        </Button>
        {!reader.admin && (
          <Button variant="ghost" className="mt-3 justify-self-start text-destructive" onClick={() => edit("delete")}>
            {labels.delete}
          </Button>
        )}
      </div>
    </div>
  )
}
