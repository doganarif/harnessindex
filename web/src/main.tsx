import { useState, useEffect, useMemo, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter/index.css'
import './styles.css'
import { loadResults, pct, rankedRows, type Rows, type Inspect } from './data'
import type { Results, Rate, Stack } from './schema'
import { AgentMark, Brand, count, Explanation, Icon, speed, TooltipLayer, usd } from './ui'
import { stackColor } from './series'
import { Benchmarks } from './charts'
import { Explorer, Inspector } from './details'

const nav = {
  overview: 'Overview',
  benchmarks: 'Benchmarks',
  'cost-speed': 'Cost & Speed',
  'stress-tests': 'Stress Tests',
  'run-explorer': 'Run Explorer',
}

function Header({ preview }: { preview: boolean }) {
  const [active, setActive] = useState('overview')
  const [open, setOpen] = useState(false)
  const toggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    function update() {
      const current = Object.keys(nav)
        .filter(
          (id) =>
            (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) < 124,
        )
        .pop()
      setActive(current ?? 'overview')
    }
    function dismiss(event: KeyboardEvent) {
      if (event.key === 'Escape' && open) {
        setOpen(false)
        toggle.current?.focus()
      }
    }
    update()
    window.addEventListener('keydown', dismiss)
    window.addEventListener('scroll', update)
    return () => {
      window.removeEventListener('keydown', dismiss)
      window.removeEventListener('scroll', update)
    }
  }, [open])
  return (
    <header
      className="top"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false)
      }}
    >
      <div
        className="wrap mast"
        onClick={(e) => {
          if ((e.target as Element).closest('a')) setOpen(false)
        }}
      >
        <Brand />
        <button
          ref={toggle}
          className="icon-button mobile-nav"
          aria-controls="sections"
          aria-expanded={open}
          aria-label={open ? 'Close navigation' : 'Open navigation'}
          onClick={() => setOpen(!open)}
        >
          <Icon name={open ? 'close' : 'menu'} size={22} />
        </button>
        <nav id="sections" className={open ? 'expanded' : ''} aria-label="Benchmark sections">
          {Object.entries(nav).map(([id, title]) => (
            <a key={id} href={'#' + id} aria-current={active === id ? 'location' : undefined}>
              {title}
            </a>
          ))}
          <a href="/book">Field Guide</a>
        </nav>
        {preview && (
          <span
            className="preview"
            tabIndex={0}
            data-tip="This preview uses simulated runs, token counts, and costs."
            aria-description="Simulated results"
          >
            <i />
            Preview Data
          </span>
        )}
      </div>
    </header>
  )
}

function modelName(id: string) {
  return id
    .replace(
      /^claude-(\w+)-(\d+)-(\d+)$/,
      (_, name, major, minor) =>
        name[0].toUpperCase() + name.slice(1) + ' ' + major + '.' + minor,
    )
    .replace(/^gpt-([\d.]+)-astra$/, 'GPT-$1 Astra')
}

function PassRate({ name, rate, stack }: { name: string; rate: Rate; stack: Stack }) {
  return (
    <td className="board-rate" data-field={name}>
      {pct(rate)}
      <div className="rate-track" aria-hidden="true">
        {rate !== null && (
          <span style={{ width: rate * 100 + '%', backgroundColor: stackColor(stack) }} />
        )}
      </div>
    </td>
  )
}

