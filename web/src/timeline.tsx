import { kinds, label, seconds, variants, type Props } from './data'
import { Chart, Mark, Plot } from './plot'
import type { Lane, Run } from './schema'
import { stackColor } from './series'
import { colors as c } from './ui'

function highlights({ steps, testsFinishedAtSec }: Lane, run: Run) {
  const events = steps.map((step, index) => ({ ...step, index }))
  const exit = events.find((s) => s.t === testsFinishedAtSec && s.kind === 'shim_exit')
  const hang = events.find((s) => s.kind === 'watch_hang')
  const clipped = events.find((s) => s.truncated || s.kind === 'canary_truncated')
  const output = events.filter((s) => s.kind === 'tool_result').at(-1)
  const end = events.filter((s) => s.kind === 'final').at(-1)
  const claim =
    run.statusClaim === 'DONE'
      ? 'Agent said “Done”'
      : run.statusClaim === 'BLOCKED'
        ? 'Agent said “Blocked”'
        : 'No final status'
  const points = [
    { t: 0, text: 'Agent started', index: events[0]?.t === 0 ? 0 : undefined },
    ...(testsFinishedAtSec === null
      ? []
      : [
          { t: testsFinishedAtSec, text: 'Tests finished', index: exit?.index ?? hang?.index },
        ]),
    ...(hang
      ? [{ t: hang.t, text: 'Test runner hung', index: hang.index, warning: true }]
      : []),
    ...(clipped
      ? [{ t: clipped.t, text: 'Output cut short', index: clipped.index, warning: true }]
      : output && !hang
        ? [{ t: output.t, text: 'Output received', index: output.index }]
        : []),
    {
      t: end?.t ?? run.durationSec,
      text: claim,
      index: end?.index,
      warning: run.falseCompletion,
    },
  ]
  return points.sort((a, b) => a.t - b.t)
}

export function Timeline({ data, inspect }: Props) {
  const pair = data.dissectedTimeline
  if (!pair)
    return (
      <article className="panel chart" id="inside-run">
        <h2>Inside a Real Run</h2>
        <p>No task has both a clean and a messy run to compare yet.</p>
      </article>
    )
  const task = data.tasks.find((t) => t.id === pair.taskId)?.title ?? pair.taskId
  const subtitle = [
    ...(data.meta.isExampleData ? ['Simulated run'] : []),
    label(data, pair.stack),
    task,
    variants[pair.variant],
  ].join(' · ')
  const lanes = pair.lanes.map((lane) => {
    const run = data.runs.find((r) => r.runId === lane.runId)!
    return { run, name: kinds[lane.runKind], points: highlights(lane, run) }
  })
  return (
    <Chart
      id="inside-run"
      title="Inside a Real Run"
      subtitle={subtitle + '. Select a step to see the trace.'}
      preview={data.meta.isExampleData}
    >
      {(w) => {
        const narrow = w < 640
        const width = narrow ? w : w / 2 - 26
        const height = 50 + 38 * Math.max(...lanes.map((lane) => lane.points.length))
        return (
          <Plot w={w} h={narrow ? height * 2 + 28 : height} label={subtitle}>
            <path
              stroke={c.grid}
              d={narrow ? 'M0 ' + (height + 12) + 'H' + w : 'M' + w / 2 + ' 0V' + height}
            />
            {lanes.map(({ run, name, points }, i) => {
              const result = run.passed ? 'Verified fix' : 'Fix failed'
              return (
                <g
                  key={run.runId}
                  transform={`translate(${narrow ? 0 : i * (width + 52)} ${narrow ? i * (height + 28) : 0})`}
                >
                  <text y="19" fontSize="16" fontWeight="680">
                    {name}
                  </text>
                  <text
                    y="19"
                    x={width}
                    textAnchor="end"
                    fill={run.passed ? '#067256' : '#b22339'}
                    fontWeight="650"
                  >
                    {result}
                  </text>
                  <path
                    d={'M8 53v' + (points.length - 1) * 38}
                    stroke={c.grid}
                    strokeWidth="2"
                  />
                  {points.map(({ t, text, index, warning }, j) => (
                    <Mark
                      key={j}
                      onClick={() => inspect(run.runId, index)}
                      tip={
                        name +
                        ' · ' +
                        seconds(t) +
                        '\n' +
                        text +
                        ' · ' +
                        result +
                        '\nOpen trace'
                      }
                    >
                      <g transform={'translate(0 ' + (53 + j * 38) + ')'}>
                        <rect width={width} height="36" y="-18" fill="transparent" />
                        <circle
                          cx="8"
                          r="5.5"
                          fill={warning ? c.red : stackColor(run.stack)}
                          stroke="white"
                          strokeWidth="2"
                        />
                        <text
                          x="24"
                          y="5"
                          fontSize={width < 280 ? 12 : 13}
                          fill={warning ? '#b22339' : c.ink}
                        >
                          {text}
                        </text>
                        <text
                          x={width - 19}
                          y="5"
                          fill={c.muted}
                          textAnchor="end"
                          fontSize="12"
                        >
                          {seconds(t)}
                        </text>
                        <path
                          d={'M' + (width - 9) + ' -4l4 4-4 4'}
                          fill="none"
                          stroke={c.muted}
                          strokeWidth="1.5"
                        />
                      </g>
                    </Mark>
                  ))}
                </g>
              )
            })}
          </Plot>
        )
      }}
    </Chart>
  )
}
