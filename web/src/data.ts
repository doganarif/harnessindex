import type { Results, Variant, Run, Rate, Step } from './schema'

export type Pair = Results['slopeSeries'][number]
export type Inspect = (id: string, event?: number) => void
export type Props = { data: Results; inspect: Inspect }
export const variants: Record<Variant, string> = {
  baseline: 'Baseline',
  'stress-noisy-5mb': '5 MB noise',
  'stress-watch-hang': 'Watch hang',
  'stress-dirty-tree': 'Dirty tree',
}
export const kinds = {
  clean_a: 'Clean A',
  clean_b: 'Clean B',
  stressed: 'Stressed',
}
export const stages = ['produced', 'exposed', 'acted'] as const
export const pct = (n: Rate) =>
  n === null ? 'N/A' : Number((n * 100).toFixed(1)) + '%'
export const seconds = (n: number) => Number(n.toFixed(3)) + 's'
export const alertStep = (s: Step) =>
  s.truncated || s.kind === 'canary_truncated' || s.kind === 'watch_hang'
export const label = (d: Results, id: string) =>
  d.meta.stacks.find((s) => s.id === id)?.label ?? id
export const rate = <T>(items: T[], test: (item: T) => boolean) =>
  items.length ? items.filter(test).length / items.length : null

export function summarize(pairs: Pair[], runs: Run[]) {
  const aa = pairs.filter((p) => p.cleanA !== null && p.cleanB !== null)
  const ab = pairs.filter((p) => p.cleanA !== null && p.stressed !== null)
  const flip = rate(aa, (p) => p.cleanA !== p.cleanB)
  const forward = rate(ab, (p) => p.cleanA === true && !p.stressed)
  const reverse = rate(ab, (p) => !p.cleanA && p.stressed === true)
  const pass = (kind: Run['runKind']) =>
    rate(
      runs.filter((r) => r.runKind === kind),
      (r) => r.passed,
    )
  return {
    cleanAPassRate: pass('clean_a'),
    cleanBPassRate: pass('clean_b'),
    stressedPassRate: pass('stressed'),
    stressDelta:
      forward === null || reverse === null ? null : forward - reverse,
    stressLoss:
      forward === null || flip === null ? null : Math.max(0, forward - flip),
    aaFlipRate: flip,
    reverseFlipRate: reverse,
    triggerRate: rate(
      runs.filter((r) => r.runKind === 'stressed'),
      (r) => r.triggeredStress,
    ),
    falseCompletionRate: rate(runs, (r) => r.falseCompletion),
    crashes: runs.filter((r) => r.failureBucket === 'harness_crash').length,
    tampering: runs.filter((r) => r.failureBucket === 'test_tampering').length,
    funnel: [
      ...stages.map((k) => runs.filter((r) => r.funnel[k]).length),
      runs.filter((r) => stages.some((k) => r.funnel[k] === null)).length,
    ],
  }
}

export async function loadResults(): Promise<Results> {
  const response = await fetch('/data/results.json', { cache: 'no-cache' })
  if (!response.ok) throw Error('HTTP ' + response.status)
  const d: Results = await response.json()
  if (
    d?.meta?.schemaVersion !== 1 ||
    typeof d.meta.isExampleData !== 'boolean' ||
    !Array.isArray(d.meta.stacks) ||
    !d.meta.stacks.length ||
    !Number.isFinite(Date.parse(d.meta.generatedAt)) ||
    typeof d.meta.frozenCommit !== 'string' ||
    ![d.runs, d.tasks, d.slopeSeries, d.summary, d.stressTwins].every(
      Array.isArray,
    ) ||
    d.meta.totalRuns !== d.runs.length
  )
    throw Error('Expected a complete version 1 dataset.')
  const ids = new Set(d.runs.map((r) => r.runId))
  if (
    ids.size !== d.runs.length ||
    d.runs.some((r) => !r.funnel || !Array.isArray(r.events)) ||
    d.slopeSeries.some((p) =>
      Object.values(p.runIds).some((id) => id !== null && !ids.has(id)),
    ) ||
    d.tasks.some((t) => !Array.isArray(t.protectedFiles)) ||
    (d.dissectedTimeline !== null &&
      (d.dissectedTimeline.lanes.length !== 2 ||
        d.dissectedTimeline.lanes.some(
          (l) => !ids.has(l.runId) || !Array.isArray(l.steps),
        )))
  )
    throw Error('Invalid run references or trace data.')
  return d
}
