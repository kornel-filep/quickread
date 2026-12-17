// From ui-layouts "showhide-pass" (https://www.ui-layouts.com/components/password), made reusable:
// takes input props, uses the shadcn input look, and the toggle is a real button with a label.
import { Eye, EyeOff } from "lucide-react"
import { useState } from "react"

import { useText } from "@/lib/language"
import { cn } from "@/lib/utils"

export function PasswordInput({ className, ...props }: Omit<React.ComponentProps<"input">, "type">) {
  const t = useText()
  const [isVisible, setIsVisible] = useState(false)

  return (
    <div className="relative">
      <input
        type={isVisible ? "text" : "password"}
        className={cn(
          "h-10 w-full rounded-md border-2 border-input bg-transparent p-2 pr-11 outline-hidden focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50 dark:bg-input/30",
          className
        )}
        {...props}
      />
      <button
        type="button"
        aria-label={isVisible ? t("Hide password", "Jelszó elrejtése") : t("Show password", "Jelszó mutatása")}
        className="absolute inset-y-0 right-0 flex w-11 cursor-pointer items-center justify-center text-muted-foreground"
        onClick={() => setIsVisible((prev) => !prev)}
      >
        {isVisible ? <Eye size={20} /> : <EyeOff size={20} />}
      </button>
    </div>
  )
}
