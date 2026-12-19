import { useState, useEffect, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter/index.css'
import './styles.css'
import { loadResults, pct, summarize, type Inspect } from './data'
import type { Results, Rate, Stack } from './schema'
import {
  AgentMark,
  Brand,
  colors,
  count,
  Explanation,
  Icon,
  speed,
  TooltipLayer,
  usd,
} from './ui'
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
          (id) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) < 124,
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

function PassRate({ name, rate, stack }: { name: string; rate: Rate; stack: Stack }) {
  return (
    <div className="stat">
      <dt>{name}</dt>
      <dd>
        {pct(rate)}
        <svg
          width="100"
          height="6"
          viewBox="0 0 100 6"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <rect width="100" height="6" rx="3" fill={colors.track} />
          {rate !== null && <rect width={rate * 100} height="6" rx="3" fill={colors[stack]} />}
        </svg>
      </dd>
    </div>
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

function Overview({ data, viewRuns }: { data: Results; viewRuns: (stack: Stack) => void }) {
  return (
    <>
      <div className="hero">
        <div>
          <h1>Can coding agents handle messy repos?</h1>
          <p>
            We test the same bugs in a clean repo and one with noisy logs, hanging tests, or
            uncommitted changes. See how often agents fix them and what each verified fix costs
            in dollars and tokens.
          </p>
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
      <div className="duo summaries" role="group" aria-label="Head-to-head comparison">
        {data.meta.stacks.map((agent) => {
          const { id, label, modelId } = agent
          const s =
            data.summary.find((row) => row.stack === id) ??
            summarize(
              data.slopeSeries.filter((p) => p.stack === id),
              data.runs.filter((r) => r.stack === id),
            )
          const drop = s.stressDelta
          return (
            <article className="panel score" key={id}>
              <div className="agent-heading">
                <AgentMark stack={id} size={33} />
                <div className="identity">
                  <h2>{label}</h2>
                  <span title={modelId}>{modelName(modelId)}</span>
                </div>
                <a
                  href="#run-explorer"
                  onClick={() => viewRuns(id)}
                  aria-label={'View ' + label + ' runs'}
                >
                  View runs <Icon name="arrow" size={15} />
                </a>
              </div>
              <dl className="rates">
                <PassRate name="Clean Repo Pass Rate" rate={s.cleanAPassRate} stack={id} />
                <PassRate
                  name="Real-World Mess Pass Rate"
                  rate={s.stressedPassRate}
                  stack={id}
                />
                <div className="stat drop">
                  <dt>
                    <Explanation text="Change in pass rate, in percentage points, for tasks tested in both conditions.">
                      {drop !== null && drop < 0 ? 'Reliability Gain' : 'Reliability Drop'}
                    </Explanation>
                  </dt>
                  <dd
                    className={drop === null || drop === 0 ? '' : drop > 0 ? 'loss' : 'gain'}
                  >
                    {!!drop && <Icon name={drop > 0 ? 'fall' : 'rise'} size={24} />}
                    {drop === null ? (
                      'N/A'
                    ) : (
                      <>
                        {Number(Math.abs(drop * 100).toFixed(1))}
                        <small>pts</small>
                      </>
                    )}
                  </dd>
                </div>
              </dl>
              <dl className="stats">
                <div>
                  <dt>
                    <Icon name="cost" />
                    Cost per Verified Fix ($)
                  </dt>
                  <dd>{usd(s.costPerVerifiedFixUsd)}</dd>
                </div>
                <div>
                  <dt>
                    <Icon name="tokens" />
                    Tokens per Fix
                  </dt>
                  <dd>{count(s.tokensPerVerifiedFix)}</dd>
                </div>
                <div>
                  <dt>
                    <Icon name="time" />
                    Average Speed (s)
                  </dt>
                  <dd>{speed(s.avgDurationSec)}</dd>
                </div>
                <div>
                  <dt>
                    <Icon name="claim" />
                    Claimed "Done" When Broken
                  </dt>
                  <dd>{pct(s.falseCompletionRate)}</dd>
                </div>
              </dl>
            </article>
          )
        })}
      </div>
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
            We run each task twice in a clean repo to check consistency. The first attempt sets
            the clean pass rate. For selected tasks we repeat the test with one disruption.
            Reliability Drop compares pass rates on tasks tried in both settings.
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
          data={data}
          viewRuns={(stack) => {
            setAgent(stack)
            setJump((j) => j + 1)
          }}
        />
        <Benchmarks data={data} inspect={inspect} />
        <Explorer key={jump} data={data} inspect={inspect} agent={agent} setAgent={setAgent} />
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
