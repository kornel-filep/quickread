import { ArrowRight, Copy } from "lucide-react"
import { lazy, Suspense, useState } from "react"

import { api, type Reader } from "@/api"
import { accountFields, EmailDelivery, Field, Otp, Password, Step, Submit, type AccountEvent } from "@/components/forms"
import { Button } from "@/components/ui/button"
import { useText, type Language } from "@/lib/language"

const QRCodeSVG = lazy(() => import("qrcode.react").then((module) => ({ default: module.QRCodeSVG })))

type Enrollment = { step: "enroll"; email: string; secret: string; flow: string }
export type SecurityResult = Reader & { codes?: string[] }
export type Factor = Enrollment | SecurityResult
type Credentials = { email: string; password: string }
type Mode = "login" | "invite" | "register" | "forgot" | "reset" | "mfa" | "recovery"

export function Authenticator({
  initial,
  done,
  cancel,
}: {
  initial: Factor
  done: (account: Reader) => void
  cancel: () => void
}) {
  const t = useText()
  const [result, setResult] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [copied, setCopied] = useState(false)
  if ("codes" in result && result.codes) {
    const { codes, ...account } = result
    return (
      <Step
        key="codes"
        title={t("Save your recovery codes", "Mentsd el a helyreállító kódokat")}
        intro={t(
          "Keep these somewhere safe. Each works once if you lose your authenticator. You’ll only see them here.",
          "Tárold őket biztonságos helyen. Ha elveszíted a hitelesítődet, mindegyik kódot egyszer használhatod. Csak most láthatod őket."
        )}
      >
        <ul className="grid gap-2 rounded-xl bg-muted p-4 text-center font-mono text-sm break-all select-all">
          {codes.map((code) => (
            <li key={code}>{code}</li>
          ))}
        </ul>
        <Button
          variant="outline"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(codes.join("\n"))
              setCopied(true)
            } catch {
              setError(t("Select and copy the codes above.", "Jelöld ki és másold ki a fenti kódokat."))
            }
          }}
        >
          <Copy />
          {copied ? t("Copied", "Másolva") : t("Copy codes", "Kódok másolása")}
        </Button>
        {error && <p role="alert">{error}</p>}
        <Submit busy={false} onClick={() => done(account)}>
          {t("I saved my codes", "Elmentettem a kódokat")}
        </Submit>
      </Step>
    )
  }
  if (!("step" in result)) return null
  const uri =
    "otpauth://totp/QuickRead:" +
    encodeURIComponent(result.email) +
    "?secret=" +
    encodeURIComponent(result.secret) +
    "&issuer=QuickRead&algorithm=SHA1&digits=6&period=30"
  return (
    <Step
      title={t("Set up your authenticator", "Hitelesítő beállítása")}
      intro={t(
        "Scan with Apple Passwords, Google Authenticator or 1Password. On this device, enter the setup key instead.",
        "Olvasd be a kódot az Apple Jelszavak, a Google Authenticator vagy az 1Password alkalmazással. Ezen az eszközön a beállítási kulcsot is használhatod."
      )}
    >
      <Suspense fallback={<div className="h-[188px]" />}>
        <QRCodeSVG
          value={uri}
          size={188}
          marginSize={4}
          className="mx-auto rounded-lg"
          title={t("Authenticator QR code", "Hitelesítő QR-kód")}
        />
      </Suspense>
      <div className="text-center text-sm">
        {t("Setup key", "Beállítási kulcs")}
        <code className="mt-1 block break-all select-all">{result.secret}</code>
      </div>
      <form
        className="grid gap-4"
        onSubmit={async (e) => {
          e.preventDefault()
          setBusy(true)
          try {
            setError("")
            setResult(await api<SecurityResult>("mfa", { flow: result.flow, otp: new FormData(e.currentTarget).get("otp") }))
          } catch {
            setError(
              t(
                "Check the code and try again. After five minutes, restart setup for a new key.",
                "Ellenőrizd a kódot, majd próbáld újra. Öt perc után kezdd újra a beállítást egy új kulccsal."
              )
            )
          } finally {
            setBusy(false)
          }
        }}
      >
        <Otp />
        {error && <p role="alert">{error}</p>}
        <Submit busy={busy}>{t("Verify", "Ellenőrzés")}</Submit>
        <Button type="button" variant="ghost" onClick={cancel}>
          {t("Back", "Vissza")}
        </Button>
      </form>
    </Step>
  )
}

