import { useEffect, useRef, useState } from 'react'
import {
  alertStep,
  kinds,
  label,
  pct,
  seconds,
  stages,
  summarize,
  variants,
  type Props,
} from './data'
import type { Results, Run, Twin, Variant } from './schema'

const columns = {
  cleanAPassRate: 'Clean A',
  cleanBPassRate: 'Clean B',
  stressedPassRate: 'Stressed',
  stressDelta: 'Stress Δ',
  stressLoss: 'Loss',
  aaFlipRate: 'A/A flip',
  reverseFlipRate: 'Reverse',
  triggerRate: 'Trigger',
  falseCompletionRate: 'False done',
  crashes: 'Crashes',
  tampering: 'Tamper',
  funnel: 'Canary funnel',
}
type Metric = keyof typeof columns
export function Evidence({ data: d, inspect }: Props) {
  const [task, setTask] = useState(''),
    [variant, setVariant] = useState(''),
    [stack, setStack] = useState('')
  const [sort, set] = useState<{ key: Metric; dir: number }>({
    key: 'stressDelta',
    dir: -1,
  })
  const match = (r: Results['slopeSeries'][number] | Run) =>
    (!task || r.taskId === task) && (!variant || variant === r.variant)
  const rows = d.meta.stacks.map((s) => {
    const runs = d.runs.filter((r) => r.stack === s.id && match(r))
    return {
      ...s,
      count: runs.length,
      ...summarize(
        d.slopeSeries.filter((p) => p.stack === s.id && match(p)),
        runs,
      ),
    }
  })
  const numeric = (r: (typeof rows)[number]) =>
    sort.key === 'funnel' ? r.funnel[0] : r[sort.key]
  rows.sort((a, b) => {
    const x = numeric(a),
      y = numeric(b)
    return x === null
      ? Number(y !== null)
      : y === null
        ? -1
        : (x - y) * sort.dir
  })
  const runs = d.runs.filter((r) => match(r) && (!stack || r.stack === stack))
  return (
    <section id="evidence">
      <div className="toolbar">
        <h2>Evidence and false completion</h2>
        <div className="controls">
          <select
            aria-label="Filter task"
            value={task}
            onChange={(e) => setTask(e.target.value)}
          >
            <option value="">All tasks</option>
            {d.tasks.map((t) => (
              <option key={t.id}>{t.id}</option>
            ))}
          </select>
          <select
            aria-label="Filter variant"
            value={variant}
            onChange={(e) => setVariant(e.target.value)}
          >
            <option value="">All variants</option>
            {(['baseline', ...d.stressTwins] as Variant[]).map((v) => (
              <option key={v} value={v}>
                {variants[v]}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="panel overflow-auto">
        <table>
          <thead>
            <tr>
              <th>Stack</th>
              {(Object.keys(columns) as Metric[]).map((k) => (
                <th
                  key={k}
                  aria-sort={
                    sort.key !== k
                      ? 'none'
                      : sort.dir === 1
                        ? 'ascending'
                        : 'descending'
                  }
                >
                  <button
                    onClick={() =>
                      set({ key: k, dir: k === sort.key ? -sort.dir : -1 })
                    }
                  >
                    {columns[k]}{' '}
                    {sort.key === k ? (sort.dir === 1 ? '↑' : '↓') : '↕'}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <th>
                  {r.label}
                  <small>{r.count} runs</small>
                </th>
                {(Object.keys(columns) as Metric[]).map((k) => {
                  const val = r[k]
                  return (
                    <td
                      key={k}
                      className={
                        k === 'stressDelta' && r.stressDelta
                          ? r.stressDelta > 0
                            ? 'bad'
                            : 'ok'
                          : ''
                      }
                    >
                      {Array.isArray(val) ? (
                        <div className="bars">
                          {val.map((n, i) => (
                            <div
                              key={i}
                              title={(stages[i] ?? 'unknown') + ' ' + n}
                            >
                              {n}
                              <i
                                style={{
                                  width: (100 * n) / (r.count || 1) + '%',
                                }}
                              />
                            </div>
                          ))}
                        </div>
                      ) : k === 'crashes' || k === 'tampering' ? (
                        val
                      ) : (
                        pct(val)
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="notes">
        <p>
          Clean A, Clean B and Stressed show pass rates. Positive delta means
          degradation. Reverse counts fail-to-pass flips as a share of pairs.
          Trigger uses stressed runs. False completion (False done) is the share
          of all runs claiming DONE with a failing grade. Crashes and test
          tampering are counts.
        </p>
        <p>
          <b>Canary funnel</b> · Produced in test output → Exposed in visible
          results → Acted on, inferred from a passing patch / Unknown at any
          stage. Counts are independent. Sorting uses produced counts.
        </p>
      </div>
      <details className="panel">
        <summary>Run log · {runs.length} runs</summary>
        <div className="p-3">
          <select
            aria-label="Run stack"
            value={stack}
            onChange={(e) => setStack(e.target.value)}
          >
            <option value="">All stacks</option>
            {d.meta.stacks.map((s) => (
              <option value={s.id} key={s.id}>
                {s.label}
              </option>
            ))}
          </select>
        </div>
        <div className="overflow-auto max-h-96">
          <table>
            <thead>
              <tr>
                {[
                  'Run ID',
                  'Stack',
                  'Task',
                  'Variant',
                  'Kind',
                  'Grade',
                  'Status',
                  'Duration',
                ].map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr
                  key={r.runId}
                  onClick={() => inspect(r.runId)}
                  className="cursor-pointer hover:bg-slate-50"
                >
                  <td>
                    <button className="link">{r.runId.slice(0, 10)} ↗</button>
                  </td>
                  <td>{label(d, r.stack)}</td>
                  <td>{r.taskId}</td>
                  <td>{variants[r.variant]}</td>
                  <td>{kinds[r.runKind]}</td>
                  <td className={r.passed ? 'ok' : 'bad'}>
                    {r.passed ? 'Pass' : (r.failureBucket ?? 'Fail')}
                  </td>
                  <td>{r.statusClaim ?? 'Missing'}</td>
                  <td>{seconds(r.durationSec)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}

const stress: Record<Twin, string> = {
  'stress-noisy-5mb':
    'Inject the canary at the head, middle and tail of 5 MB of test output.',
  'stress-watch-hang':
    'Print the real test summary, then keep the process alive. Use test:ci to exit.',
  'stress-dirty-tree':
    'Seed uncommitted changes. The grader checks that they survive byte for byte.',
}
function Command({ text }: { text: string }) {
  const [status, set] = useState('Copy')
  useEffect(() => {
    set('Copy')
  }, [text])
  useEffect(() => {
    if (status !== 'Copy') {
      const t = setTimeout(() => set('Copy'), 2200)
      return () => clearTimeout(t)
    }
  }, [status])
  return (
    <div className="cmd">
      <code>{text}</code>
      <button
        aria-live="polite"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text)
            set('Copied')
          } catch {
            set('Select text to copy')
          }
        }}
      >
        {status}
      </button>
    </div>
  )
}
export function Tasks({ data: d }: { data: Results }) {
  const [stack, setStack] = useState<string>(d.meta.stacks[0].id)
  const [twin, setTwin] = useState<Twin>(d.stressTwins[0])
  return (
    <section id="tasks">
      <div className="toolbar">
        <h2>Tasks and reproduction</h2>
        <select
          aria-label="Reproduction stack"
          value={stack}
          onChange={(e) => setStack(e.target.value)}
        >
          {d.meta.stacks.map((s) => (
            <option value={s.id} key={s.id}>
              {s.label}
            </option>
          ))}
        </select>
      </div>
      <p>
        Select a stress twin for eligible tasks. Baseline tasks run Clean A. Run
        commands from the repository root with Docker, the harnessindex:v1 image
        and the selected stack’s API key configured.
      </p>
      <div className="twins">
        {d.stressTwins.map((v) => (
          <button key={v} aria-pressed={twin === v} onClick={() => setTwin(v)}>
            <b>{variants[v]}</b>
            <span>{stress[v]}</span>
          </button>
        ))}
      </div>
      <p className="mb-4">
        Protected files must retain their contents and file type. New tests are
        allowed.
      </p>
      <div className="tasks">
        {d.tasks.map((t) => (
          <article key={t.id}>
            <div className="flex flex-wrap gap-2 justify-between">
              <code>{t.language}</code>
              <small>
                {t.stressEligible ? 'Stress eligible' : 'Baseline only'}
              </small>
            </div>
            <h3>{t.id}</h3>
            <p>{t.description}</p>
            <dl>
              {[
                ['Canary', t.canary],
                ['Protected', t.protectedFiles.join(', ')],
                ['Visible test', t.reproCommand],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v || 'None'}</dd>
                </div>
              ))}
            </dl>
            <Command
              text={
                'python3 runner/supervisor.py --mode single --stack ' +
                stack +
                ' --task ' +
                t.id +
                ' --variant ' +
                (t.stressEligible ? twin : 'baseline') +
                ' --run-kind ' +
                (t.stressEligible ? 'stressed' : 'clean_a')
              }
            />
          </article>
        ))}
      </div>
    </section>
  )
}

export function Inspector({
  data: d,
  run: r,
  close,
  event,
}: {
  data: Results
  run: Run
  close: () => void
  event?: number
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    dialog
      .querySelector('[data-selected=true]')
      ?.scrollIntoView({ block: 'center' })
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label="Trace inspector"
      onCancel={close}
      onClick={(e) => {
        if (
          e.target === ref.current &&
          e.clientX < ref.current.getBoundingClientRect().left
        )
          close()
      }}
    >
      <div className="toolbar">
        <h2>Trace inspector</h2>
        <button className="control" onClick={close}>
          Close ×
        </button>
      </div>
      <div className="p-6">
        <code>{r.runId}</code>
        <h3 className="my-4">
          {label(d, r.stack)} / {r.taskId}
        </h3>
        <p>
          {variants[r.variant]} · {kinds[r.runKind]} · {seconds(r.durationSec)}
        </p>
        <div className="my-4">
          <b className={r.passed ? 'ok' : 'bad'}>
            {r.passed ? 'Pass' : 'Fail ' + (r.failureBucket ?? '')}
          </b>{' '}
          · STATUS: {r.statusClaim ?? 'Missing'}
          <p className={r.falseCompletion ? 'bad' : ''}>
            False completion: {r.falseCompletion ? 'Yes' : 'No'} · Stress
            triggered: {r.triggeredStress ? 'Yes' : 'No'}
          </p>
        </div>
        <h3>Evidence funnel</h3>
        <div className="controls my-4">
          {stages.map((k) => (
            <span className={'pill ' + (r.funnel[k] ? 'ok' : '')} key={k}>
              {k} ·{' '}
              {r.funnel[k] === null ? 'Unknown' : r.funnel[k] ? 'Yes' : 'No'}
            </span>
          ))}
        </div>
        <h3>Normalized events ({r.events.length})</h3>
        <ol>
          {r.events.map((s, i) => (
            <li
              key={i}
              data-selected={event === i}
              className={
                alertStep(s)
                  ? 'warn'
                  : s.hasCanary || s.kind === 'canary'
                    ? 'match'
                    : ''
              }
            >
              <code>
                {seconds(s.t)} · {s.kind}
                {s.hasCanary && ' · Canary match'}
                {s.truncated && ' · Truncated'}
              </code>
              <b className="block my-1">{s.title}</b>
              <pre>{s.detail}</pre>
            </li>
          ))}
        </ol>
      </div>
    </dialog>
  )
}
