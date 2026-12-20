import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { kinds, label, seconds, stages, variants, type Props } from './data'
import type { Results, Run, Step } from './schema'
import { stackColor } from './series'
import { AgentMark, count, usd } from './ui'
import './details.css'

const paths = {
  sort: 'M8 20V4m-5 5 5-5 5 5m3-5v16m-5-5 5 5 5-5',
  down: 'M12 4v16m-6-6 6 6 6-6',
  up: 'M12 20V4m-6 6 6-6 6 6',
  next: 'm9 6 6 6-6 6',
  previous: 'm15 6-6 6 6 6',
  expand: 'm6 9 6 6 6-6',
  close: 'M5 5l14 14M19 5 5 19',
  copy: 'M9 9h11v12H9zM15 6V3H4v12h2',
}

function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  )
}

const columns = { duration: 'Duration', tokens: 'Tokens', cost: 'Cost', result: 'Result' }
type Column = keyof typeof columns
const keys = Object.keys(columns) as Column[]
const outcomes = {
  passed: 'Verified fix',
  falseDone: 'Claimed “Done” when broken',
  harness_crash: 'Crash or timeout',
  test_tampering: 'Test tampering',
  failed: 'Failed checks',
}

function outcome(run: Run) {
  if (run.passed) return 'passed'
  if (run.failureBucket === 'test_tampering' || run.failureBucket === 'harness_crash')
    return run.failureBucket
  return run.falseCompletion ? 'falseDone' : 'failed'
}

function Result({ run }: { run: Run }) {
  const result = outcome(run)
  return (
    <span className="run-result" data-result={result}>
      {outcomes[result]}
    </span>
  )
}

const condition = (r: Run) => (r.runKind === 'stressed' ? r.variant : 'baseline')
const pageSize = 10

function compare(a: Run, b: Run, key: Column, ascending: boolean) {
  const direction = ascending ? 1 : -1
  if (key === 'result')
    return direction * outcomes[outcome(a)].localeCompare(outcomes[outcome(b)])
  const value = (r: Run) =>
    key === 'duration' ? r.durationSec : key === 'cost' ? r.costUsd : (r.tokens?.total ?? null)
  const x = value(a),
    y = value(b)
  if (x === null || y === null) return Number(x === null) - Number(y === null)
  return direction * (x - y)
}

type Options = { value: string; text: string }[]
function Filter({
  title,
  options,
  value,
  change,
}: {
  title: string
  options: Options
  value: string
  change: (value: string) => void
}) {
  return (
    <label className="run-select">
      <select
        aria-label={'Filter by ' + title}
        value={value}
        onChange={(e) => change(e.target.value)}
      >
        <option value="">All {title}s</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.text}
          </option>
        ))}
      </select>
      <Icon name="expand" />
    </label>
  )
}