function Overview({ rows, viewRuns }: { rows: Rows; viewRuns: (stack: Stack) => void }) {
  return (
    <>
      <div className="hero">
        <div>
          <h1>Which coding agent actually fixes broken repos?</h1>
          <p>We test the same bugs in clean and messy repos. Hidden tests check each fix.</p>
        </div>
        <a
          className="control method-link"
          href="#method"
          onClick={() => {
            const method = document.querySelector<HTMLDetailsElement>('#method')
            if (method) method.open = true
          }}
        >
          <Icon name="book" />
          How we test
        </a>
      </div>
      <section className="panel leaderboard" aria-labelledby="board-title">
        <div className="board-heading">
          <h2 id="board-title">Leaderboard</h2>
          <p>Ranked by messy repo pass rate, then by lower cost per fix.</p>
        </div>
        <table aria-labelledby="board-title">
          <thead>
            <tr>
              <th scope="col" aria-label="Rank">
                #
              </th>
              <th scope="col">Agent and model</th>
              <th scope="col">Clean repo</th>
              <th scope="col" aria-sort="descending">
                Messy repo
              </th>
              <th scope="col" aria-label="Matched change in pass rate">
                <Explanation text="Change in pass rate on tasks tried in both settings, in percentage points.">
                  Matched change
                </Explanation>
              </th>
              <th scope="col">Cost / fix</th>
              <th scope="col">Tokens / fix</th>
              <th scope="col">Avg. time</th>
              <th scope="col" aria-label="False completion rate">
                <Explanation text="Share of runs where the agent said it was done but the fix failed verification.">
                  False “Done”
                </Explanation>
              </th>
              <th scope="col" aria-label="Inspect runs" />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ id, label, modelId, stats: s }, index) => {
              const change =
                s.stressDelta === null ? null : Number((-s.stressDelta * 100).toFixed(1))
              return (
                <tr key={id}>
                  <td className="rank">{s.stressedPassRate === null ? 'N/A' : index + 1}</td>
                  <th scope="row">
                    <div className="board-agent">
                      <AgentMark stack={id} size={26} />
                      <div>
                        {label}
                        <small title={modelId}>{modelName(modelId)}</small>
                      </div>
                    </div>
                  </th>
                  <PassRate name="Clean repo" rate={s.cleanAPassRate} stack={id} />
                  <PassRate name="Messy repo" rate={s.stressedPassRate} stack={id} />
                  <td
                    data-field="Matched change"
                    className={!change ? '' : change < 0 ? 'loss' : 'gain'}
                  >
                    {change === null ? 'N/A' : (change > 0 ? '+' : '') + change + ' pts'}
                  </td>
                  <td data-field="Cost / fix">{usd(s.costPerVerifiedFixUsd)}</td>
                  <td data-field="Tokens / fix">{count(s.tokensPerVerifiedFix)}</td>
                  <td data-field="Avg. time">{speed(s.avgDurationSec)}</td>
                  <td data-field="False “Done”">{pct(s.falseCompletionRate)}</td>
                  <td>
                    <a
                      href="#run-explorer"
                      onClick={() => viewRuns(id)}
                      aria-label={'View ' + label + ' runs'}
                    >
                      Runs <Icon name="arrow" size={15} />
                    </a>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </section>
    </>
  )
}

function Method({ data }: { data: Results }) {
  return (
    <details id="method" className="panel method">
      <summary>How we test and calculate results</summary>
      <div className="notes">
        <div>
          <h3>Same bug, different surroundings</h3>
          <p>
            We run each task twice in a clean repo to check consistency. The first attempt
            sets the clean pass rate. For selected tasks we repeat the test with one
            disruption. Matched change compares only tasks tried in both settings. A negative
            value means fewer fixes passed in messy repos.
          </p>
        </div>
        <div>
          <h3>What counts as a fix?</h3>
          <p>
            A separate grader checks the result with hidden tests. Protected files must stay
            intact. If the agent says it’s done but the grader rejects the fix, that counts
            against the agent, even if its own tests passed.
          </p>
        </div>
        <div>
          <h3>What does a fix cost?</h3>
          <p>
            We divide all recorded spending and tokens, including failed attempts, by the
            number of verified fixes. Missing usage is excluded. We use reported costs when
            available and estimate the rest from token use. Time is the average across all
            attempts.
          </p>
        </div>
      </div>
      {data.meta.isExampleData && (
        <p className="simulation">
          These preview runs simulate agent activity, token use and costs. They illustrate the
          benchmark and don’t rank live agents.
        </p>
      )}
      <a className="control" href="/data/results.json" download>
        <Icon name="download" />
        Download results JSON
      </a>
    </details>
  )
}

function Dashboard({ data }: { data: Results }) {
  const rows = useMemo(() => rankedRows(data), [data])
  const [selected, set] = useState<{ id: string; event?: number }>()
  const [agent, setAgent] = useState('')
  const [jump, setJump] = useState(0)
  const inspect: Inspect = (id, event) => set({ id, event })
  const run = data.runs.find((r) => r.runId === selected?.id)
  useEffect(() => {
    const target = document.getElementById(location.hash.slice(1))
    if (target instanceof HTMLDetailsElement) target.open = true
    if (!target) return
    const frame = requestAnimationFrame(() => target.scrollIntoView({ behavior: 'instant' }))
    return () => cancelAnimationFrame(frame)
  }, [])
  return (
    <>
      <Header preview={data.meta.isExampleData} />
      <main className="wrap" id="overview">
        <Overview
          rows={rows}
          viewRuns={(stack) => {
            setAgent(stack)
            setJump((j) => j + 1)
          }}
        />
        <Benchmarks rows={rows} data={data} inspect={inspect} />
        <Explorer
          key={jump}
          data={data}
          inspect={inspect}
          agent={agent}
          setAgent={setAgent}
        />
        <Method data={data} />
        <footer>
          <Brand />
          <a href="#overview">
            Back to overview <Icon name="up" size={15} />
          </a>
        </footer>
      </main>
      <TooltipLayer />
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
    <div className="wrap loading" role="status">
      <Brand />
      {error ? (
        <>
          <h2>Could not load results</h2>
          <p>{error}</p>
          <button className="control" onClick={load}>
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
