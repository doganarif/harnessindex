import { useState, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter/index.css'
import './styles.css'
import { loadResults, pct, summarize } from './data'
import type { Results } from './schema'
import { Slopes, Timeline } from './charts'
import { Evidence, Tasks, Inspector } from './details'

const nav = {
  overview: 'Overview',
  timeline: 'Timeline',
  evidence: 'Evidence',
  tasks: 'Tasks',
  method: 'Methodology',
}
function Header() {
  const [active, set] = useState('overview')
  useEffect(() => {
    function update() {
      const current = Object.keys(nav)
        .filter(
          (k) =>
            (document.getElementById(k)?.getBoundingClientRect().top ??
              Infinity) < 120,
        )
        .pop()
      set(
        window.scrollY + innerHeight >=
          document.documentElement.scrollHeight - 2
          ? 'method'
          : (current ?? 'overview'),
      )
    }
    update()
    window.addEventListener('scroll', update)
    return () => window.removeEventListener('scroll', update)
  }, [])
  return (
    <header>
      <div className="wrap mast">
        <a className="brand" href="#overview">
          <svg width="29" height="27" viewBox="0 0 29 27" aria-hidden="true">
            <path
              fill="currentColor"
              d="M5 1h6L6 26H0zm18 0h6l-5 25h-6zM13 10h6l-1.4 7h-6z"
            />
          </svg>
          harnessindex<span>.dev</span>
        </a>
        <nav>
          {Object.entries(nav).map(([k, v]) => (
            <a
              key={k}
              href={'#' + k}
              aria-current={active === k ? 'location' : undefined}
            >
              {v}
            </a>
          ))}
        </nav>
        <a className="control download" href="/data/results.json" download>
          <svg
            width="16"
            height="16"
            viewBox="0 0 20 20"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
          >
            <path d="M10 2v10m-4-4 4 4 4-4M3 12v5h14v-5" />
          </svg>
          Results JSON
        </a>
      </div>
    </header>
  )
}

function Overview({ data: d }: { data: Results }) {
  const { meta: m } = d
  const fixes = d.slopeSeries.filter((p) => p.cleanA && p.stressed !== null)
  const lost = fixes.filter((p) => !p.stressed).length
  return (
    <>
      <div className="stamp">
        <span className={m.isExampleData ? 'notice' : 'ok'}>
          <i />
          {m.isExampleData
            ? 'Example dry-run dataset; verified container runs pending'
            : 'Verified container runs'}
        </span>
        <div className="flex flex-wrap gap-x-5 gap-y-1">
          <span>
            Generated{' '}
            <b>{new Date(m.generatedAt).toISOString().slice(0, 10)}</b>
          </span>
          <span>
            Commit <b title={m.frozenCommit}>{m.frozenCommit.slice(0, 8)}</b>
          </span>
          <b>{m.totalRuns} runs</b>
        </div>
      </div>
      <div className="hero">
        <div>
          <p className="eyebrow">Operational stress loss</p>
          <h1>
            Nothing about the bug changed.
            <br />
            {fixes.length ? (
              <>
                <span className={lost ? 'bad' : ''}>
                  {lost} of {fixes.length}
                </span>{' '}
                {fixes.length === 1 ? 'fix' : 'fixes'} disappeared.
              </>
            ) : (
              'No paired clean passes.'
            )}
          </h1>
          <p>
            A lost fix passed Clean A and failed under stress. The hidden tests
            stayed the same.
          </p>
        </div>
        <aside>
          <div className="flex justify-between">
            <strong>Stack configuration</strong>
            <strong title="Forward flip rate above the clean A/A flip rate">
              Stress loss
            </strong>
          </div>
          {m.stacks.map((s) => {
            const stats =
              d.summary.find((r) => r.stack === s.id) ??
              summarize(
                d.slopeSeries.filter((p) => p.stack === s.id),
                [],
              )
            return (
              <div key={s.id} className="config">
                <div>
                  <b>{s.label}</b> <code>{s.cliVersion}</code>
                  <small>
                    {s.modelId}
                    {s.reasoningEffort && ' / ' + s.reasoningEffort}
                  </small>
                </div>
                <b className={stats.stressLoss ? 'bad' : ''}>
                  {pct(stats.stressLoss)}
                </b>
              </div>
            )
          })}
        </aside>
      </div>
    </>
  )
}

function Dashboard({ data }: { data: Results }) {
  const [selected, set] = useState<{ id: string; event?: number }>()
  const inspect = (id: string, event?: number) => set({ id, event })
  const run = data.runs.find((r) => r.runId === selected?.id)
  return (
    <>
      <Header />
      <main className="wrap" id="overview">
        <Overview data={data} />
        <Slopes data={data} inspect={inspect} />
        <Timeline data={data} inspect={inspect} />
        <Evidence data={data} inspect={inspect} />
        <Tasks data={data} />
        <section id="method">
          <h2>Methodology</h2>
          <div className="methods">
            <div>
              <h3>Paired runs</h3>
              <p>
                Each stack combines a CLI and model. Clean A and B repeat the
                task to measure disagreement. Only the stressed run receives the
                twin. Hidden tests and the bug stay fixed.
              </p>
            </div>
            <div>
              <h3>Stress loss</h3>
              <p>
                Forward flips are Clean A passes that fail under stress. Reverse
                flips go from fail to pass. Both rates use complete A/stressed
                pairs. Delta subtracts reverse from forward. Loss subtracts the
                A/A flip rate from forward, floored at zero.
              </p>
            </div>
            <div>
              <h3>Grading and integrity</h3>
              <p>
                Container runs use fresh workspaces. Hidden grading runs
                separately after exit. Editing, replacing or deleting protected
                files fails the run. A missing final event counts as a crash.
                Dry runs simulate CLI traces.
              </p>
            </div>
          </div>
        </section>
        <footer className="flex justify-between">
          <b>harnessindex.dev</b>
          <a href="#overview">Back to overview ↑</a>
        </footer>
      </main>
      {run && (
        <Inspector
          data={data}
          run={run}
          event={selected?.event}
          close={() => set(undefined)}
        />
      )}
    </>
  )
}

function App() {
  const [data, set] = useState<Results>()
  const [error, fail] = useState('')
  function load() {
    fail('')
    loadResults()
      .then(set)
      .catch((e) => fail(String(e)))
  }
  useEffect(load, [])
  if (data) return <Dashboard data={data} />
  return (
    <div className="wrap py-16" role="status">
      {error ? (
        <>
          <h2>Could not load results</h2>
          <p>{error}</p>
          <button className="control mt-4" onClick={load}>
            Retry
          </button>
        </>
      ) : (
        'Loading benchmark results…'
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
