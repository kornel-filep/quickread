import type { Reader } from "@/api"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { useText } from "@/lib/language"

export type Preferences = Pick<Reader, "language" | "sources" | "mail" | "podcast" | "consent">
type Choices = { value: Preferences; change: (fields: Partial<Preferences>) => void }

export function Languages({ value, change }: Choices) {
  const t = useText()
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {(["language", "sources"] as const).map((key) => (
        <label key={key} className="grid gap-1 text-sm font-medium [&>div]:w-full">
          {key === "language" ? t("Digest language", "A válogatás nyelve") : t("Source languages", "A források nyelve")}
          <NativeSelect
            className="h-11 text-base font-normal"
            value={value[key]}
            onChange={(e) => change({ [key]: e.target.value })}
          >
            <NativeSelectOption value="en">{t("English", "Angol")}</NativeSelectOption>
            <NativeSelectOption value="hu">{t("Hungarian", "Magyar")}</NativeSelectOption>
            {key === "sources" && <NativeSelectOption value="both">{t("Both languages", "Mindkét nyelv")}</NativeSelectOption>}
          </NativeSelect>
        </label>
      ))}
    </div>
  )
}

export function PreferencesList({ value, change }: Choices) {
  const t = useText()
  const choices = [
    [
      "mail",
      t("Daily email", "Napi e-mail"),
      t(
        "A morning briefing at 7 in Budapest. Security emails are always on.",
        "Reggeli válogatás budapesti idő szerint 7 órakor. A biztonsági leveleket mindig megkapod."
      ),
    ],
    [
      "podcast",
      t("English podcast", "Angol nyelvű podcast"),
      t(
        "Generate a deep dive or a narrated digest when English audio is available.",
        "Készüljön részletes hanganyag vagy felolvasás, ha angolul elérhető."
      ),
    ],
    [
      "consent",
      t("Improve QuickRead", "Segítek a QuickRead fejlesztésében"),
      t(
        "Allow evaluations to use your headline choices, ratings and blind comparisons. No name, chat or free text. Turn this off anytime. Personal learning works either way.",
        "A fejlesztéshez használhatjuk a címekre adott válaszaidat, értékeléseidet és vaktesztjeidet. A nevedet, üzeneteidet és saját szövegeidet kihagyjuk. Bármikor kikapcsolhatod. A személyre szabás ettől függetlenül működik."
      ),
    ],
  ] as const
  return (
    <div className="divide-y border-y">
      {choices.map(([key, label, description]) => (
        <label key={key} className="flex cursor-pointer items-start gap-4 py-4">
          <span className="min-w-0 flex-1 wrap-anywhere">
            <span className="font-semibold">{label}</span>
            <span className="mt-1 block text-sm leading-relaxed text-muted-foreground">{description}</span>
          </span>
          <input
            aria-label={label}
            type="checkbox"
            className="mt-1 size-5 shrink-0 accent-foreground"
            checked={value[key]}
            onChange={(e) => change({ [key]: e.target.checked })}
          />
        </label>
      ))}
    </div>
  )
}
