import { Monitor, Moon, Sun } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useText } from "@/lib/language"
import { NEXT, useTheme } from "@/lib/theme"

const ICON = { light: Sun, dark: Moon, system: Monitor }

/** One button cycling light → dark → system (specs/011-dark-mode-toggle/contracts/theme.md). */
export function ThemeToggle({ className }: { className?: string }) {
  const [theme, cycle] = useTheme()
  const Icon = ICON[theme]
  const t = useText()
  const labels = { light: t("Light","Világos"), dark: t("Dark","Sötét"), system: t("System","Rendszer") }
  const label = t(`Theme: ${labels[theme]}. Switch to ${labels[NEXT[theme]]}.`, `Téma: ${labels[theme]}. Váltás: ${labels[NEXT[theme]]}.`)
  return (
    <Button variant="ghost" size="icon" aria-label={label} title={label} onClick={cycle} className={className}>
      <Icon />
    </Button>
  )
}
