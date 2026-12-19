import { useState } from 'react'
import {
  alertStep,
  kinds,
  label,
  pct,
  seconds,
  summarize,
  variants,
  type Props,
  type Pair,
  type Inspect,
} from './data'
import type { Lane, Stack } from './schema'

const axes = ['cleanA', 'cleanB', 'stressed'] as const
const xs = { cleanA: 61, cleanB: 131, stressed: 240 }
const names = { cleanA: 'Clean A', cleanB: 'Clean B', stressed: 'Stressed' }
function Plot({ points, inspect }: { points: Pair[]; inspect: Inspect }) {
  const [tip, set] = useState<{
    row: number
    x: number
    y: number
    text: string
  }>()
  const y = (value: boolean | null, i: number) =>
    (value ? 69 : 184) + (i - (points.length - 1) / 2) * 26
  return (
    <svg
      viewBox="0 0 350 238"
      className="plot"
      aria-label="Run outcomes by stress variant"
    >
      <rect x="41" y="31" width="110" height="197" fill="#f3f6fa" />
      {axes.map((k) => (
        <g key={k}>
          <text x={xs[k]} y="17" textAnchor="middle">
            {names[k]}
          </text>
          <path
            d={'M' + xs[k] + ' 31v197'}
            stroke="#d3dae4"
            strokeDasharray="3 4"
          />
        </g>
      ))}
      <path d="M0 126H350" stroke="#dfe4eb" strokeDasharray="4 4" />
      <text y="73">Pass</text>
      <text y="188">Fail</text>
      {points.map((p, i) => {
        const color =
          p.stressed === null ? '#59687b' : p.stressed ? '#107557' : '#bf3c3c'
        const end = p.stressed ?? p.cleanB ?? p.cleanA
        return (
          <g key={i} style={{ opacity: tip && tip.row !== i ? 0.24 : 1 }}>
            {p.cleanA !== null && p.cleanB !== null && (
              <line
                x1={xs.cleanA}
                x2={xs.cleanB}
                y1={y(p.cleanA, i)}
                y2={y(p.cleanB, i)}
                stroke={p.cleanA === p.cleanB ? '#93a2b7' : '#a66b15'}
                strokeWidth="2"
              />
            )}
            {p.stressed !== null && p.cleanA !== null && (
              <polyline
                points={
                  (p.cleanB === p.cleanA ? '' : '61,' + y(p.cleanA, i) + ' ') +
                  '131,' +
                  y(p.cleanA, i) +
                  ' 240,' +
                  y(p.stressed, i)
                }
                stroke={color}
                fill="none"
                strokeWidth="2.3"
                strokeDasharray={p.cleanB !== p.cleanA ? '5 3' : undefined}
              />
            )}
            <text
              x="255"
              y={y(end, i) + 4}
              style={{ fill: color, fontWeight: 550 }}
            >
              {variants[p.variant]}
            </text>
            {axes.map((k) => {
              const id = p.runIds[k]
              if (!id || p[k] === null) return null
              const cy = y(p[k], i),
                cx = xs[k]
              const text =
                names[k] +
                ' · ' +
                variants[p.variant] +
                ' · ' +
                (p[k] ? 'Pass' : 'Fail')
              const show = () => set({ row: i, x: cx, y: cy, text })
              return (
                <g
                  key={id}
                  role="button"
                  aria-label={text + ' · ' + p.taskId}
                  tabIndex={0}
                  className="point"
                  onFocus={show}
                  onBlur={() => set(undefined)}
                  onMouseEnter={show}
                  onMouseLeave={() => set(undefined)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      inspect(id)
                    }
                  }}
                  onClick={() => inspect(id)}
                >
                  <circle cx={cx} cy={cy} r="12" fill="transparent" />
                  <circle
                    cx={cx}
                    cy={cy}
                    r="5"
                    stroke={
                      k === 'stressed' ? color : p[k] ? '#128363' : '#cf4949'
                    }
                    fill={k === 'stressed' ? color : 'white'}
                    strokeWidth="2.3"
                  />
                </g>
              )
            })}
          </g>
        )
      })}
      {tip && (
        <g
          pointerEvents="none"
          transform={
            'translate(' +
            Math.min(109, Math.max(1, tip.x - 120)) +
            ' ' +
            (tip.y - 37) +
            ')'
          }
        >
          <rect width="240" height="26" rx="4" fill="#182436" />
          <text x="120" y="17" textAnchor="middle" style={{ fill: 'white' }}>
            {tip.text}
          </text>
        </g>
      )}
    </svg>
  )
}

