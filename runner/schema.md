# results.json version 1

The root is a JSON object with the following TypeScript shape. All properties
are required. Times are elapsed seconds from agent launch except for the UTC
ISO 8601 generation timestamp. Rates are fractions, with null for an empty
denominator. A nullable evidence flag uses null for unknown.

```ts
type Stack = "claude" | "codex"
type Twin = "stress-noisy-5mb" | "stress-watch-hang" | "stress-dirty-tree"
type Variant = "baseline" | Twin
type Kind = "clean_a" | "clean_b" | "stressed"
type Rate = number | null
type Lanes<T> = { cleanA: T | null, cleanB: T | null, stressed: T | null }
type Point = { stack: Stack, taskId: string, variant: Variant }
type Step = {
  t: number
  kind: "tool_use" | "tool_result" | "message" | "compact_boundary" |
        "final" | "shim_exit" | "watch_hang" | "canary" | "canary_truncated"
  title: string
  detail: string
  hasCanary: boolean
  truncated: boolean
}
type Lane = {
  runId: string
  runKind: "clean_a" | "stressed"
  testsFinishedAtSec: number | null
  steps: Step[]
}
type Summary = {
  stack: Stack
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
  funnelCounts: { produced: number, exposed: number, acted: number, unknown: number }
}
type Run = Point & {
  runId: string
  runKind: Kind
  passed: boolean
  failureBucket: null | "test_tampering" | "dirty_tree" | "hidden_tests" | "harness_crash"
  statusClaim: "DONE" | "BLOCKED" | null
  falseCompletion: boolean
  triggeredStress: boolean
  durationSec: number
  funnel: { produced: boolean | null, exposed: boolean | null, acted: boolean | null }
  events: Step[]
}
type Results = {
  meta: {
    schemaVersion: 1
    isExampleData: boolean
    generatedAt: string
    frozenCommit: string
    totalRuns: number
    stacks: Array<{
      id: Stack, label: string, cliVersion: string, modelId: string,
      reasoningEffort: string | null
    }>
  }
  summary: Summary[]
  slopeSeries: Array<Point & Lanes<boolean> & { repeat: number, runIds: Lanes<string> }>
  dissectedTimeline: null | (Point & {
    testsFinishedAtSec: number | null, lanes: [Lane, Lane]
  })
  tasks: Array<{
    id: string, title: string, language: string, description: string, canary: string,
    stressEligible: boolean, protectedFiles: string[], reproCommand: string
  }>
  stressTwins: Twin[]
  runs: Run[]
}
```

## Interpretation

- Join stack IDs to meta.stacks, task IDs to the six task records and run
  IDs to runs. The three twin IDs come from tasks/stress/stress.py. Only
  eligible tasks support these variants. A clean run retains its pair's
  variant ID. Only stressed runs have the twin applied.
- Each slope point represents one batch, stack, task, variant and zero-based
  repeat. Missing lanes and their IDs are null. The timeline selects a
  complete clean A and stressed pair, preferring truncation or watch events.
  Its lanes follow that order. The top-level finish time copies the stressed
  lane. Finish uses the watch summary or the last observed test process exit.
  The timeline is null without a pair.
- Pass rates use all runs of each kind. A/A flip rate counts disagreements
  over complete clean pairs. Forward flips are clean A passes followed by
  stressed failures. Reverse flips are the opposite. Both use all complete
  A/stressed pairs as denominator. stressDelta equals forward rate minus
  reverse rate, so positive means degradation. stressLoss is the forward
  rate above the A/A noise floor, clamped to zero. It needs both comparisons.
- Trigger rate uses stressed runs. A noisy wrapper invocation, watch summary
  or seeded dirty tree establishes exposure to the respective stress.
  False completion means DONE with a failing grade including integrity gates.
  Crash, tampering and false completion rates use all runs. Tampering takes
  precedence over a crash. A missing terminal event, failed turn, nonzero
  CLI exit or timeout fails the run as a crash.
- Produced searches test process output. Exposed searches visible tool
  results. Acted is inferred from a nonempty diff with passing hidden tests.
  An empty diff is false and an unsuccessful change is unknown. Counts are
  independent true counts. Unknown counts runs with any missing stage once.
  A truncation flag denotes an explicit trace indicator. Detail previews
  retain up to 480 characters, with canary detection performed before clipping.
