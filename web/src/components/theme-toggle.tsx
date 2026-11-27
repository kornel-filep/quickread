import { Monitor, Moon, Sun } from "lucide-react"

import { Button } from "@/components/ui/button"
import { NEXT, useTheme } from "@/lib/theme"

const LABEL = { light: "Light", dark: "Dark", system: "System" }
const ICON = { light: Sun, dark: Moon, system: Monitor }

/** One button cycling light → dark → system (specs/011-dark-mode-toggle/contracts/theme.md). */
export function ThemeToggle({ className }: { className?: string }) {
  const [theme, cycle] = useTheme()
  const Icon = ICON[theme]
  const label = `Theme: ${LABEL[theme]}. Switch to ${LABEL[NEXT[theme]]}.`
  return (
    <Button variant="ghost" size="icon" aria-label={label} title={label} onClick={cycle} className={className}>
      <Icon />
    </Button>
  )
}
