import { createContext, useContext } from "react"

export type Language = "en" | "hu"
export const LanguageContext = createContext<Language>("en")

export function browserLanguage(): Language {
  for (const locale of navigator.languages ?? [navigator.language]) {
    const code = locale.split("-")[0].toLowerCase()
    if (code === "en" || code === "hu") return code
  }
  return "en"
}

export function useText() {
  const hu = useContext(LanguageContext) === "hu"
  return (en: string, magyar: string) => (hu ? magyar : en)
}

const errors: Record<string, string> = {
  "Sign-in failed.": "Nem sikerült bejelentkezni. Ellenőrizd az adatokat.",
  "Email is temporarily unavailable. Try again later.": "Az e-mail-küldés átmenetileg nem működik. Próbáld újra később.",
  "Please try again later.": "Próbáld újra később.",
  "Invalid or expired invitation.": "A meghívó érvénytelen vagy lejárt.",
  "The request expired or changed. Please try again.": "A kérés lejárt vagy módosult. Próbáld újra.",
  "Check the email address.": "Ellenőrizd az e-mail-címet.",
  "Enter a first name.": "Add meg a keresztneved.",
  "Use 15 to 128 printable characters.": "Használj 15–128 nyomtatható karaktert.",
  "This password is too common. Choose an unrelated passphrase or use a password manager.": "Ez a jelszó túl gyakori. Válassz másik jelmondatot, vagy használj jelszókezelőt.",
  "Check the account details or use another password.": "Ellenőrizd az adatokat vagy válassz másik jelszót.",
  "Invalid or expired verification code.": "Az ellenőrző kód érvénytelen vagy lejárt.",
  "Select at least one interest.": "Válassz legalább egy témát.",
  "Check the topic list.": "Ellenőrizd a témákat. Használj különböző, 2–40 karakteres kifejezéseket.",
  "This rating link is not valid.": "Az értékelési hivatkozás érvénytelen.",
  "Reload calibration.": "A beállítások módosultak. Töltsd újra az oldalt.",
  "No digest for that day.": "Ezen a napon nem készült válogatás.",
}

export function errorText(message: string) {
  return document.documentElement.lang === "hu" ? (errors[message] ?? "Nem sikerült a művelet. Próbáld újra.") : message
}
