import { pct, rate, type Props, type Rows } from './data'
import type { Run, Twin } from './schema'
import { stackColor } from './series'
import { colors as c, count, speed, usd } from './ui'
import { Chart, Plot, Mark, shortLabel, type Graph } from './plot'
import { Timeline } from './timeline'
import { CostPlot } from './scatter'

function PassRates({ w, rows }: Graph) {
  const stacked = w < 420
  const x = stacked ? 1 : 134
  const length = w - x - 58
  const spacing = Math.min(96, Math.max(64, 40 + Math.round(170 / rows.length)))
  const step = spacing + (stacked ? 22 : 0)
  const top = 36
  const bottom = top + rows.length * step
  const barHeight = Math.round(spacing * 0.27)
  return (
    <Plot w={w} h={bottom + 28} label="Clean and messy repo pass rates by agent">
      <rect x="1" y="4" width="17" height="11" rx="2" fill={c.grid} stroke={c.muted} />
      <text x="25" y="15">
        Clean repo
      </text>
      <rect x="126" y="4" width="17" height="11" rx="2" fill={c.muted} />
      <text x="150" y="15">
        Messy repo
      </text>
      {[0, 25, 50, 75, 100].map((t) => {
        const tx = x + (length * t) / 100
        return (
          <g key={t}>
            <path
              d={`M${tx} ${top}V${bottom}`}
              stroke={c.grid}
              strokeDasharray={t ? '3 4' : undefined}
            />
            <text
              x={tx}
              y={bottom + 19}
              textAnchor={stacked && !t ? 'start' : 'middle'}
              fontSize="12"
              fill={c.muted}
            >
              {t}%
            </text>
          </g>
        )
      })}
      {rows.map(({ id, label, stats, runs }, i) => {
        const color = stackColor(id)
        const center = top + (i + 0.5) * step + (stacked ? 11 : 0)
        return (
          <g key={id}>
            {stacked && <rect y={top + i * step} width={w} height="23" fill="white" />}
            <text x="0" y={stacked ? top + i * step + 16 : center + 4} fontWeight="640">
              {shortLabel(label, stacked ? w : x - 8)}
            </text>
            {[stats.cleanAPassRate, stats.stressedPassRate].map((pass, j) => {
              const attempts = runs.filter((r) => r.runKind === (j ? 'stressed' : 'clean_a'))
              const y = center + (j ? 3 : -barHeight - 3)
              const bar = (pass ?? 0) * length
              const condition = j ? 'Messy repo' : 'Clean repo'
              const score =
                pass === null
                  ? 'No data'
                  : `${pct(pass)} passed (${attempts.filter((r) => r.passed).length} of ${attempts.length})`
              return (
                <Mark key={condition} tip={`${label} · ${condition}\n${score}`}>
                  <rect x={x} y={y} width={w - x} height={barHeight} fill="transparent" />
                  {bar > 0 && (
                    <rect
                      x={x}
                      y={y}
                      width={bar}
                      height={barHeight}
                      rx="3"
                      fill={color}
                      fillOpacity={j ? 1 : 0.23}
                      stroke={color}
                      strokeWidth={j ? 0 : 1}
                    />
                  )}
                  <text x={x + bar + 6} y={y + barHeight / 2 + 4.5} fontWeight="650">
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

const components = [
  ['input', 'Input', '#425778'],
  ['cachedInput', 'Cached input', '#208880'],
  ['cacheWrite', 'Cache writes', '#8168be'],
  ['output', 'Output', '#bb7817'],
] as const

function TokenSpend({ w, rows }: Graph) {
  const narrow = w < 816
  const max = Math.max(1, ...rows.map(({ stats: s }) => s.avgTokens ?? 0))
  const top = narrow ? 70 : 59
  const step = narrow ? 151 : 80
  const x = narrow ? 0 : 168
  const length = narrow ? w : (w - x) * 0.45
  const details = ['Tokens / fix', 'Cost / run', 'Avg. time']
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
        const recorded =
          s.avgTokens === null ? [] : runs.flatMap((r) => (r.tokens ? [r.tokens] : []))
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
            <circle cx="6" cy={narrow ? 17 : 21} r="5" fill={stackColor(id)} />
            <text x="18" y={narrow ? 22 : 26} fontWeight="650" fontSize="14">
              {shortLabel(label, narrow ? w - 136 : x - 24)}
            </text>
            <text
              x={narrow ? w : 18}
              textAnchor={narrow ? 'end' : 'start'}
              y={narrow ? 22 : 48}
              fontSize="12"
              fill={c.muted}
            >
              {s.avgTokens === null
                ? ''
                : count(s.avgTokens) + (narrow ? ' tokens / run' : ' per run')}
            </text>
            {recorded.length > 0 ? (
              <rect
                x={x}
                y={narrow ? 35 : 10}
                width={length}
                height="22"
                rx="3"
                fill={c.track}
              />
            ) : (
              <text x={x} y={narrow ? 62 : 34} fill={c.muted}>
                No token data reported
              </text>
            )}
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
                        {length < 320 && average >= 100000
                          ? Math.round(average / 1000) + 'k'
                          : count(average)}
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
                      {details[k]}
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
  'stress-noisy-5mb': ['Noisy Logs', 'The terminal fills with 5 MB of extra logs.', 'logs'],
  'stress-watch-hang': ['Hanging Tests', 'Tests finish but the runner stays open.', 'watch'],
  'stress-dirty-tree': ['Local Changes', 'The repo already has uncommitted changes.', 'tree'],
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
              <circle cx="5" cy="13" r="5" fill={stackColor(id)} />
              <text x="17" y="18" fontWeight="620">
                {shortLabel(label, w - (w < 305 ? 134 : 173))}
              </text>
              <text x={w - 66} y="18" fontSize="12" fill={c.muted} textAnchor="end">
                {group.length
                  ? verified + '/' + group.length + (w < 305 ? '' : ' passed')
                  : 'No runs'}
              </text>
              <text x={w} y="19" fontSize="17" textAnchor="end" fontWeight="680">
                {pct(pass)}
              </text>
              <rect y="31" width={w} height="13" rx="4" fill={c.track} />
              <rect y="31" width={w * (pass ?? 0)} height="13" rx="4" fill={stackColor(id)} />
            </g>
          </Mark>
        )
      })}
    </Plot>
  )
}

const outcomes: [string, string, (r: Run) => boolean][] = [
  ['Verified fixes', 'Fixed', (r) => r.passed],
  ['False “Done”', 'False “Done”', (r) => r.falseCompletion],
  ['Crash or timeout', 'Crash', (r) => r.failureBucket === 'harness_crash'],
  ['Test tampering', 'Test edits', (r) => r.failureBucket === 'test_tampering'],
  [
    'Other failures',
    'Other',
    (r) =>
      !r.passed &&
      !r.falseCompletion &&
      r.failureBucket !== 'harness_crash' &&
      r.failureBucket !== 'test_tampering',
  ],
]
function Honesty({ w, rows }: Graph) {
  const narrow = w < 735
  const left = narrow ? 0 : 160
  const col = (w - left) / outcomes.length
  const step = narrow ? 78 : 56
  return (
    <Plot
      w={w}
      h={rows.length * step + 48}
      label="Fixes and failures as a share of all attempts"
    >
      {outcomes.map(([title, short], j) => {
        const x = left + col * (j + 0.5)
        const lines = narrow ? short.split(' ') : [title]
        return (
          <text key={title} textAnchor="middle" fill={c.muted} fontSize={col < 80 ? 11 : 12}>
            {lines.map((line, i) => (
              <tspan key={line} x={x} y={29 - (lines.length - 1 - i) * 15}>
                {line}
              </tspan>
            ))}
          </text>
        )
      })}
      {rows.map(({ id, label, runs }, i) => (
        <g key={id} transform={`translate(0 ${44 + step * i})`}>
          <path d={`M0 0H${w}`} stroke={c.grid} />
          <circle cx="6" cy={narrow ? 18 : 28} r="5" fill={stackColor(id)} />
          <text x="18" y={narrow ? 22 : 32} fontWeight="640">
            {shortLabel(label, (narrow ? w : left) - 25)}
          </text>
          {outcomes.map(([type, , test], j) => {
            const n = runs.filter(test).length
            const percent = runs.length ? n / runs.length : null
            const width = col * 0.8
            return (
              <Mark
                key={type}
                tip={`${label} · ${type}\n${n} of ${runs.length} attempts (${pct(percent)})`}
              >
                <g transform={`translate(${left + col * (j + 0.5)} ${narrow ? 46 : 26})`}>
                  <rect x={-col / 2} y="-16" width={col} height="36" fill="transparent" />
                  <text textAnchor="middle" fontSize={col < 80 ? 12 : 14} fontWeight="620">
                    {pct(percent)}
                  </text>
                  <rect x={-width / 2} y="9" width={width} height="6" rx="3" fill={c.track} />
                  <rect
                    x={-width / 2}
                    y="9"
                    width={width * (percent ?? 0)}
                    height="6"
                    rx="3"
                    fill={stackColor(id)}
                  />
                </g>
              </Mark>
            )
          })}
        </g>
      ))}
    </Plot>
  )
}

export function Benchmarks({ data, inspect, rows }: Props & { rows: Rows }) {
  const preview = data.meta.isExampleData
  const overlaps = data.runs.some(
    (r) =>
      r.falseCompletion &&
      ['harness_crash', 'test_tampering'].includes(r.failureBucket ?? ''),
  )
  return (
    <>
      <section className="duo" id="benchmarks" aria-label="Benchmarks">
        <Chart
          id="pass-rates"
          title="Clean Repo vs Real-World Mess"
          subtitle="How often did each agent fix the bug?"
          preview={preview}
        >
          {(w) => <PassRates w={w} rows={rows} />}
        </Chart>
        <Chart
          id="reliability-cost"
          title="Reliability vs Cost per Fix"
          subtitle="Higher means more fixes pass. Left means lower cost."
          preview={preview}
        >
          {(w) => <CostPlot w={w} rows={rows} />}
        </Chart>
      </section>
      <Chart
        id="cost-speed"
        title="Cost & Token Breakdown"
        subtitle="Average token counts, costs and times include failed attempts."
        preview={preview}
      >
        {(w) => <TokenSpend w={w} rows={rows} />}
      </Chart>
      <section id="stress-tests">
        <h2>What trips agents up?</h2>
        <p>Pass rates with one disruption at a time.</p>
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
        title="Verified fixes and failures"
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
