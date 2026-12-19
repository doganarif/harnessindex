import { pct, rate, summarize, type Props } from './data'
import type { Run, Stack, Summary, Twin } from './schema'
import { colors as c, count, speed, usd } from './ui'
import { Chart, Plot, Mark } from './plot'
import { Timeline } from './timeline'

type Row = { id: Stack; label: string; runs: Run[]; stats: Omit<Summary, 'stack'> }
type Graph = { w: number; rows: Row[] }

function PassRates({ w, rows }: Graph) {
  const mobile = w < 425
  const x = mobile ? 2 : 122
  const length = w - x - 55
  const step = mobile ? 116 : 99
  const start = mobile ? 66 : 48
  const bottom = start + step * 2 - (mobile ? 40 : 23)
  return (
    <Plot w={w} h={bottom + 31} label="Pass rates by condition and agent">
      {rows.map(({ id, label }, i) => (
        <g key={id} transform={'translate(' + i * 132 + ' 3)'}>
          <rect width="12" height="12" y="1" rx="3" fill={c[id]} />
          <text x="19" y="12">
            {label}
          </text>
        </g>
      ))}
      {[0, 25, 50, 75, 100].map((t) => {
        const tx = x + (length * t) / 100
        return (
          <g key={t}>
            {[0, 1].map((j) => (
              <path
                key={j}
                stroke={c.grid}
                d={'M' + tx + ' ' + (start + step * j - 8) + 'v84'}
                strokeDasharray={t ? '3 4' : undefined}
              />
            ))}
            <text
              x={tx}
              y={bottom + 20}
              textAnchor={mobile && !t ? 'start' : 'middle'}
              fontSize="12"
              fill={c.muted}
            >
              {t}%
            </text>
          </g>
        )
      })}
      {['Clean Repo', 'Real-World Mess'].map((condition, j) => {
        const y = start + j * step
        return (
          <g key={condition}>
            <text y={mobile ? y - 13 : y + 38} fontWeight={600}>
              {condition}
            </text>
            {rows.map(({ id, label, stats, runs }, i) => {
              const pass = j ? stats.stressedPassRate : stats.cleanAPassRate
              const attempts = runs.filter((r) => r.runKind === (j ? 'stressed' : 'clean_a'))
              const bar = (pass ?? 0) * length
              const line = y + i * 37
              return (
                <Mark
                  key={id}
                  tip={
                    label +
                    ' · ' +
                    condition +
                    '\n' +
                    pct(pass) +
                    ' passed (' +
                    attempts.filter((r) => r.passed).length +
                    ' of ' +
                    attempts.length +
                    ')'
                  }
                >
                  <rect x={x} y={line} width={length} height="29" fill="transparent" />
                  <rect x={x} y={line} width={bar} height="29" rx="4" fill={c[id]} />
                  <text x={x + bar + 7} y={line + 20} fontSize="14" fontWeight={680}>
                    {pct(pass)}
                  </text>
                </Mark>
              )
            })}
          </g>
        )
      })}
    </Plot>
  )
}

