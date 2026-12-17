import { LogOut, Menu, Settings as Cog, Shield, X } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import { api, clearView, SignedOut, SignedOutContext, type Reader } from "@/api"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { TabsBtn, TabsProvider } from "@/components/ui/tab"
import Chat, { type Line } from "@/pages/Chat"
import DigestPage from "@/pages/Digest"
import Following from "@/pages/Following"
import { Spinner } from "@/components/ui/spinner"
import { browserLanguage, LanguageContext, useText } from "@/lib/language"
import Access from "@/pages/Access"
import Admin from "@/pages/Admin"
import Settings from "@/pages/Settings"
import Calibration from "@/pages/Calibration"
import Rate, { parseRateLink, Unsubscribe } from "@/pages/Rate"
import Topics from "@/pages/Topics"

function usePath() {
  const [path, setPath] = useState(location.pathname)
  useEffect(() => {
    const onPop = () => setPath(location.pathname)
    addEventListener("popstate", onPop)
    return () => removeEventListener("popstate", onPop)
  }, [])
  const go = useCallback((to: string) => {
    if (to !== location.pathname) history.pushState(null, "", to)
    setPath(to)
    scrollTo?.({ top: 0 })
  }, [])
  return [path, go] as const
}

export default function App() {
  const [reader, setReader] = useState<Reader | null>()
  const [language, setLanguage] = useState(browserLanguage)
  const [failed, setFailed] = useState(false)
  const locale = reader?.ui ?? language
  const [path, navigate] = usePath()
  const clear = useCallback(() => {
    clearView()
    setReader(null)
  }, [])
  const notify = () => {
    try {
      localStorage.setItem("session-change", crypto.randomUUID())
    } catch {
      /* Storage may be disabled. */
    }
  }
  const signedOut = useCallback(() => {
    clear()
    notify()
  }, [clear])
  useEffect(() => {
    document.documentElement.lang = locale
  }, [locale])
  useEffect(() => {
    let live = true
    const reset = (event: StorageEvent) => {
      if (event.key === "session-change") {
        live = false
        clear()
      }
    }
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) location.reload()
    }
    const hide = (event: PageTransitionEvent) => {
      if (event.persisted) document.documentElement.hidden = true
    }
    addEventListener("storage", reset)
    addEventListener("pageshow", restore)
    addEventListener("pagehide", hide)
    api<Reader>("me").then(
      (user) => {
        if (live) setReader(user)
      },
      (e) => {
        if (!live) return
        if (e instanceof SignedOut) clear()
        else setFailed(true)
      }
    )
    return () => {
      live = false
      removeEventListener("storage", reset)
      removeEventListener("pageshow", restore)
      removeEventListener("pagehide", hide)
    }
  }, [clear])
  if (failed)
    return (
      <main className="grid min-h-svh place-items-center">
        <Button onClick={() => location.reload()}>{locale === "hu" ? "Újrapróbálkozás" : "Retry connection"}</Button>
      </main>
    )
  if (reader === undefined)
    return (
      <main className="grid min-h-svh place-items-center">
        <Spinner aria-label={locale === "hu" ? "Betöltés" : "Loading"} />
      </main>
    )
  return (
    <LanguageContext.Provider value={locale}>
      <SignedOutContext.Provider value={signedOut}>
        {!reader ? (
          <>
            <header className="flex min-h-14 flex-wrap items-center gap-x-1 gap-y-2 border-b px-4 lg:px-[2.5%]">
              <span className="mr-auto text-[min(1.5rem,7vw)] font-extrabold tracking-tight">QuickRead</span>
              <Button className="px-2" variant="ghost" onClick={() => setLanguage(locale === "hu" ? "en" : "hu")}>
                {locale === "hu" ? "English" : "Magyar"}
              </Button>
              <ThemeToggle />
            </header>
            <Access
              language={locale}
              done={(account) => {
                notify()
                setReader(account)
                if (path === "/login") navigate("/")
              }}
            />
          </>
        ) : (
          <ReaderApp reader={reader} path={path} navigate={navigate} save={setReader} signedOut={signedOut} />
        )}
      </SignedOutContext.Provider>
    </LanguageContext.Provider>
  )
}

