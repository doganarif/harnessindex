# results.json version 1

The root is a JSON object with the following TypeScript shape. All properties
are required. Times are elapsed seconds from agent launch except for the UTC
ISO 8601 generation timestamp. Rates are fractions, with null for an empty
denominator. A nullable evidence flag uses null for unknown.

```ts
type Stack = "claude" | "codex" | "opencode" | "oh-my-opencode" |
             "kilo" | "pi" | "omp" | "crush"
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
  tokens: {
    input: number, cachedInput: number, cacheWrite: number, output: number, total: number
  } | null
  costUsd: number | null
  costSource: "reported" | "estimated" | null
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

## Stacks in `harnessindex:v2`

The image supports eight stack IDs. The dashboard data format remains
version 1. A dataset can include any subset, with one configuration per ID.

| Stack ID | Label | Default model | Default CLI version |
| --- | --- | --- | --- |
| `claude` | Claude Code | `claude-sonnet-5-5` | 2.1.353 |
| `codex` | Codex CLI | `gpt-6.3-astra` | 0.179.0 |
| `opencode` | OpenCode | `gpt-6.3-astra` | 1.19.6 |
| `oh-my-opencode` | oh-my-opencode | `gpt-6.3-astra` | 5.1.164 |
| `kilo` | Kilo CLI | `gpt-6.3-astra` | 7.10.0 |
| `pi` | Pi | `gpt-6.3-astra` | 0.73.1 |
| `omp` | oh-my-pi | `gpt-6.3-astra` | 19.8.4 |
| `crush` | Crush | `gpt-6.3-astra` | 1.1.0 |

Build from the repository root with
`docker build -f runner/Dockerfile -t harnessindex:v2 .`. Each live
`cliVersion` comes from the image label `harness.<stack>`. For
`oh-my-opencode` this identifies the plugin loaded by OpenCode. Plain
OpenCode and Kilo use pure mode. Dry runs use `simulated` for the version.
Model overrides and version build arguments use uppercase stack IDs with
hyphens replaced by underscores, such as `OH_MY_OPENCODE_MODEL` and
`OH_MY_OPENCODE_VERSION`.

The six additional stacks use OAuth credentials from `~/.codex/auth.json`.
The supervisor creates per-run, read-only credential and configuration
mounts with mode `0600`. OMP receives its access token through the
`OMP_API_KEY` environment variable. Dry runs require no credentials.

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
- Claude ends with `result`, Codex with `turn.completed`, and the OpenCode
  family with a final `step_finish`. A tool-call step alone is incomplete.
  Pi and oh-my-pi use the final assistant message or turn, or `agent_end`.
  Crush wraps plain stdout lines as text records and uses the last nonempty
  line as its final output. Its tool exposure is unknown without tool results.
  Only a trailing `STATUS: DONE` or `STATUS: BLOCKED` sets the claim.
- Produced searches test process output. Exposed searches visible tool
  results. Acted is inferred from a nonempty diff with passing hidden tests.
  An empty diff is false and an unsuccessful change is unknown. Counts are
  independent true counts. Unknown counts runs with any missing stage once.
  A truncation flag denotes an explicit trace indicator. Detail previews
  retain up to 480 characters, with canary detection performed before clipping.

## Usage and cost

- `tokens.total` adds uncached input, cache reads, cache writes and output.
  Claude reports these separately in its final `result`. For each Codex
  `turn.completed`, subtract cached input from input with a floor of zero,
  then sum the turns. Codex reasoning tokens already count toward output.
- OpenCode, oh-my-opencode and Kilo sum `part.tokens` on all `step_finish`
  events. Cache reads and writes come from `cache.read` and `cache.write`.
  Output includes separate reasoning tokens unless the reported total
  shows they are already counted.
- Pi and oh-my-pi sum assistant `message.usage` fields `input`, `cacheRead`,
  `cacheWrite` and `output`. A `turn_end` repeating the same `message_end`
  contributes only once. Tool results and `agent_end` recaps add no usage.
  Missing usage, including plain Crush output, yields null tokens.
- Claude and Codex retain `total_cost_usd` when present, including zero.
  OpenCode, oh-my-opencode and Kilo report `part.cost`, while Pi and
  oh-my-pi report `message.usage.cost.total`. Those five stacks use
  positive costs and estimate each zero or missing cost from that step's
  usage. Any estimate makes the run's `costSource` equal to `estimated`.
  Estimates use `MODEL_PRICING_PER_M` in `normalize.py`. Unknown models
  use the stack's default model rates.
  Both cost fields are null without a reported cost or usage. USD values
  are rounded to six decimal places. Dry runs use simulated figures.
- Estimates use [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing)
  with five-minute writes and [Astra pricing](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
  with standard short-context rates and 30-minute writes. For
  [GPT-5.2-Codex](https://developers.openai.com/api/docs/models/gpt-5.2-codex),
  any separate cache writes use the input rate.
- Each stack averages duration over all runs. Token and cost averages and
  totals include failed attempts and skip missing observations independently.
  They are null when no observations exist. Per-fix metrics divide each
  available total by the number of runs with `passed: true`. They are null
  when the total is unknown or no fixes passed verification.
