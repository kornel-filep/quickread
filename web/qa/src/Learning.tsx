import { useData } from "@/api"

type Score = { days: number; precision: number | null; ndcg: number | null }
type Move = { title: string; positions: Record<string, number | null>; percent: number; rules: Record<string, number> }
type Run = { day: string; mode: string; cost: number; tokens: number; seconds: number; diversity: Record<string, number>
  approval: number | null; votes: number; leaks: number; errors: number }
type Report = { interval?: number[]; day: string; shadow: number; wins: number; decisive: number; judgments: number; month: number
  history: Run[]; moves: Move[]; scores: Record<string, Record<string, Score>> }
const pct = (n: number | null) => n == null ? "—" : `${(100 * n).toFixed(1)}%`

export default function Learning() {
  const { data, error, loading } = useData<Report>("learning")
  if (!data?.day) return <p>{error ?? (loading ? "Loading…" : "No comparison report yet.")}</p>
  const leaks = data.history.reduce((n, r) => n + r.leaks, 0)
  return (
    <div className="grid grid-cols-1 gap-5 text-sm">
      <header>
        <h1 className="text-2xl font-semibold">Learning from feedback</h1>
        <p className="text-muted-foreground">Through {data.day} · {data.shadow} shadow runs · ${data.month.toFixed(4)} estimated model cost this month · $100 alert</p>
      </header>
      <section className="space-y-2 border-y py-4">
        <h2 className="text-lg font-semibold">Personalized delivery</h2>
        <p>{leaks ? "Keep baseline delivery. Review exclusion violations." :
          data.shadow < 14 ? "Collect at least 14 shadow runs before review." :
          !data.interval || (data.interval[0] <= 0.5 && data.interval[1] >= 0.5) ? "Insufficient evidence of a clear preference in blind comparisons." :
          data.interval[1] < 0.5 ? "Blind judgments favor the baseline. Keep baseline delivery." :
          "Review the evidence below. Only the reader can activate personalized delivery in Topics."}</p>
        <p>{data.judgments} blind judgments · {data.wins} personalized wins in {data.decisive} decisive pairs ({pct(data.decisive ? data.wins / data.decisive : null)}) · {leaks} exclusion violations</p>
        {data.interval && <p>Approximate 95% interval for the win rate · {pct(data.interval[0])} to {pct(data.interval[1])}</p>}
      </section>
      <section>
        <h2 className="text-lg font-semibold">Ranking quality</h2>
        <p className="text-muted-foreground">Only days with complete judgments for all three top tens count. A dash means insufficient evidence. Historical ratings cover delivered items only.</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left tabular-nums [&_td]:py-2 [&_td]:pr-4 [&_th]:pr-4">
            <thead><tr><th>Evidence</th><th>Ranking</th><th>Days</th><th>Precision@10</th><th>NDCG@10</th></tr></thead>
            <tbody>{Object.entries(data.scores).flatMap(([kind, scores]) => Object.entries(scores).map(([name, score]) =>
              <tr className="border-t" key={kind + name}><td>{kind}</td><td>{name}</td><td>{score.days}</td><td>{pct(score.precision)}</td><td>{score.ndcg?.toFixed(3) ?? "—"}</td></tr>))}</tbody>
          </table>
        </div>
      </section>
      <section>
        <h2 className="text-lg font-semibold">Changes in the latest run</h2>
        {!data.moves.length && <p>No position changes.</p>}
        {data.moves.map((move, i) => <details key={i} className="border-b py-2">
          <summary className="cursor-pointer break-words">{move.positions.baseline ?? "Outside"} → {move.positions.personalized ?? "Outside"} · {move.title}</summary>
          <p>Original position {move.positions.original ?? "outside the list"} · Combined adjustment {move.percent}%</p>
          {Object.entries(move.rules).map(([key, weight]) => <p key={key}>{key} · {weight}%</p>)}
        </details>)}
      </section>
      <section>
        <h2 className="text-lg font-semibold">Daily results</h2>
        <p className="text-muted-foreground">Distinct topics in the top ten appear in original, baseline and personalized order. Approval measures the delivered digest.</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left whitespace-nowrap tabular-nums [&_td]:py-2 [&_td]:pr-4 [&_th]:pr-4">
            <thead><tr>{["Day", "Mode", "Topics", "Violations", "Ratings", "Approval", "Seconds", "Tokens", "USD", "Errors"].map(h => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>{data.history.slice().reverse().map(r => <tr key={r.day} className="border-t">
              <td>{r.day}</td><td>{r.mode}</td><td>{Object.values(r.diversity).join(" / ")}</td><td>{r.leaks}</td><td>{r.votes}</td>
              <td>{pct(r.approval)}</td><td>{r.seconds}</td><td>{r.tokens}</td><td>{r.cost.toFixed(4)}</td><td>{r.errors}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
