import { LogOut, MessageCircle, Newspaper, Tags } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import { api, SignedOutContext } from "@/api"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { TabsBtn, TabsProvider } from "@/components/ui/tab"
import Chat, { type Line } from "@/pages/Chat"
import DigestPage from "@/pages/Digest"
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
  { value: "digest", path: "/", label: "Digest", Icon: Newspaper },
  { value: "topics", path: "/topics", label: "Topics", Icon: Tags },
  { value: "chat", path: "/chat", label: "Chat", Icon: MessageCircle },
]

export default function App() {
  const [path, go] = usePath()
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
  const tab = path === "/topics" ? "topics" : path === "/chat" ? "chat" : "digest"
  const known = path === "/" || path === "/topics" || path === "/chat" || day

  return (
    <SignedOutContext.Provider value={signedOut}>
      <header className="sticky top-0 z-10 border-b bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-3xl items-center gap-2 px-4">
          <a href="/" onClick={(e) => (e.preventDefault(), go("/"))} className="flex items-center gap-2 font-semibold">
            <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Newspaper className="size-4" />
            </span>
            <span className="hidden sm:inline">QuickRead</span>
          </a>
          <nav role="tablist" aria-label="Sections" className="mx-auto flex rounded-lg bg-muted p-1">
            <TabsProvider defaultValue="digest" value={tab} wobbly={false} onValueChange={(v) => go(TABS.find((t) => t.value === v)!.path)}>
              {TABS.map(({ value, label, Icon }) => (
                <TabsBtn key={value} value={value} className="px-3 text-sm font-medium">
                  <span className="relative z-2 flex items-center gap-1.5">
                    <Icon className="hidden size-4 sm:block" />
                    {label}
                  </span>
                </TabsBtn>
              ))}
            </TabsProvider>
          </nav>
          <ThemeToggle />
          <Button
            variant="ghost"
            size="icon"
            aria-label="Sign out"
            title="Sign out"
            onClick={async () => {
              await api("logout", {}).catch(() => {})
              setChat([])
              setSignedIn(false)
            }}
          >
            <LogOut />
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-6">
        {tab === "topics" && <Topics go={go} />}
        {tab === "chat" && <Chat lines={chat} setLines={setChat} />}
        {tab === "digest" && known && <DigestPage day={day} go={go} />}
        {!known && <p className="text-muted-foreground">Not found.</p>}
      </main>
    </SignedOutContext.Provider>
  )
}
