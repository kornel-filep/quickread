import { FlaskConical, History as HistoryIcon, ListChecks, LogOut } from "lucide-react"
import { useCallback, useEffect, useState } from "react"

import { api, SignedOutContext } from "@/api"
import { ThemeToggle } from "@/components/theme-toggle"
import { Button } from "@/components/ui/button"
import { TabsBtn, TabsProvider } from "@/components/ui/tab"
import Login from "@/pages/Login"

import Compare from "./Compare"
import Learning from "./Learning"
import History from "./History"
import Run from "./Run"
import Runs from "./Runs"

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
  { value: "history", path: "/", label: "History", Icon: HistoryIcon },
  { value: "learning", path: "/learning", label: "Learning", Icon: FlaskConical },
  { value: "runs", path: "/runs", label: "Runs", Icon: ListChecks },
]

/** The QA dashboard (specs/016-qa-dashboard): quality history and eval runs, a separate app from the web view. */
export default function App() {
  const [path, go] = usePath()
  const [signedIn, setSignedIn] = useState(true) // optimistic: the first 401 from the API flips it
  const signedOut = useCallback(() => setSignedIn(false), [])

  if (!signedIn) {
    return <Login title="QuickRead QA" description="Quality dashboard. Sign in to see it." Icon={FlaskConical} onSignedIn={() => setSignedIn(true)} />
  }

  const runId = path.match(/^\/runs\/([0-9a-f-]{36})$/)?.[1]
  const compare = path.match(/^\/compare\/([^/]+)$/)?.[1]
  const tab = path === "/learning" ? "learning" : path.startsWith("/runs") || compare ? "runs" : "history"
  const known = path === "/learning" || path === "/" || path === "/runs" || runId || compare
  const width = path === "/" ? "max-w-[100rem]" : "max-w-5xl" // history fits as many charts per row as there is room for

  return (
    <SignedOutContext.Provider value={signedOut}>
      <header className="sticky top-0 z-10 border-b bg-background/85 backdrop-blur">
        <div className={`mx-auto flex h-14 ${width} items-center gap-2 px-4`}>
          <a href="/" onClick={(e) => (e.preventDefault(), go("/"))} className="flex items-center gap-2 font-semibold">
            <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <FlaskConical className="size-4" />
            </span>
            <span className="hidden sm:inline">QuickRead QA</span>
          </a>
          <nav role="tablist" aria-label="Sections" className="mx-auto flex rounded-lg bg-muted p-1">
            <TabsProvider defaultValue="history" value={tab} wobbly={false} onValueChange={(v) => go(TABS.find((t) => t.value === v)!.path)}>
              {TABS.map(({ value, label, Icon }) => (
                <TabsBtn key={value} value={value} className="px-1 text-sm font-medium sm:px-3">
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
              setSignedIn(false)
            }}
          >
            <LogOut />
          </Button>
        </div>
      </header>
      <main className={`mx-auto ${width} px-4 py-6`}>
        {path === "/" && <History />}
        {path === "/learning" && <Learning />}
        {path === "/runs" && <Runs go={go} />}
        {runId && <Run id={runId} go={go} />}
        {compare && <Compare param={compare} go={go} />}
        {!known && <p className="text-muted-foreground">Not found.</p>}
      </main>
    </SignedOutContext.Provider>
  )
}