function ReaderApp({
  reader,
  path,
  navigate,
  save,
  signedOut,
}: {
  reader: Reader
  path: string
  navigate: (to: string) => void
  save: (account: Reader) => void
  signedOut: () => void
}) {
  const t = useText()
  const TABS = [
    { value: "digest", path: "/", label: t("Digest", "Hírek") },
    { value: "following", path: "/following", label: t("Following", "Követés") },
    { value: "topics", path: "/topics", label: t("Topics", "Témák") },
    { value: "chat", path: "/chat", label: t("Chat", "Csevegés") },
  ]

  const [error, setError] = useState("")
  const [open, setOpen] = useState(false)
  const [archive, setArchive] = useState<HTMLDivElement | null>(null)
  const go = (to: string) => {
    setOpen(false)
    navigate(to)
  }
  const [chat, setChat] = useState<Line[]>([])
  const rateLink = useMemo(() => parseRateLink(path), [path])

  const unsubscribe = path.match(/^\/unsubscribe\/([0-9a-f]{32})$/)?.[1]
  async function logout() {
    try {
      await api("logout", {})
      signedOut()
    } catch (e) {
      if (e instanceof SignedOut) signedOut()
      else setError(t("Sign out failed. Try again.", "Nem sikerült kijelentkezni. Próbáld újra."))
    }
  }
  if (!reader.ready || path === "/calibrate")
    return (
      <Calibration
        reader={reader}
        done={(account) => {
          save(account)
          go("/")
        }}
        cancel={() => go("/settings")}
        logout={logout}
        error={error}
      />
    )
  if (rateLink) return <Rate link={rateLink} go={go} />

  const day = path.match(/^\/digest\/(\d{4}-\d{2}-\d{2})$/)?.[1]
  const tab = path === "/following" ? "following" : path === "/topics" ? "topics" : path === "/chat" ? "chat" : "digest"
  const settings = path === "/settings"
  const admin = path === "/admin" && reader.admin
  const known = path === "/following" || path === "/" || path === "/topics" || path === "/chat" || path === "/login" || day

  return (
    <>
      <header
        className="sticky top-0 z-10 flex min-h-14 flex-wrap items-center gap-x-1 gap-y-2 border-b bg-background px-4 lg:px-[2.5%]"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false)
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false)
        }}
      >
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault()
            go("/")
          }}
          className="mr-auto text-[min(1.5rem,7vw)] font-extrabold tracking-tight"
        >
          QuickRead
        </a>
        <ThemeToggle className="lg:order-last" />
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          aria-label={t("Menu", "Menü")}
          aria-expanded={open}
          aria-controls="sections"
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </Button>
        <div
          id="sections"
          className={`${open ? "flex" : "hidden"} absolute inset-x-0 top-full flex-col items-center gap-3 border-b bg-background py-4 lg:static lg:flex lg:flex-1 lg:flex-row lg:border-0 lg:py-0`}
        >
          <nav
            role="tablist"
            aria-label={t("Sections", "Oldalak")}
            className="mx-auto flex max-w-full flex-wrap justify-center gap-1 xl:gap-3"
          >
            <TabsProvider
              defaultValue="digest"
              value={tab}
              wobbly={false}
              onValueChange={(v) => go(TABS.find((t) => t.value === v)!.path)}
            >
              {TABS.map(({ value, label }) => (
                <TabsBtn
                  key={value}
                  value={value}
                  className="rounded-none border-b-2 border-transparent text-sm font-semibold text-muted-foreground aria-selected:border-foreground aria-selected:text-foreground [&>div]:hidden"
                >
                  {label}
                </TabsBtn>
              ))}
            </TabsProvider>
          </nav>
          <div ref={setArchive} className="empty:hidden" />
          <Button
            variant="ghost"
            className="lg:px-2"
            aria-label={t("Settings", "Beállítások")}
            title={t("Settings", "Beállítások")}
            onClick={() => go("/settings")}
          >
            <Cog />
            <span className="lg:hidden">{t("Settings", "Beállítások")}</span>
          </Button>
          {reader.admin && (
            <Button
              variant="ghost"
              className="lg:px-2"
              aria-label="Administration"
              title="Administration"
              onClick={() => go("/admin")}
            >
              <Shield />
              <span className="lg:hidden">Administration</span>
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={logout}>
            <LogOut /> {t("Sign out", "Kijelentkezés")}
          </Button>
        </div>
      </header>
      {error && <p role="alert">{error}</p>}
      <main className={tab === "digest" && known ? "px-4 py-4 lg:px-[2.5%]" : "mx-auto max-w-3xl px-4 py-6"}>
        {tab === "following" && <Following />}
        {tab === "topics" && <Topics go={go} />}
        {tab === "chat" && <Chat lines={chat} setLines={setChat} />}
        {tab === "digest" && known && <DigestPage archive={archive} day={day} go={go} reader={reader} />}
        {settings && <Settings reader={reader} save={save} go={go} />}
        {admin && <Admin />}
        {unsubscribe && <Unsubscribe sig={unsubscribe} save={save} go={go} />}
        {!known && !admin && !settings && !unsubscribe && (
          <p className="text-muted-foreground">{t("Not found.", "Az oldal nem található.")}</p>
        )}
      </main>
    </>
  )
}
