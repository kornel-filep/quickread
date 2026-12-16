import { LogOut, Menu, X } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import { api, SignedOutContext } from "@/api"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { TabsBtn, TabsProvider } from "@/components/ui/tab"
import Chat, { type Line } from "@/pages/Chat"
import DigestPage from "@/pages/Digest"
import Following from "@/pages/Following"
import Login from "@/pages/Login"
import Rate, { parseRateLink } from "@/pages/Rate"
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

const TABS = [
  { value: "digest", path: "/", label: "Digest" },
  { value: "following", path: "/following", label: "Following" },
  { value: "topics", path: "/topics", label: "Topics" },
  { value: "chat", path: "/chat", label: "Chat" },
]

export default function App() {
  const [path, navigate] = usePath()
  const [open, setOpen] = useState(false)
  const [archive, setArchive] = useState<HTMLDivElement | null>(null)
  const go = (to: string) => {
    setOpen(false)
    navigate(to)
  }
  const [signedIn, setSignedIn] = useState(true) // optimistic: the first 401 from the API flips it
  const [chat, setChat] = useState<Line[]>([])
  const signedOut = useCallback(() => setSignedIn(false), [])
  const rateLink = useMemo(() => parseRateLink(path), [path])

  if (rateLink) return <Rate link={rateLink} go={go} />
  if (!signedIn || path === "/login") {
    return (
      <Login
        onSignedIn={() => {
          setSignedIn(true)
          if (path === "/login") go("/")
        }}
      />
    )
  }

  const day = path.match(/^\/digest\/(\d{4}-\d{2}-\d{2})$/)?.[1]
  const tab = path === "/following" ? "following" : path === "/topics" ? "topics" : path === "/chat" ? "chat" : "digest"
  const known = path === "/following" || path === "/" || path === "/topics" || path === "/chat" || day

  return (
    <SignedOutContext.Provider value={signedOut}>
      <header className="sticky top-0 z-10 flex h-14 items-center gap-2 border-b bg-background px-4 lg:px-[2.5%]"
        onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}
        onKeyDown={(e) => { if (e.key === "Escape") setOpen(false) }}>
        <a href="/" onClick={(e) => { e.preventDefault(); go("/") }} className="mr-auto text-2xl font-extrabold tracking-tight">
          QuickRead
        </a>
        <ThemeToggle className="lg:order-last" />
        <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Menu" aria-expanded={open}
          aria-controls="sections" onClick={() => setOpen(!open)}>
          {open ? <X /> : <Menu />}
        </Button>
        <div id="sections" className={`${open ? "flex" : "hidden"} absolute inset-x-0 top-full flex-col items-center gap-3 border-b bg-background py-4 lg:static lg:flex lg:flex-1 lg:flex-row lg:border-0 lg:py-0`}>
          <nav role="tablist" aria-label="Sections" className="mx-auto flex gap-3">
            <TabsProvider defaultValue="digest" value={tab} wobbly={false} onValueChange={(v) => go(TABS.find((t) => t.value === v)!.path)}>
              {TABS.map(({ value, label }) => (
                <TabsBtn key={value} value={value} className="rounded-none border-b-2 border-transparent text-sm font-semibold text-muted-foreground aria-selected:border-foreground aria-selected:text-foreground [&>div]:hidden">
                  {label}
                </TabsBtn>
              ))}
            </TabsProvider>
          </nav>
          <div ref={setArchive} className="empty:hidden" />
          <Button
            variant="ghost"
            size="sm"
            aria-label="Sign out"
            title="Sign out"
            onClick={async () => {
              await api("logout", {}).catch(() => {})
              setOpen(false)
              setChat([])
              setSignedIn(false)
            }}
          >
            <LogOut /> Sign out
          </Button>
        </div>
      </header>
      <main className={tab === "digest" ? "px-4 py-4 lg:px-[2.5%]" : "mx-auto max-w-3xl px-4 py-6"}>
        {tab === "following" && <Following />}
        {tab === "topics" && <Topics go={go} />}
        {tab === "chat" && <Chat lines={chat} setLines={setChat} />}
        {tab === "digest" && known && <DigestPage archive={archive} day={day} go={go} />}
        {!known && <p className="text-muted-foreground">Not found.</p>}
      </main>
    </SignedOutContext.Provider>
  )
}