export default function Access({ done, language }: { done: (account: Reader) => void; language: Language }) {
  const t = useText()
  const [mode, setMode] = useState<Mode>("login")
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [busy, setBusy] = useState(false)
  const [identity, setIdentity] = useState({ email: "", code: "" })
  const [credentials, setCredentials] = useState<Credentials>()
  const [setup, setSetup] = useState<Factor>()
  const login = mode === "login"
  const register = mode === "register"
  const verify = register || mode === "reset"
  const challenge = mode === "mfa" || mode === "recovery"
  const heading = {
    login: t("Welcome back.", "Üdv újra!"),
    invite: t("Use your invitation", "Meghívó beváltása"),
    register: t("Make it yours.", "Legyen a tiéd!"),
    forgot: t("Reset your password", "Jelszó visszaállítása"),
    reset: t("Set a new password", "Új jelszó beállítása"),
    mfa: t("Two-step sign-in", "Kétlépcsős belépés"),
    recovery: t("Use a recovery code", "Helyreállító kód használata"),
  }[mode]
  const intro = login
    ? t("Sign in to read your daily digest.", "Jelentkezz be a napi válogatásodhoz.")
    : verify
      ? t(
          "Check your inbox for a code. Choose a password with at least 15 characters.",
          "Nézd meg az e-mailben kapott kódot. Válassz legalább 15 karakteres jelszót."
        )
      : mode === "invite"
        ? t(
            "Enter your private code and the email you want to use.",
            "Add meg a meghívókódot és az e-mail-címet, amit használni szeretnél."
          )
        : mode === "mfa"
          ? t("Enter the six digits from your authenticator.", "Írd be a hitelesítőd hat számjegyét.")
          : mode === "recovery"
            ? t("After this step, set up a new authenticator.", "Ezután állíts be egy új hitelesítőt.")
            : t("If there’s a matching account, we’ll email a code.", "Ha van ilyen fiók, e-mailben küldünk egy kódot.")

  function change(next: Mode) {
    setError("")
    setNotice("")
    setSetup(undefined)
    if (next === "login") {
      setCredentials(undefined)
      setIdentity({ email: "", code: "" })
    }
    setMode(next)
  }

  async function submit(e: AccountEvent) {
    const { fields, resend } = accountFields(e)
    setError("")
    setBusy(true)
    try {
      if (register && resend) {
        setNotice("")
        await api("register", { ...identity, ui: language })
        setNotice(
          t("Check your inbox again for the QuickRead code.", "Nézd meg újra a leveleidet, hogy megérkezett-e a QuickRead-kód.")
        )
        return
      }
      if (mode === "invite" || mode === "forgot") {
        await api(mode === "invite" ? "register" : "forgot", { ...fields, ui: language })
        setIdentity({ email: fields.email, code: fields.code ?? "" })
        change(mode === "invite" ? "register" : "reset")
        return
      }
      if (mode === "reset") {
        await api("forgot", { ...fields, email: identity.email })
        change("login")
        setNotice(t("Password updated. Sign in again.", "A jelszavad megváltozott. Jelentkezz be újra."))
        return
      }
      if (register)
        await api("register", {
          ...identity,
          name: fields.name,
          password: fields.newPassword,
          proof: fields.proof.trim(),
          ui: language,
        })
      const auth = challenge
        ? credentials!
        : register
          ? { email: identity.email, password: fields.newPassword }
          : { email: fields.email, password: fields.password }
      if (register) change("login")
      const result = await api<Factor | { step: "mfa" | "recovery" }>("login", {
        ...auth,
        ...(challenge ? fields : {}),
      })
      if (!("step" in result) && !result.codes) return done(result)
      if (!("step" in result) || result.step === "enroll") {
        setSetup(result)
        setCredentials(undefined)
      } else {
        setCredentials(auth)
        change(result.step)
      }
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto grid min-h-[calc(94svh-4rem)] max-w-[26rem] content-center px-6 py-10 sm:px-4">
      {setup ? (
        <Authenticator initial={setup} done={done} cancel={() => change("login")} />
      ) : (
        <Step key={mode} title={heading} intro={intro}>
          <form className="grid gap-4" onSubmit={submit}>
            {mode === "invite" && (
              <Field id="code" label={t("Invite code", "Meghívókód")} autoComplete="off" autoCapitalize="none" />
            )}
            {!challenge && !verify && (
              <Field id="email" label={t("Email", "E-mail-cím")} type="email" autoComplete="username" autoCapitalize="none" />
            )}
            {mode === "invite" && <EmailDelivery />}
            {login && <Password />}
            {register && <EmailDelivery request={submit} busy={busy} />}
            {notice && <p role="status">{notice}</p>}
            {verify && (
              <>
                <input type="hidden" name="email" autoComplete="username" value={identity.email} />
                <Field
                  id="proof"
                  label={t("Email verification code", "E-mailben kapott kód")}
                  autoCapitalize="none"
                  autoComplete="one-time-code"
                />
                {register && <Field id="name" label={t("First name", "Keresztnév")} autoComplete="given-name" maxLength={60} />}
                <Password fresh />
              </>
            )}
            {mode === "mfa" && <Otp />}
            {mode === "recovery" && (
              <Field id="recovery" label={t("Recovery code", "Helyreállító kód")} autoCapitalize="none" autoComplete="off" />
            )}
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Submit busy={busy}>
              {login
                ? t("Sign in", "Bejelentkezés")
                : register
                  ? t("Create account", "Fiók létrehozása")
                  : mode === "reset"
                    ? t("Save password", "Jelszó mentése")
                    : challenge
                      ? t("Verify", "Ellenőrzés")
                      : t("Send code", "Kód küldése")}{" "}
              <ArrowRight />
            </Submit>
          </form>
          {login ? (
            <div className="grid gap-5">
              <Button type="button" variant="link" onClick={() => change("forgot")}>
                {t("Forgot your password?", "Elfelejtetted a jelszavad?")}
              </Button>
              <div className="border-t pt-5 text-center text-sm text-muted-foreground">
                {t("New to QuickRead?", "Most jársz itt először?")}{" "}
                <Button variant="link" className="px-1" onClick={() => change("invite")}>
                  {t("Use an invite code", "Meghívókód beváltása")}
                </Button>
              </div>
            </div>
          ) : (
            <div className="grid gap-2">
              {mode === "mfa" && (
                <Button variant="link" onClick={() => change("recovery")}>
                  {t("Use a recovery code", "Helyreállító kód használata")}
                </Button>
              )}
              <Button variant="ghost" onClick={() => change("login")}>
                {t("Back to sign in", "Vissza a belépéshez")}
              </Button>
            </div>
          )}
        </Step>
      )}
    </main>
  )
}