function CostPlot({ w, rows }: Graph) {
  const valid = rows.filter(
    ({ stats: s }) => s.costPerVerifiedFixUsd !== null && s.stressedPassRate !== null,
  )
  const max = Math.max(...valid.map((r) => r.stats.costPerVerifiedFixUsd!), 0.00001)
  const unit = Math.pow(10, Math.floor(Math.log10(max / 4)))
  const tick = ([1, 2, 2.5, 5, 10, 20].find((n) => n * unit * 4 >= max * 1.08) ?? 20) * unit
  const compact = w < 440
  const x = compact ? 43 : 53
  const y = compact ? 111 : 32
  const end = w - (max >= 100 || max < 0.01 ? 36 : 24)
  const bottom = compact ? 289 : 216
  const points = valid
    .map(({ id, label, stats: s }) => ({
      id,
      label,
      stats: s,
      px: x + ((end - x) * s.costPerVerifiedFixUsd!) / (4 * tick),
      py: bottom - (bottom - y) * s.stressedPassRate!,
    }))
    .sort((a, b) => a.px - b.px)
  const overlap =
    points.length === 2 &&
    Math.abs(points[1].px - points[0].px) < 16 &&
    Math.abs(points[1].py - points[0].py) < 16
  const tickLabel = (price: number) =>
    price === 0
      ? '$0'
      : price < 0.000001
        ? '$' + price.toExponential(0)
        : price >= 1000
          ? '$' + Number((price / 1000).toPrecision(3)) + 'k'
          : usd(price, price < 0.1 ? 6 : 3)
  return (
    <Plot
      w={w}
      h={bottom + 58}
      label="Cost per verified fix against real-world mess pass rate"
    >
      <text y={y - 17} fill={c.muted} fontSize="12">
        Real-World Mess Pass Rate
      </text>
      {[0, 1, 2, 3, 4].map((t) => {
        const tx = x + ((end - x) * t) / 4
        const ty = bottom - ((bottom - y) * t) / 4
        const ticks = compact && (max >= 100 || max < 0.05)
        return (
          <g key={t} fill={c.muted} fontSize="12">
            <path
              d={'M' + x + ' ' + ty + 'H' + end}
              stroke={c.grid}
              strokeDasharray={t ? '3 4' : undefined}
            />
            <text x={x - 9} y={ty + 4} textAnchor="end">
              {t * 25}%
            </text>
            {(!ticks || t % 2 === 0) && (
              <>
                <path
                  d={'M' + tx + ' ' + y + 'V' + bottom}
                  stroke={c.grid}
                  strokeDasharray={t ? '3 4' : undefined}
                />
                <text x={tx} y={bottom + 22} textAnchor="middle">
                  {t ? tickLabel(t * tick) : '$0'}
                </text>
              </>
            )}
          </g>
        )
      })}
      <text x={(x + end) / 2} y={bottom + 51} fontSize="12" textAnchor="middle" fill={c.muted}>
        Cost per Verified Fix ($)
      </text>
      {points.map(({ id, label, stats: s, px, py }, i) => {
        const cost = usd(s.costPerVerifiedFixUsd)
        const pass = pct(s.stressedPassRate)
        const tokens = count(s.tokensPerVerifiedFix) + ' tokens'
        const time = speed(s.avgDurationSec)
        const below = py < y + 80
        const slot = (end - x) / points.length
        const lx = compact
          ? ((i + 0.5) * w) / points.length
          : Math.max(x + i * slot + 74, Math.min(x + (i + 1) * slot - 74, px))
        const ly = compact ? 14 : py + (below ? 35 : -58)
        return (
          <Mark
            key={id}
            tip={
              label +
              ' · ' +
              pass +
              ' passed\n' +
              cost +
              ' per verified fix\n' +
              tokens +
              ' per fix · ' +
              time +
              ' per run'
            }
          >
            <path
              d={'M' + px + ' ' + py + 'V' + bottom}
              stroke={c[id]}
              strokeDasharray="4 4"
              opacity=".65"
            />
            {!compact && (
              <path
                d={'M' + px + ' ' + py + 'L' + lx + ' ' + (ly + (below ? -19 : 47))}
                stroke={c[id]}
                fill="none"
              />
            )}
            <g transform={'translate(' + lx + ' ' + ly + ')'} textAnchor="middle">
              {!compact && (
                <rect x="-73" y="-14" width="146" height="57" fill="white" opacity=".95" />
              )}
              {compact && <circle cx="-50" cy="-4" r="4" fill={c[id]} />}
              <text fontSize={compact ? 12 : 14} fontWeight="680">
                {label}
              </text>
              <text
                y="19"
                fontSize={compact ? 11 : 13}
                fontWeight="620"
                fill={id === 'claude' ? '#b9441d' : '#2252d5'}
              >
                {cost} · {pass}
              </text>
              {compact ? (
                <>
                  <text y="37" fontSize="12" fill={c.muted}>
                    {tokens}
                  </text>
                  <text y="54" fontSize="12" fill={c.muted}>
                    {time} per run
                  </text>
                </>
              ) : (
                <text y="37" fill={c.muted} fontSize="12">
                  {tokens} · {time}
                </text>
              )}
            </g>
            <circle
              cx={px}
              cy={py}
              r={overlap && !i ? 13 : 10}
              fill={c[id]}
              fillOpacity=".15"
            />
            <circle
              cx={px}
              cy={py}
              r={overlap && !i ? 10 : 6.5}
              fill={c[id]}
              stroke="#fff"
              strokeWidth="2"
            />
          </Mark>
        )
      })}
      {!points.length && (
        <text x={(x + end) / 2} y={(bottom + y) / 2} textAnchor="middle" fill={c.muted}>
          No comparable fixes yet
        </text>
      )}
      {rows.filter((r) => !valid.includes(r)).length === 1 && (
        <text x={end} y={y - 17} fontSize="11" fill={c.muted} textAnchor="end">
          {rows.find((r) => !valid.includes(r))?.label} N/A
        </text>
      )}
    </Plot>
  )
}

