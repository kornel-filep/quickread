import "@testing-library/jest-dom/vitest"
import { cleanup } from "@testing-library/react"
import { afterEach, beforeEach, vi } from "vitest"

import { deviceTheme } from "@/test-utils"

beforeEach(() => deviceTheme(false))
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  localStorage.clear()
  document.documentElement.className = ""
})
window.scrollTo = () => {} // jsdom does not implement it
