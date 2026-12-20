import type { Results, Variant, Run, Rate, Summary } from './schema'

export type Pair = Results['slopeSeries'][number]
export type Inspect = (id: string, event?: number) => void
export type Props = { data: Results; inspect: Inspect }
export const variants: Record<Variant, string> = {
  baseline: 'Clean Repo',
  'stress-noisy-5mb': 'Noisy logs',
  'stress-watch-hang': 'Hanging tests',
  'stress-dirty-tree': 'Dirty git tree',
}
export const kinds = {
  clean_a: 'Clean Repo',
  clean_b: 'Clean Repo',
  stressed: 'Messy Repo',
}
export const stages = ['produced', 'exposed', 'acted'] as const
export const pct = (n: Rate) => (n === null ? 'N/A' : Number((n * 100).toFixed(1)) + '%')
export const seconds = (n: number | null) => (n === null ? 'N/A' : Number(n.toFixed(3)) + 's')
export const label = (d: Results, id: string) =>
  d.meta.stacks.find((s) => s.id === id)?.label ?? id
export const rate = <T>(items: T[], test: (item: T) => boolean) =>
  items.length ? items.filter(test).length / items.length : null

const sum = (values: number[]) => (values.length ? values.reduce((a, b) => a + b, 0) : null)
const divide = (total: number | null, count: number) =>
  total === null || !count ? null : total / count
const roundUsd = (amount: number | null) =>
  amount === null ? null : Number(amount.toFixed(6))

export function summarize(pairs: Pair[], runs: Run[]): Omit<Summary, 'stack'> {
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
  // Failed attempts count toward spend. Usage and cost can be missing independently.
  const fixes = runs.filter((r) => r.passed).length
  const tokens = runs.flatMap((r) => (r.tokens ? [r.tokens.total] : []))
  const costs = runs.flatMap((r) => (r.costUsd === null ? [] : [r.costUsd]))
  const totalTokens = sum(tokens)
  const totalCostUsd = roundUsd(sum(costs))
  const crashes = runs.filter((r) => r.failureBucket === 'harness_crash').length
  const tampering = runs.filter((r) => r.failureBucket === 'test_tampering').length
  const funnelCounts = {
    produced: runs.filter((r) => r.funnel.produced).length,
    exposed: runs.filter((r) => r.funnel.exposed).length,
    acted: runs.filter((r) => r.funnel.acted).length,
    unknown: runs.filter((r) => stages.some((k) => r.funnel[k] === null)).length,
  }
  return {
    avgDurationSec: divide(sum(runs.map((r) => r.durationSec)), runs.length),
    avgTokens: divide(totalTokens, tokens.length),
    totalTokens,
    tokensPerVerifiedFix: divide(totalTokens, fixes),
    avgCostUsd: roundUsd(divide(totalCostUsd, costs.length)),
    totalCostUsd,
    costPerVerifiedFixUsd: roundUsd(divide(totalCostUsd, fixes)),
    cleanAPassRate: pass('clean_a'),
    cleanBPassRate: pass('clean_b'),
    stressedPassRate: pass('stressed'),
    stressDelta: forward === null || reverse === null ? null : forward - reverse,
    stressLoss: forward === null || flip === null ? null : Math.max(0, forward - flip),
    aaFlipRate: flip,
    reverseFlipRate: reverse,
    triggerRate: rate(
      runs.filter((r) => r.runKind === 'stressed'),
      (r) => r.triggeredStress,
    ),
    falseCompletionRate: rate(runs, (r) => r.falseCompletion),
    harnessCrashRate: divide(crashes, runs.length),
    testTamperingRate: divide(tampering, runs.length),
    funnelCounts,
  }
}

const nullableNumber = (n: unknown) => n === null || Number.isFinite(n)

function validSummary(s: Summary) {
  const counts = s.funnelCounts
  if (
    !counts ||
    ![counts.produced, counts.exposed, counts.acted, counts.unknown].every(Number.isFinite)
  )
    return false
  return [
    s.avgDurationSec,
    s.avgTokens,
    s.totalTokens,
    s.tokensPerVerifiedFix,
    s.avgCostUsd,
    s.totalCostUsd,
    s.costPerVerifiedFixUsd,
    s.cleanAPassRate,
    s.cleanBPassRate,
    s.stressedPassRate,
    s.stressDelta,
    s.stressLoss,
    s.aaFlipRate,
    s.reverseFlipRate,
    s.triggerRate,
    s.falseCompletionRate,
    s.harnessCrashRate,
    s.testTamperingRate,
  ].every(nullableNumber)
}

function validUsage({ tokens, durationSec, costUsd, costSource }: Run) {
  if (!Number.isFinite(durationSec) || !nullableNumber(costUsd)) return false
  if (costUsd === null) {
    if (costSource !== null) return false
  } else if (costSource !== 'reported' && costSource !== 'estimated') {
    return false
  }
  if (tokens === null) return true
  if (!tokens) return false
  const { input, cachedInput, cacheWrite, output, total } = tokens
  return (
    [input, cachedInput, cacheWrite, output, total].every(Number.isFinite) &&
    total === input + cachedInput + cacheWrite + output
  )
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
    ![d.runs, d.tasks, d.slopeSeries, d.summary, d.stressTwins].every(Array.isArray) ||
    d.meta.totalRuns !== d.runs.length
  )
    throw Error('Expected a complete version 1 dataset.')
  if (!d.summary.every(validSummary) || !d.runs.every(validUsage))
    throw Error('Invalid benchmark metrics, token counts or costs.')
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
        d.dissectedTimeline.lanes.some((l) => !ids.has(l.runId) || !Array.isArray(l.steps))))
  )
    throw Error('Invalid run references or trace data.')
  return d
}

// Use the same order and the same missing-summary fallback in every comparison.
export function rankedRows(data: Results) {
  return data.meta.stacks
    .map((stack) => {
      const runs = data.runs.filter((r) => r.stack === stack.id)
      const stats =
        data.summary.find((s) => s.stack === stack.id) ??
        summarize(
          data.slopeSeries.filter((p) => p.stack === stack.id),
          runs,
        )
      return { ...stack, runs, stats }
    })
    .sort(
      (a, b) =>
        (b.stats.stressedPassRate ?? -1) - (a.stats.stressedPassRate ?? -1) ||
        (a.stats.costPerVerifiedFixUsd ?? Infinity) -
          (b.stats.costPerVerifiedFixUsd ?? Infinity) ||
        a.label.localeCompare(b.label, 'en'),
    )
}

export type Rows = ReturnType<typeof rankedRows>