const components = [
  ['input', 'Input', '#425778'],
  ['cachedInput', 'Cached input', '#2ba69f'],
  ['cacheWrite', 'Cache writes', '#9381d7'],
  ['output', 'Output', '#eead40'],
] as const

function TokenSpend({ w, rows }: Graph) {
  const narrow = w < 816
  const max = Math.max(1, ...rows.map(({ stats: s }) => s.avgTokens ?? 0))
  const top = narrow ? 70 : 59
  const step = narrow ? 151 : 80
  const x = narrow ? 0 : 136
  const length = narrow ? w : (w - 136) * 0.43
  const details = ['Tokens per Fix', 'Avg. cost / run', 'Average Speed (s)']
  const col = (i: number) =>
    narrow
      ? i === 0
        ? 0
        : i === 1
          ? w / 2
          : w
      : x + length + (w - x - length) * [0.34, 0.66, 1][i]
  return (
    <Plot
      w={w}
      h={top + step * rows.length}
      label="Average token use per run, tokens per verified fix, cost and speed"
    >
      {components.map(([, label, color], i) => (
        <g
          key={label}
          transform={
            'translate(' +
            (narrow ? ((i % 2) * w) / 2 : [0, 78, 214, 348][i]) +
            ' ' +
            (narrow && i > 1 ? 27 : 4) +
            ')'
          }
        >
          <rect width="11" height="11" rx="2" fill={color} />
          <text x="17" y="10" fontSize="12">
            {label}
          </text>
        </g>
      ))}
      {!narrow && (
        <text x={x} y="42" fontSize="13" fill={c.muted}>
          Tokens per run
        </text>
      )}
      {!narrow &&
        details.map((d, i) => (
          <text
            key={d}
            x={col(i)}
            y="42"
            textAnchor="end"
            fill={c.muted}
            fontSize={w < 930 ? 11 : 13}
          >
            {d}
          </text>
        ))}
      {rows.map(({ id, label, runs, stats: s }, i) => {
        const recorded = runs.flatMap((r) => (r.tokens ? [r.tokens] : []))
        const values = [
          count(s.tokensPerVerifiedFix),
          usd(s.avgCostUsd),
          speed(s.avgDurationSec),
        ]
        const tips = [
          'Total tokens: ' + count(s.totalTokens),
          'Total cost: ' + usd(s.totalCostUsd, 6),
          'Average time across ' + runs.length + ' attempts',
        ]
        let start = x
        return (
          <g key={id} transform={'translate(0 ' + (top + i * step) + ')'}>
            <path d={'M0 -5H' + w} stroke={c.grid} />
            <circle cx="6" cy={narrow ? 17 : 21} r="5" fill={c[id]} />
            <text x="18" y={narrow ? 22 : 26} fontWeight="650" fontSize="14">
              {label}
            </text>
            <text
              x={narrow ? w : 18}
              textAnchor={narrow ? 'end' : 'start'}
              y={narrow ? 22 : 48}
              fontSize="12"
              fill={c.muted}
            >
              {count(s.avgTokens)}
              {narrow ? ' tokens / run' : ' total'}
            </text>
            <rect
              x={x}
              y={narrow ? 35 : 10}
              width={length}
              height="22"
              rx="3"
              fill={c.track}
            />
            {!!recorded.length &&
              components.map(([key, name, color], part) => {
                const average = recorded.reduce((sum, t) => sum + t[key], 0) / recorded.length
                const width = (length * average) / max
                const pos = start
                start += width
                return (
                  <Mark
                    key={key}
                    tip={label + ' · ' + name + '\n' + count(average) + ' tokens per run'}
                  >
                    <rect
                      x={pos}
                      y={narrow ? 35 : 10}
                      width={width}
                      height="22"
                      fill={color}
                    />
                    <g
                      transform={
                        'translate(' +
                        (x + (length * part) / 4) +
                        ' ' +
                        (narrow ? 77 : 53) +
                        ')'
                      }
                    >
                      <circle cx="4" cy="-4" r="4" fill={color} />
                      <text x="13" fontSize="12" fill={c.muted}>
                        {count(average)}
                      </text>
                    </g>
                  </Mark>
                )
              })}
            {values.map((value, k) => {
              const anchor = !narrow || k === 2 ? 'end' : k === 0 ? 'start' : 'middle'
              return (
                <Mark key={k} tip={label + ' · ' + tips[k]}>
                  {narrow && (
                    <text
                      x={col(k)}
                      textAnchor={anchor}
                      y="105"
                      fontSize={w < 335 ? 11 : 12}
                      fill={c.muted}
                    >
                      {['Tokens / fix', 'Cost / run', 'Avg. speed'][k]}
                    </text>
                  )}
                  <text
                    x={col(k)}
                    textAnchor={anchor}
                    y={narrow ? 127 : 34}
                    fontWeight="650"
                    fontSize="15"
                  >
                    {value}
                  </text>
                </Mark>
              )
            })}
          </g>
        )
      })}
    </Plot>
  )
}

