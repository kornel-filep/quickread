// From ui-layouts "showhide-pass" (https://www.ui-layouts.com/components/password), made reusable:
// takes input props, uses the shadcn input look, and the toggle is a real button with a label.
import { Eye, EyeOff } from "lucide-react"
import { useState } from "react"

import { cn } from "@/lib/utils"

export function PasswordInput({ className, ...props }: Omit<React.ComponentProps<"input">, "type">) {
  const [isVisible, setIsVisible] = useState(false)

  return (
    <div className="relative">
      <input
        type={isVisible ? "text" : "password"}
        className={cn(
          "h-10 w-full rounded-md border-2 bg-neutral-50 p-2 pr-11 outline-hidden focus-within:border-blue-700 dark:bg-neutral-950",
          className
        )}
        {...props}
      />
      <button
        type="button"
        aria-label={isVisible ? "Hide password" : "Show password"}
        className="absolute inset-y-0 right-0 flex w-11 cursor-pointer items-center justify-center text-neutral-500"
        onClick={() => setIsVisible((prev) => !prev)}
      >
        {isVisible ? <Eye size={20} /> : <EyeOff size={20} />}
      </button>
    </div>
  )
}
