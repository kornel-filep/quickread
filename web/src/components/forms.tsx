import { motion, useReducedMotion } from "motion/react"
import { useEffect, useRef, type ComponentProps, type FormEvent, type ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { PasswordInput } from "@/components/ui/password-input"
import { Spinner } from "@/components/ui/spinner"
import { useText } from "@/lib/language"

export function Step({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null)
  const reduced = useReducedMotion()
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
  }, [])
  return (
    <motion.section
      initial={reduced ? false : { opacity: 0, y: 7 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, ease: "easeOut" }}
      className="grid min-w-0 grid-cols-1 gap-6 wrap-anywhere [&_button[data-variant=ghost]]:h-auto [&_button[data-variant=link]]:h-auto [&_button]:whitespace-normal"
    >
      <div>
        <h1
          ref={heading}
          tabIndex={-1}
          className="text-[clamp(2rem,6vw,3rem)] leading-[1.07] font-extrabold tracking-tight text-balance wrap-anywhere outline-none"
        >
          {title}
        </h1>
        {intro && <p className="mt-3 max-w-prose leading-relaxed text-pretty text-muted-foreground">{intro}</p>}
      </div>
      {children}
    </motion.section>
  )
}

export function Field({ label, id, type, ...props }: ComponentProps<"input"> & { label: string; id: string }) {
  const input = { id, name: id, required: true, ...props }
  return (
    <div className="grid min-w-0 gap-2">
      <Label htmlFor={id}>{label}</Label>
      {type === "password" ? (
        <PasswordInput className="h-12 rounded-lg border px-3 pr-12" {...input} />
      ) : (
        <input
          type={type}
          className="h-12 min-w-0 rounded-lg border border-input bg-transparent px-3 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none dark:bg-input/30"
          {...input}
        />
      )}
    </div>
  )
}

export type AccountEvent = FormEvent<HTMLFormElement | HTMLButtonElement>

export function accountFields(event: AccountEvent) {
  event.preventDefault()
  const target = event.currentTarget
  const resend = target instanceof HTMLButtonElement
  const fields = Object.fromEntries(new FormData(resend ? target.form! : target)) as Record<string, string>
  if (resend) delete fields.proof
  return { fields, resend }
}

export function EmailDelivery({ request, busy }: { request?: (event: AccountEvent) => void; busy?: boolean }) {
  const t = useText()
  return (
    <div className="grid gap-3 text-sm text-muted-foreground">
      {request ? (
        <>
          <p>
            {t(
              "Got a link from Amazon instead? Open it, then come back here to request your QuickRead code.",
              "Kód helyett hivatkozást küldött az Amazon? Nyisd meg, majd itt kérd a QuickRead-kódot."
            )}
          </p>
          <Button type="button" onClick={request} disabled={busy} variant="outline" className="h-auto min-h-11 text-foreground">
            {t("Request QuickRead code", "QuickRead-kód kérése")}
          </Button>
        </>
      ) : (
        <p>
          {t(
            "Amazon may ask to verify your address as a sending identity in our AWS account. QuickRead sends mail only from its own address.",
            "Az Amazon kérheti, hogy a címedet feladóként igazold az AWS-fiókunkban. A QuickRead csak a saját címéről küld levelet."
          )}
        </p>
      )}
    </div>
  )
}

export function Password({ fresh = false }: { fresh?: boolean }) {
  const t = useText()
  return (
    <Field
      label={fresh ? t("New password", "Új jelszó") : t("Password", "Jelszó")}
      type="password"
      id={fresh ? "newPassword" : "password"}
      autoComplete={fresh ? "new-password" : "current-password"}
      minLength={fresh ? 15 : undefined}
      maxLength={fresh ? 128 : 256}
    />
  )
}

export function Otp() {
  const t = useText()
  return (
    <Field
      id="otp"
      label={t("Authenticator code", "Hitelesítő kód")}
      inputMode="numeric"
      pattern="[0-9]{6}"
      autoComplete="one-time-code"
      maxLength={6}
    />
  )
}

export function Submit({ busy, children, disabled, ...props }: ComponentProps<typeof Button> & { busy: boolean }) {
  return (
    <Button
      type="submit"
      className="h-auto min-h-12 rounded-full px-6 text-base font-semibold whitespace-normal"
      disabled={busy || disabled}
      {...props}
    >
      {busy && <Spinner />}
      {children}
    </Button>
  )
}