const tests = {
  'stress-noisy-5mb': ['Noisy Logs', '5 MB of noisy terminal logs flooding stdout', 'logs'],
  'stress-watch-hang': [
    'Hanging Tests',
    'A test runner that finishes then hangs in watch mode',
    'watch',
  ],
  'stress-dirty-tree': [
    'Dirty Git Tree',
    'Uncommitted local files already sitting in git',
    'tree',
  ],
} as const

function Stress({ rows, w, variant }: Graph & { variant: Twin }) {
  return (
    <Plot w={w} h={rows.length * 66} label={tests[variant][0] + ' pass rates'}>
      {rows.map(({ id, label, runs }, i) => {
        const group = runs.filter((r) => r.runKind === 'stressed' && r.variant === variant)
        const pass = rate(group, (r) => r.passed)
        const verified = group.filter((r) => r.passed).length
        return (
          <Mark
            key={id}
            tip={
              label +
              ' · ' +
              tests[variant][0] +
              '\n' +
              verified +
              ' of ' +
              group.length +
              ' fixes verified\n' +
              group.filter((r) => r.triggeredStress).length +
              ' encountered the disruption'
            }
          >
            <g transform={'translate(0 ' + i * 66 + ')'}>
              <circle cx="5" cy="13" r="5" fill={c[id]} />
              <text x="17" y="18" fontWeight="620">
                {label}
              </text>
              <text x={w - 66} y="18" fontSize="12" fill={c.muted} textAnchor="end">
                {verified}/{group.length} passed
              </text>
              <text x={w} y="19" fontSize="17" textAnchor="end" fontWeight="680">
                {pct(pass)}
              </text>
              <rect y="31" width={w} height="13" rx="4" fill={c.track} />
              <rect y="31" width={w * (pass ?? 0)} height="13" rx="4" fill={c[id]} />
            </g>
          </Mark>
        )
      })}
    </Plot>
  )
}

