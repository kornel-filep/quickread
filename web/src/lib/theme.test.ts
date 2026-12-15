import { act, renderHook } from "@testing-library/react"
import { expect, test, vi } from "vitest"

import { useTheme } from "@/lib/theme"
import { deviceTheme } from "@/test-utils"

const isDark = () => document.documentElement.classList.contains("dark")

test("first visit starts dark even on a light device", () => {
  deviceTheme(false)
  expect(renderHook(() => useTheme()).result.current[0]).toBe("dark")
  expect(isDark()).toBe(true)
})

test("clicks cycle light, dark, system and are saved", () => {
  localStorage.setItem("theme", "system")
  deviceTheme(true)
  const { result } = renderHook(() => useTheme())
  expect(result.current[0]).toBe("system")
  expect(isDark()).toBe(true)

  act(() => result.current[1]())
  expect([result.current[0], isDark(), localStorage.getItem("theme")]).toEqual(["light", false, "light"])
  act(() => result.current[1]())
  expect([result.current[0], isDark(), localStorage.getItem("theme")]).toEqual(["dark", true, "dark"])
  act(() => result.current[1]())
  expect([result.current[0], isDark(), localStorage.getItem("theme")]).toEqual(["system", true, "system"])
})

test("a saved choice is used on the next visit; an unknown value means system", () => {
  localStorage.setItem("theme", "dark")
  expect(renderHook(() => useTheme()).result.current[0]).toBe("dark")
  expect(isDark()).toBe(true)

  localStorage.setItem("theme", "purple")
  expect(renderHook(() => useTheme()).result.current[0]).toBe("system")
})

test("system follows device changes while open; an explicit choice ignores them", () => {
  localStorage.setItem("theme", "system")
  const flip = deviceTheme(false)
  const { result } = renderHook(() => useTheme())
  act(() => flip(true))
  expect(isDark()).toBe(true)
  act(() => flip(false))
  expect(isDark()).toBe(false)

  act(() => result.current[1]()) // light
  act(() => result.current[1]()) // dark
  act(() => flip(false))
  expect(isDark()).toBe(true)
})

test("blocked storage: follows the device and a click still changes the theme", () => {
  const blocked = () => {
    throw new DOMException("blocked", "SecurityError")
  }
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(blocked)
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(blocked)
  deviceTheme(true)
  const { result } = renderHook(() => useTheme())
  expect(isDark()).toBe(true)
  act(() => result.current[1]())
  expect([result.current[0], isDark()]).toEqual(["light", false])
})