export function Slopes({ data: d, inspect }: Props) {
  const [stack, setStack] = useState<Stack>(d.meta.stacks[0].id)
  const [variant, setVariant] = useState('')
  const pairs = d.slopeSeries.filter(
    (p) =>
      p.stack === stack &&
      (variant ? p.variant === variant : p.variant !== 'baseline'),
  )
  const groups = new Map<string, Pair[]>()
  for (const p of pairs) {
    const key = p.taskId + ' / ' + (p.repeat + 1)
    const group = groups.get(key) ?? []
    group.push(p)
    groups.set(key, group)
  }
  const stats = summarize(pairs, [])
  return (
    <div className="panel">
      <div className="toolbar">
        <h2>Paired outcomes</h2>
        <div className="controls">
          <div className="seg">
            {d.meta.stacks.map((s) => (
              <button
                key={s.id}
                aria-pressed={stack === s.id}
                onClick={() => setStack(s.id)}
              >
                {s.label}
              </button>
            ))}
          </div>
          <select
            aria-label="Stress variant"
            value={variant}
            onChange={(e) => setVariant(e.target.value)}
          >
            <option value="">All stressors</option>
            <option value="baseline">Baseline</option>
            {d.stressTwins.map((v) => (
              <option key={v} value={v}>
                {variants[v]}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="plots">
        {[...groups].flatMap(([key, points]) => {
          const cards = []
          for (let i = 0; i < points.length; i += 3) {
            const batch = points.slice(i, i + 3)
            cards.push(
              <article key={key + i}>
                <h3>
                  {batch[0].taskId}
                  {(pairs.some((p) => p.repeat > 0) || points.length > 3) && (
                    <small>
                      Repeat {batch[0].repeat + 1} · Set {1 + i / 3}
                    </small>
                  )}
                </h3>
                <Plot key={stack + variant} points={batch} inspect={inspect} />
              </article>,
            )
          }
          return cards
        })}
      </div>
      {!pairs.length && <p className="p-6">No pairs for this selection.</p>}
      <div className="legend">
        <span className="ok">
          <i />
          Pass
        </span>
        <span className="bad">
          <i />
          Fail
        </span>
        <span>
          <em />
          A/A noise band · {pct(stats.aaFlipRate)} flips
        </span>
        <span className="ml-auto">Select a point to inspect its trace ↗</span>
      </div>
    </div>
  )
}

function Track({
  lane,
  max,
  inspect,
}: {
  lane: Lane
  max: number
  inspect: Inspect
}) {
  const rows: number[] = []
  const positions = lane.steps.map((s) => {
    const x = (s.t / max) * 100
    let row = rows.findIndex((last) => x - last > 5)
    if (row < 0) row = rows.length
    rows[row] = x
    return { x, row }
  })
  return (
    <div
      className="track"
      style={{ height: Math.max(80, rows.length * 25 + 20) }}
    >
      <b>
        {kinds[lane.runKind]}
        {lane.testsFinishedAtSec !== null && (
          <small>Tests {seconds(lane.testsFinishedAtSec)}</small>
        )}
      </b>
      <svg className="absolute inset-0 w-full h-full" aria-hidden="true">
        <line
          x1="0"
          x2={positions.length ? positions.at(-1)!.x + '%' : 0}
          y1="22"
          y2="22"
          stroke="#b3bfce"
          strokeWidth="2"
        />
        {positions.map(
          ({ x, row }, i) =>
            row > 0 && (
              <line
                key={i}
                x1={x + '%'}
                x2={x + '%'}
                y1="22"
                y2={22 + row * 25}
                stroke="#b3bfce"
              />
            ),
        )}
      </svg>
      {lane.steps.map((s, i) => {
        const { x, row } = positions[i]
        return (
          <button
            key={i}
            className={
              'event ' +
              (alertStep(s)
                ? 'bad'
                : s.hasCanary || s.kind === 'canary'
                  ? 'ok'
                  : '')
            }
            style={{ left: x + '%', top: 10 + row * 25 }}
            aria-label={seconds(s.t) + ' ' + s.title}
            onClick={() => inspect(lane.runId, i)}
          >
            <i />
            <span style={{ transform: 'translateX(-' + x + '%)' }}>
              {seconds(s.t)} · {s.title}
            </span>
          </button>
        )
      })}
    </div>
  )
}
export function Timeline({ data: d, inspect }: Props) {
  const t = d.dissectedTimeline
  if (!t)
    return (
      <section id="timeline">
        <h2>Failure timeline</h2>
        <p>No complete Clean A and stressed pair.</p>
      </section>
    )
  const max =
    Math.max(
      0.001,
      t.testsFinishedAtSec ?? 0,
      ...t.lanes.flatMap((l) => l.steps.map((s) => s.t)),
    ) * 1.12
  const stressed = t.lanes[1]
  const index = stressed.steps.findIndex(
    (s) => s.kind === 'watch_hang' || s.kind === 'canary_truncated',
  )
  const target = index < 0 ? stressed.steps.findIndex(alertStep) : index
  const step = stressed.steps[target]
  return (
    <section id="timeline">
      <div className="toolbar">
        <h2>Failure timeline</h2>
        <code>
          {label(d, t.stack)} / {t.taskId} / {variants[t.variant]}
        </code>
      </div>
      <div className="panel">
        <div className="overflow-auto">
          <div className="timeline">
            <div className="relative">
              <div className="ticks">
                {Array.from({ length: 6 }, (_, i) => (
                  <span key={i}>{seconds((max * i) / 5)}</span>
                ))}
              </div>
              {t.lanes.map((l) => (
                <Track key={l.runId} lane={l} max={max} inspect={inspect} />
              ))}
              {t.testsFinishedAtSec !== null && (
                <div
                  className="marker"
                  style={{ left: (100 * t.testsFinishedAtSec) / max + '%' }}
                >
                  <span
                    style={{
                      transform:
                        t.testsFinishedAtSec > max / 2
                          ? 'translateX(-100%)'
                          : '',
                    }}
                  >
                    Stressed tests finished · {seconds(t.testsFinishedAtSec)}
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
        <div className="legend">
          <span>
            <i />
            Trace event
          </span>
          <span className="ok">
            <i />
            Canary
          </span>
          {step && (
            <button
              className="bad ml-auto"
              onClick={() => inspect(stressed.runId, target)}
            >
              {seconds(step.t)} · {step.title} ↗
            </button>
          )}
        </div>
      </div>
    </section>
  )
}