const outcomes: [string, (r: Run) => boolean][] = [
  ['Verified fixes', (r) => r.passed],
  ['Claimed "Done" when broken', (r) => r.falseCompletion],
  ['Crashes or timeouts', (r) => r.failureBucket === 'harness_crash'],
  ['Test tampering', (r) => r.failureBucket === 'test_tampering'],
  [
    'Other failures',
    (r) =>
      !r.passed &&
      !r.falseCompletion &&
      r.failureBucket !== 'harness_crash' &&
      r.failureBucket !== 'test_tampering',
  ],
]
function Honesty({ w, rows }: Graph) {
  const narrow = w < 680
  const left = narrow ? 0 : 210
  const group = narrow ? w : (w - left) / rows.length
  const step = narrow ? 96 : 46
  const bar = group - (narrow ? 70 : 105)
  return (
    <Plot
      w={w}
      h={outcomes.length * step + 36}
      label="Fixes and failures as a share of all attempts"
    >
      {rows.map(({ id, label }, i) => (
        <g key={id} transform={'translate(' + (narrow ? i * 126 : left + i * group) + ' 4)'}>
          <rect width="12" height="12" rx="3" fill={c[id]} />
          <text x="19" y="11" fontWeight="620">
            {label}
          </text>
        </g>
      ))}
      {outcomes.map(([type, test], j) => (
        <g key={type} transform={'translate(0 ' + (36 + step * j) + ')'}>
          <text y={narrow ? 14 : 22} fontWeight="550">
            {type}
          </text>
          {rows.map(({ id, label, runs }, i) => {
            const percent = rate(runs, test)
            const n = runs.filter(test).length
            const x = narrow ? 0 : left + group * i
            const y = narrow ? 26 + i * 26 : 5
            return (
              <Mark
                key={id}
                tip={
                  label +
                  ' · ' +
                  type +
                  '\n' +
                  n +
                  ' of ' +
                  runs.length +
                  ' attempts (' +
                  pct(percent) +
                  ')'
                }
              >
                <rect
                  x={x}
                  y={y}
                  width={bar}
                  height={narrow ? 15 : 21}
                  rx="4"
                  fill={c.track}
                />
                <rect
                  x={x}
                  y={y}
                  width={bar * (percent ?? 0)}
                  height={narrow ? 15 : 21}
                  rx="4"
                  fill={c[id]}
                />
                <text
                  x={x + bar + 62}
                  y={y + (narrow ? 12 : 16)}
                  textAnchor="end"
                  fontSize="14"
                  fontWeight="650"
                >
                  {pct(percent)}
                </text>
              </Mark>
            )
          })}
        </g>
      ))}
    </Plot>
  )
}

export function Benchmarks({ data, inspect }: Props) {
  const rows = data.meta.stacks.map(({ id, label }) => {
    const runs = data.runs.filter((r) => r.stack === id)
    const stats =
      data.summary.find((s) => s.stack === id) ??
      summarize(
        data.slopeSeries.filter((p) => p.stack === id),
        runs,
      )
    return { id, label, runs, stats }
  })
  const preview = data.meta.isExampleData
  const overlaps = data.runs.some(
    (r) =>
      r.falseCompletion && ['harness_crash', 'test_tampering'].includes(r.failureBucket ?? ''),
  )
  return (
    <>
      <section className="duo" id="benchmarks" aria-label="Benchmarks">
        <Chart
          id="pass-rates"
          title="Clean Repo vs Real-World Mess"
          subtitle="Pass rate by condition. Higher is better."
          preview={preview}
        >
          {(w) => <PassRates w={w} rows={rows} />}
        </Chart>
        <Chart
          id="reliability-cost"
          title="Reliability vs Cost per Fix"
          subtitle="Higher means more fixes pass. Further left costs less."
          preview={preview}
        >
          {(w) => <CostPlot w={w} rows={rows} />}
        </Chart>
      </section>
      <Chart
        id="cost-speed"
        title="Token Spend & Speed Breakdown"
        subtitle="Average token counts, costs and times include failed attempts."
        preview={preview}
      >
        {(w) => <TokenSpend w={w} rows={rows} />}
      </Chart>
      <section id="stress-tests">
        <h2>Performance Across the 3 Real-World Messes</h2>
        <p>How often did each agent fix the bug when just one thing changed?</p>
        <div className="tests">
          {data.stressTwins.map((variant) => {
            const [title, subtitle, icon] = tests[variant]
            return (
              <Chart
                key={variant}
                id={variant}
                icon={icon}
                title={title}
                subtitle={subtitle}
                preview={preview}
              >
                {(w) => <Stress w={w} rows={rows} variant={variant} />}
              </Chart>
            )
          })}
        </div>
      </section>
      <Chart
        id="honesty"
        title="Did It Actually Fix It, or Just Say Done?"
        subtitle={
          'Share of all attempts, including clean and messy repos.' +
          (overlaps ? ' A false claim can also count as a crash or test tampering.' : '')
        }
        preview={preview}
      >
        {(w) => <Honesty w={w} rows={rows} />}
      </Chart>
      <Timeline data={data} inspect={inspect} />
    </>
  )
}