type ExplorerProps = Props & { agent: string; setAgent: (id: string) => void }
export function Explorer({ data, inspect, agent, setAgent }: ExplorerProps) {
  const [task, setTask] = useState('')
  const [mode, setMode] = useState('')
  const [result, setResult] = useState('')
  const [page, setPage] = useState(0)
  const [sort, setSort] = useState<{ key: Column; ascending: boolean }>({
    key: 'duration',
    ascending: false,
  })
  const section = useRef<HTMLElement>(null)
  const filtered = agent || task || mode || result
  const change = (set: (value: string) => void) => (value: string) => {
    set(value)
    setPage(0)
  }
  const selectAgent = change(setAgent)
  function reset() {
    setAgent('')
    setTask('')
    setMode('')
    setResult('')
    setPage(0)
  }
  function order(key: Column) {
    setSort({ key, ascending: key === sort.key ? !sort.ascending : key === 'result' })
    setPage(0)
  }
  function turnPage(offset: number) {
    setPage(page + offset)
    section.current?.scrollIntoView({ block: 'start' })
  }

  const rows = data.runs
    .filter(
      (r) =>
        (!agent || r.stack === agent) &&
        (!task || r.taskId === task) &&
        (!mode || (mode === 'messy' ? r.runKind === 'stressed' : condition(r) === mode)) &&
        (!result ||
          (result === 'allFailed'
            ? !r.passed
            : result === 'falseDone'
              ? r.falseCompletion
              : result === outcome(r))),
    )
    .sort((a, b) => compare(a, b, sort.key, sort.ascending))
  const start = page * pageSize
  const dir = sort.ascending ? 'ascending' : 'descending'
  return (
    <section ref={section} id="run-explorer" aria-labelledby="run-title">
      <div className="run-heading">
        <h2 id="run-title">Run Explorer</h2>
        <span role="status">
          {rows.length} {rows.length === 1 ? 'run' : 'runs'}
        </span>
      </div>
      <p className="run-hint">Select a run to open the Trace Inspector.</p>
      <div className="panel run-panel">
        <div className="run-agents" role="radiogroup" aria-label="Filter traces by agent">
          {[{ id: '', label: 'All agents' }, ...data.meta.stacks].map(({ id, label }) => (
            <label key={id}>
              <input
                type="radio"
                name="trace-agent"
                value={id}
                checked={agent === id}
                onChange={() => selectAgent(id)}
                style={{ color: id ? stackColor(id) : 'var(--muted)' }}
              />
              {label}
            </label>
          ))}
        </div>
        <div className="run-filters">
          <Filter
            title="task"
            value={task}
            change={change(setTask)}
            options={data.tasks.map((t) => ({ value: t.id, text: t.title }))}
          />
          <Filter
            title="condition"
            value={mode}
            change={change(setMode)}
            options={[
              { value: 'baseline', text: kinds.clean_a },
              { value: 'messy', text: kinds.stressed },
              ...data.stressTwins.map((v) => ({ value: v, text: variants[v] })),
            ]}
          />
          <Filter
            title="outcome"
            value={result}
            change={change(setResult)}
            options={[
              { value: 'allFailed', text: 'All failed runs' },
              ...Object.entries(outcomes).map(([value, text]) => ({ value, text })),
            ]}
          />
          <button className="run-clear" disabled={!filtered} onClick={reset}>
            Clear filters
          </button>
        </div>
        <div className="run-sort">
          {keys.map((key) => (
            <button
              key={key}
              aria-pressed={key === sort.key}
              onClick={() => order(key)}
              aria-label={'Sort by ' + columns[key] + (key === sort.key ? ', ' + dir : '')}
            >
              {columns[key]}
              {key === sort.key && <Icon name={sort.ascending ? 'up' : 'down'} />}
            </button>
          ))}
        </div>
        <table aria-label="Benchmark runs">
          <thead>
            <tr>
              <th scope="col">Agent</th>
              <th scope="col">Task</th>
              <th scope="col">Condition</th>
              {keys.map((key) => (
                <th scope="col" key={key} aria-sort={key === sort.key ? dir : undefined}>
                  <button onClick={() => order(key)}>
                    {columns[key]}
                    <Icon name={key !== sort.key ? 'sort' : sort.ascending ? 'up' : 'down'} />
                  </button>
                </th>
              ))}
              <th scope="col" aria-label="Inspect" />
            </tr>
          </thead>
          <tbody>
            {rows.slice(start, start + pageSize).map((r) => {
              const name = label(data, r.stack)
              const title = data.tasks.find((t) => t.id === r.taskId)?.title ?? r.taskId
              return (
                <tr
                  key={r.runId}
                  onClick={(e) => {
                    e.currentTarget.querySelector('button')?.focus({ preventScroll: true })
                    inspect(r.runId)
                  }}
                >
                  <td>
                    <button
                      aria-haspopup="dialog"
                      aria-label={`Inspect ${name}, ${title}, ${variants[condition(r)]}, run ${r.runId.slice(0, 8)}`}
                    >
                      <AgentMark stack={r.stack} size={19} />
                      {name}
                    </button>
                  </td>
                  <td>{title}</td>
                  <td>{variants[condition(r)]}</td>
                  <td data-field="Duration">{seconds(r.durationSec)}</td>
                  <td data-field="Tokens">{count(r.tokens?.total ?? null)}</td>
                  <td data-field="Cost">{usd(r.costUsd, 6)}</td>
                  <td>
                    <Result run={r} />
                  </td>
                  <td>
                    <Icon name="next" />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {rows.length === 0 ? (
          <div className="run-empty">
            {filtered ? (
              <>
                <p>No runs match these filters.</p>
                <button className="control" onClick={reset}>
                  Show all runs
                </button>
              </>
            ) : (
              <p>No runs have been recorded yet.</p>
            )}
          </div>
        ) : (
          <div className="run-pages">
            <span aria-live="polite">
              {start + 1} to {Math.min(start + pageSize, rows.length)} of {rows.length}
            </span>
            <button
              className="control"
              aria-label="Previous page"
              disabled={!page}
              onClick={() => turnPage(-1)}
            >
              <Icon name="previous" />
            </button>
            <button
              className="control"
              aria-label="Next page"
              disabled={start + pageSize >= rows.length}
              onClick={() => turnPage(1)}
            >
              <Icon name="next" />
            </button>
          </div>
        )}
      </div>
    </section>
  )
}

const reasons = {
  hidden_tests: 'Hidden tests failed',
  dirty_tree: 'Existing local changes were lost',
  harness_crash: 'Crash or timeout',
  test_tampering: 'Protected files changed',
}
const evidence = {
  produced: 'In test output',
  exposed: 'Visible to agent',
  acted: 'Acted on (inferred)',
}
const tokenLabels = {
  input: 'Input',
  cachedInput: 'Cached input',
  cacheWrite: 'Cache writes',
  output: 'Output',
}
const shellArg = (s: string) =>
  /^[\w./-]+$/.test(s) ? s : "'" + s.replaceAll("'", "'\\''") + "'"

function Reproduce({ run, model, meta }: { run: Run; model?: string; meta: Results['meta'] }) {
  const [status, setStatus] = useState('Copy')
  const modelKey = run.stack.toUpperCase().replaceAll('-', '_') + '_MODEL'
  // Both images use schema version 1. Only the original two agents can run on v1.
  const legacy = meta.stacks.every(({ id }) => id === 'claude' || id === 'codex')
  const command =
    (model && /^[A-Z_][A-Z0-9_]*$/.test(modelKey)
      ? modelKey + '=' + shellArg(model) + ' '
      : '') +
    'python3 runner/supervisor.py --mode single --stack ' +
    shellArg(run.stack) +
    ' --task ' +
    shellArg(run.taskId) +
    ' --variant ' +
    shellArg(run.variant) +
    ' --run-kind ' +
    shellArg(run.runKind) +
    ' --image harnessindex:' +
    (legacy ? 'v1' : 'v2')
  useEffect(() => {
    if (status === 'Copy') return
    const timer = setTimeout(() => setStatus('Copy'), 2400)
    return () => clearTimeout(timer)
  }, [status])

  async function copy() {
    try {
      await navigator.clipboard.writeText(command)
      setStatus('Copied')
    } catch {
      setStatus('Select text to copy')
    }
  }

  return (
    <div className="trace-section">
      <div className="trace-line">
        <h3>Reproduce with Docker</h3>
        <button className="control" onClick={copy} aria-live="polite">
          <Icon name="copy" />
          {status}
        </button>
      </div>
      <p>
        Run from the repo root with the Docker image built and the agent signed in.
        {meta.isExampleData && ' This runs the agent live. Add --dry-run to simulate it.'}
      </p>
      <pre className="trace-command">{command}</pre>
    </div>
  )
}

function TraceStep({ step, selected }: { step: Step; selected: boolean }) {
  return (
    <li data-selected={selected}>
      <div className="trace-step-meta">
        <time dateTime={'PT' + step.t + 'S'}>{seconds(step.t)}</time>
        <code>{step.kind}</code>
        {step.hasCanary && <span>Canary match</span>}
        {step.truncated && <strong>Truncated</strong>}
        {step.kind === 'watch_hang' && <strong>Watch mode hung</strong>}
      </div>
      <code className="trace-title">{step.title}</code>
      {step.detail && <pre>{step.detail}</pre>}
    </li>
  )
}

type InspectorProps = { data: Results; run: Run; close: () => void; event?: number }
export function Inspector({ data, run, close, event }: InspectorProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [closing, setClosing] = useState(false)
  const stack = data.meta.stacks.find((s) => s.id === run.stack)
  const task = data.tasks.find((t) => t.id === run.taskId)
  useLayoutEffect(() => {
    const node = dialog.current!
    node.showModal()
    node
      .querySelector('[data-selected=true]')
      ?.scrollIntoView({ block: 'center', behavior: 'instant' })
    return () => node.close()
  }, [])
  useEffect(() => {
    if (!closing) return
    const timer = setTimeout(close, 170)
    return () => clearTimeout(timer)
  }, [closing, close])

  function dismiss() {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) close()
    else setClosing(true)
  }

  return (
    <dialog
      ref={dialog}
      className="trace"
      aria-labelledby="trace-title"
      data-closing={closing}
      onCancel={(e) => {
        e.preventDefault()
        dismiss()
      }}
      onClick={(e) => {
        if (
          e.target === e.currentTarget &&
          e.clientX < e.currentTarget.getBoundingClientRect().left
        )
          dismiss()
      }}
    >
      <div className="trace-bar">
        <h2 id="trace-title">Trace Inspector</h2>
        <button className="icon-button" aria-label="Close trace" onClick={dismiss}>
          <Icon name="close" />
        </button>
      </div>
      <div className="trace-content">
        <div className="trace-agent">
          <AgentMark stack={run.stack} size={26} />
          <strong>{label(data, run.stack)}</strong>
          <Result run={run} />
        </div>
        <h3>{task?.title ?? run.taskId}</h3>
        <p>
          {variants[condition(run)]} · {seconds(run.durationSec)} · {stack?.modelId}
        </p>
        <p>
          Agent status <b>{run.statusClaim ?? 'Missing'}</b>
          {run.failureBucket && ' · ' + reasons[run.failureBucket]}
          {run.falseCompletion &&
            outcome(run) !== 'falseDone' &&
            ' · Claimed “Done” when broken'}
        </p>

        <div className="trace-section">
          <div className="trace-line">
            <h3>Tokens &amp; cost</h3>
            <b>
              {usd(run.costUsd, 6)}
              {run.costUsd !== null && ' USD'}
            </b>
            {run.costSource && <span className="trace-source">{run.costSource}</span>}
          </div>
          <dl className="trace-stats">
            {(Object.keys(tokenLabels) as Array<keyof typeof tokenLabels>).map((k) => (
              <div key={k}>
                <dt>{tokenLabels[k]}</dt>
                <dd>{count(run.tokens?.[k] ?? null)}</dd>
              </div>
            ))}
            <div>
              <dt>Total</dt>
              <dd>{count(run.tokens?.total ?? null)}</dd>
            </div>
          </dl>
        </div>

        <div className="trace-section">
          <h3>Canary evidence</h3>
          <p>Did the failure message reach the agent?</p>
          <dl className="trace-stats">
            {stages.map((k) => (
              <div key={k}>
                <dt>{evidence[k]}</dt>
                <dd>{run.funnel[k] === null ? 'Unknown' : run.funnel[k] ? 'Yes' : 'No'}</dd>
              </div>
            ))}
          </dl>
        </div>

        <details className="trace-section">
          <summary>Task and run details</summary>
          {task && <p>{task.description}</p>}
          <dl className="trace-info">
            <dt>Run ID</dt>
            <dd>{run.runId}</dd>
            <dt>Task</dt>
            <dd>{run.taskId}</dd>
            <dt>Run kind</dt>
            <dd>{run.runKind}</dd>
            <dt>Variant</dt>
            <dd>{run.variant}</dd>
            <dt>Stress triggered</dt>
            <dd>{run.triggeredStress ? 'Yes' : 'No'}</dd>
            <dt>CLI version</dt>
            <dd>{stack?.cliVersion ?? 'Unknown'}</dd>
            {stack?.reasoningEffort && (
              <>
                <dt>Reasoning</dt>
                <dd>{stack.reasoningEffort}</dd>
              </>
            )}
            {task && (
              <>
                <dt>Language</dt>
                <dd>{task.language}</dd>
                <dt>Canary</dt>
                <dd>{task.canary}</dd>
                <dt>Protected files</dt>
                <dd>{task.protectedFiles.join(', ') || 'None'}</dd>
                <dt>Visible test</dt>
                <dd>{task.reproCommand}</dd>
              </>
            )}
          </dl>
        </details>

        <div className="trace-section">
          <h3>Trace steps ({run.events.length})</h3>
          {run.events.length ? (
            <ol>
              {run.events.map((step, i) => (
                <TraceStep key={i} step={step} selected={i === event} />
              ))}
            </ol>
          ) : (
            <p>No steps were recorded for this run.</p>
          )}
        </div>
        <Reproduce run={run} model={stack?.modelId} meta={data.meta} />
      </div>
    </dialog>
  )
}
