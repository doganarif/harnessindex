export type Stack = 'claude' | 'codex'
export type Twin = 'stress-noisy-5mb' | 'stress-watch-hang' | 'stress-dirty-tree'
export type Variant = 'baseline' | Twin
export type Kind = 'clean_a' | 'clean_b' | 'stressed'
export type Rate = number | null
export type Lanes<T> = {
  cleanA: T | null
  cleanB: T | null
  stressed: T | null
}
export type Point = { stack: Stack; taskId: string; variant: Variant }
export type Step = {
  t: number
  kind:
    | 'tool_use'
    | 'tool_result'
    | 'message'
    | 'compact_boundary'
    | 'final'
    | 'shim_exit'
    | 'watch_hang'
    | 'canary'
    | 'canary_truncated'
  title: string
  detail: string
  hasCanary: boolean
  truncated: boolean
}
export type Lane = {
  runId: string
  runKind: 'clean_a' | 'stressed'
  testsFinishedAtSec: number | null
  steps: Step[]
}
export type Summary = {
  stack: Stack
  avgDurationSec: number | null
  avgTokens: number | null
  totalTokens: number | null
  tokensPerVerifiedFix: number | null
  avgCostUsd: number | null
  totalCostUsd: number | null
  costPerVerifiedFixUsd: number | null
  cleanAPassRate: Rate
  cleanBPassRate: Rate
  stressedPassRate: Rate
  stressDelta: Rate
  stressLoss: Rate
  aaFlipRate: Rate
  reverseFlipRate: Rate
  triggerRate: Rate
  falseCompletionRate: Rate
  harnessCrashRate: Rate
  testTamperingRate: Rate
  funnelCounts: {
    produced: number
    exposed: number
    acted: number
    unknown: number
  }
}
export type Tokens = {
  input: number
  cachedInput: number
  cacheWrite: number
  output: number
  total: number
}
export type Run = Point & {
  runId: string
  runKind: Kind
  passed: boolean
  failureBucket: null | 'test_tampering' | 'dirty_tree' | 'hidden_tests' | 'harness_crash'
  statusClaim: 'DONE' | 'BLOCKED' | null
  falseCompletion: boolean
  triggeredStress: boolean
  durationSec: number
  tokens: Tokens | null
  costUsd: number | null
  costSource: 'reported' | 'estimated' | null
  funnel: {
    produced: boolean | null
    exposed: boolean | null
    acted: boolean | null
  }
  events: Step[]
}
export type Results = {
  meta: {
    schemaVersion: 1
    isExampleData: boolean
    generatedAt: string
    frozenCommit: string
    totalRuns: number
    stacks: Array<{
      id: Stack
      label: string
      cliVersion: string
      modelId: string
      reasoningEffort: string | null
    }>
  }
  summary: Summary[]
  slopeSeries: Array<Point & Lanes<boolean> & { repeat: number; runIds: Lanes<string> }>
  dissectedTimeline:
    | null
    | (Point & {
        testsFinishedAtSec: number | null
        lanes: [Lane, Lane]
      })
  tasks: Array<{
    id: string
    title: string
    language: string
    description: string
    canary: string
    stressEligible: boolean
    protectedFiles: string[]
    reproCommand: string
  }>
  stressTwins: Twin[]
  runs: Run[]
}
